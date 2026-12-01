"""版本化JSON存档；重放验证，原子替换；不反序列化可执行对象。"""
import json
import os
from pathlib import Path
import tempfile
from .core import Game, GameError

class JsonStore:
    def save(self, game, path):
        path = Path(path)
        payload = dict(version=1, kind=game.kind, size=game.size,
                       actions=game.actions, undos=game.undos)
        data = json.dumps(payload, ensure_ascii=False, indent=2)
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
        with open(path, 'rb') as f:
            raw = f.read(1_000_001)
        if len(raw) > 1_000_000:
            raise GameError('存档超过1MB限制')
        try:
            data = json.loads(raw)
            if not isinstance(data, dict) or set(data) != {'version','kind','size','actions','undos'}:
                raise GameError('存档字段不匹配')
            if type(data['version']) is not int or data['version'] != 1:
                raise GameError('不支持的存档版本')
            if type(data['kind']) is not str or type(data['undos']) is not int or not 0 <= data['undos'] <= 3:
                raise GameError('存档类型或悔棋次数错误')
            actions = data['actions']
            if not isinstance(actions, list) or len(actions) > 20000:
                raise GameError('存档操作数量不合法')
            game = Game(data['kind'], data['size'], factory)
            for action in actions:
                if not isinstance(action, list) or not action or type(action[0]) is not str or any(type(a) is not int for a in action[1:]):
                    raise GameError('存档操作格式错误')
                game.act(*action)
            game.undos = data['undos']
            return game
        except (ValueError, TypeError, KeyError, RecursionError) as error:
            raise GameError(f'非法存档：{error}') from error
