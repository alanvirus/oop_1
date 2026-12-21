"""房间是同步边界。两端只提交意图，服务端串行检查版本、执子权和规则。"""
import re
import secrets
from pathlib import Path
from threading import RLock
from .core import GameError, GoRules
from .players import Seat
from .table import Table


class Room:
    def __init__(self, db, directory, seed=None):
        self.table = Table(db, seed)
        self.directory = Path(directory)
        self.lock = RLock()
        self.host, self.peer = secrets.token_hex(16), ''
        self.code = secrets.token_hex(4)
        self.host_side = 0
        self.rev = 0

    def side(self, token):
        if token == self.host:
            return self.host_side
        if token and token == self.peer:
            return 3-self.host_side
        raise GameError('会话已失效，请刷新')

    def join(self):
        with self.lock:
            if not self.host_side or self.peer:
                raise GameError('没有空闲的联机座位')
            self.peer = secrets.token_hex(16)
            self.rev += 1
            return self.peer

    def file(self, name):
        if not re.fullmatch(r'[\w-]{1,48}', name):
            raise GameError('文件名限 1 至 48 个文字、数字、短横线或下划线')
        return self.directory/(name+'.json')

    def update(self, token, req):
        with self.lock:
            side = self.side(token)
            cmd = req['cmd']
            if cmd != 'poll':
                if req['rev'] != self.rev:
                    raise GameError('局面已更新，请重新操作')
                self.dispatch(side, cmd, req)
                self.rev += 1
            return self.state(self.side(token))

    def dispatch(self, side, cmd, req):
        t = self.table
        if t.replay:
            if cmd == 'exit':
                t.replay = None
            elif cmd == 'seek':
                t.replay.seek(int(req['step']))
            else:
                raise GameError('请先退出回放')
            return
        if cmd == 'save' and t.game:
            file = self.file(req['file'])
            if file.exists():
                raise GameError('文件名已存在，请换一个名字')
            t.save(file)
            return
        if side:
            if cmd not in ('place','dead','pass','agree','resume','resign','undo','restart'):
                raise GameError('联机房间内仅支持对局指令和保存')
            if not self.peer:
                raise GameError('等待对手加入')
            if cmd not in ('undo','restart') and t.game.position.turn != side:
                raise GameError('请等待对方行棋')
        if cmd == 'new':
            host = int(req['side'])
            if host not in (0, 1, 2):
                raise GameError('无效的执子方')
            if host and (any(t.users) or req['modes'] != ['human','human']):
                raise GameError('联机模式限双游客，请先退出账号并选择双人')
            black, white = req['modes']
            t.new(req['kind'], int(req['size']), black, white)
            self.host_side = host
        elif cmd in ('login','register','logout'):
            seat = int(req['seat'])
            if cmd == 'logout':
                t.account(seat)
            elif req['name']:
                t.account(seat, req['name'], req['password'], cmd == 'register')
            else:
                raise GameError('请输入用户名')
        elif cmd in ('load', 'replay'):
            t.load(self.file(req['file']), cmd == 'replay')
        elif not t.game:
            raise GameError('请先开局')
        elif cmd == 'restart':
            t.restart()
        elif cmd == 'ai':
            if not t.automatic():
                raise GameError('当前无需 AI 行棋')
        elif cmd == 'undo':
            t.act('undo')
        elif t.seats[t.game.position.turn-1].level:
            raise GameError('等待 AI 行棋')
        elif cmd in ('place', 'dead'):
            t.act(cmd, int(req['row']), int(req['col']))
        elif cmd in ('pass','resign','agree','resume'):
            t.act(cmd)
        else:
            raise GameError('不支持的操作')

    def state(self, side):
        t, g, replay = self.table, self.table.game, self.table.replay
        if replay:
            g = replay.frame
        seats = replay.seats if replay else t.seats if g else [Seat(u) for u in t.users]
        files = set()
        if not side:
            for user in t.users:
                if user:
                    files.update(Path(f).stem for f in t.accounts.recordings(user)
                                 if Path(f).parent == self.directory and Path(f).exists())
        state = dict(rev=self.rev, users=t.users[:], labels=t.labels(seats),
                     side=side, ready=bool(self.peer), mine=sorted(files),
                     code=self.code if side else '', replay=bool(replay),
                     total=len(replay.source.events) if replay else 0)
        if g:
            p = g.position
            legal = list(g.rules.legal(p, g.size, [])) if g.kind == 'reversi' and not p.result else []
            state.update(kind=g.kind, n=g.size, board=p.board, turn=p.turn, result=p.result,
                         phase=p.phase, approvals=p.approvals, passes=p.passes, taken=p.captured,
                         ai=bool(seats[p.turn-1].level and not p.result and not replay),
                         legal=legal, undos=g.undos, moves=g.events[:],
                         score=GoRules.score(p.board, g.size) if p.phase == 'scoring' else [])
        return state
