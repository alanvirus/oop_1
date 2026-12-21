"""版本化JSON存档；重放验证，原子替换；不反序列化可执行对象。"""
import json
import os
import re
from .players import Seat, parse_seat
from pathlib import Path
import tempfile
from .core import Game, GameError

class JsonStore:
    def save(self, game, path, seats=(Seat(), Seat())):
        path = Path(path)
        payload = dict(version=2, kind=game.kind, size=game.size, uid=game.uid,
                       actions=game.events, undos=game.undos,
                       seats=[[s.name, s.level] for s in seats])
        data = json.dumps(payload, ensure_ascii=False, indent=2)
        if len(game.events) > 20000:
            raise GameError('存档最多支持 20000 步')
        if len(data.encode('utf-8')) > 1_000_000:
            raise GameError('存档超过1MB限制')
        temporary = None
        try:
            with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
                temporary = f.name
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    def load(self, path, factory):
        return self.read(path, factory)[0]

    def read(self, path, factory=None):
        with open(path, 'rb') as f:
            raw = f.read(1_000_001)
        if len(raw) > 1_000_000:
            raise GameError('存档超过1MB限制')
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or type(data.get('version')) is not int or data['version'] not in (1, 2):
                raise GameError('不支持的存档版本')
            modern = data['version'] == 2
            keys = {'version','kind','size','actions','undos'}
            if set(data) != (keys | {'uid','seats'} if modern else keys):
                raise GameError('存档字段不匹配')
            if type(data['kind']) is not str or type(data['undos']) is not int or not 0 <= data['undos'] <= 3:
                raise GameError('存档类型或悔棋次数错误')
            actions = data['actions']
            if not isinstance(actions, list) or len(actions) > 20000:
                raise GameError('存档操作数量不合法')
            game = Game(data['kind'], data['size'], factory)
            seats = []
            if modern:
                if not re.fullmatch('[0-9a-f]{32}', data['uid']):
                    raise GameError('对局编号错误')
                game.uid = data['uid']
                if not isinstance(data['seats'], list) or len(data['seats']) != 2:
                    raise GameError('缺少对局双方')
                for item in data['seats']:
                    if not isinstance(item, list) or len(item) != 2:
                        raise GameError('座位格式错误')
                    name, level = item
                    if not re.fullmatch(r'[\w-]{0,20}', name) or type(level) is not int or (level and name):
                        raise GameError('座位数据错误')
                    seats.append(parse_seat(f'ai{level}' if level else 'human', game.kind, name))
            else:
                seats = [Seat(), Seat()]
            # 旧版只有撤销总数，升级后继续保留已消耗的额度。
            logged = actions.count(['undo'])
            if logged > data['undos'] or (logged and not modern):
                raise GameError('悔棋记录不一致')
            game.undos = data['undos'] - logged
            for action in actions:
                if not isinstance(action, list) or not action or type(action[0]) is not str or any(type(a) is not int for a in action[1:]):
                    raise GameError('存档操作格式错误')
                if action == ['undo']:
                    game.undo()
                else:
                    game.act(*action)
            return game, tuple(seats)
        except (ValueError, TypeError, KeyError, RecursionError) as error:
            raise GameError(f'非法存档：{error}') from error


class Replay:
    """独立游标只重放已验证的事件，不调用账号、AI 或业务结算。"""
    def __init__(self, game, seats):
        self.seats = seats
        self.source = game
        self.seek(0)

    def seek(self, index):
        if not 0 <= index <= len(self.source.events):
            raise GameError('回放进度越界')
        if index == 0 or index < self.cursor:
            self.frame = Game(self.source.kind, self.source.size)
            self.frame.undos = self.source.undos - self.source.events.count(['undo'])
            self.cursor = 0
        while self.cursor < index:
            event = self.source.events[self.cursor]
            if event == ['undo']:
                self.frame.undo()
            else:
                self.frame.act(*event)
            self.cursor += 1
