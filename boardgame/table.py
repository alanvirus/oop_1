"""控制台和图形客户端共用的对局服务。"""
from pathlib import Path
from random import Random
from .accounts import Accounts
from .core import Game, GameError, RuleFactory
from .players import Seat, parse_seat
from .storage import JsonStore, Replay


class Table:
    def __init__(self, accounts=None, seed=None):
        self.factory, self.store = RuleFactory(), JsonStore()
        self.accounts = accounts or Accounts()
        self.users = ['', '']
        self.rng = Random(seed)
        self.seats = (Seat(), Seat())
        self.game = self.replay = None

    @property
    def active(self):
        return self.game and not self.game.position.result

    def account(self, side, name='', password='', register=False):
        if self.active or self.replay:
            raise GameError('请在对局前切换账号')
        if side not in (1, 2):
            raise GameError('请选择黑方或白方')
        if name:
            if name == self.users[2-side]:
                raise GameError('双方不能使用同一账号')
            self.accounts.authenticate(name, password, register)
        self.users[side-1] = name

    def new(self, kind, size, black='human', white='human'):
        if self.active:
            raise GameError('当前对局未结束，请先认负或使用restart')
        seats = tuple(parse_seat(mode, kind, name)
                      for mode, name in zip((black, white), self.users))
        self.game = Game(kind, size, self.factory)
        self.seats, self.replay = seats, None

    def restart(self):
        self.game = Game(self.game.kind, self.game.size, self.factory)
        self.seats = tuple(s if s.level else Seat(u) for s, u in zip(self.seats, self.users))

    def load(self, path, replay=False):
        game, seats = self.store.read(path, self.factory)
        if replay:
            self.replay = Replay(game, seats)
            return
        # 录像中的名字不等同于登录凭证，续弈时只允许本人计分。
        if any(s.name and s.name != u for s, u in zip(seats, self.users)):
            raise GameError('请先在对应座位登录存档账号，或使用 replay 观看')
        self.seats = seats
        self.game, self.replay = game, None

    def save(self, path):
        self.store.save(self.game, path, self.seats)
        self.accounts.index(Path(path).resolve(), self.seats)

    def act(self, command, *args):
        if self.replay or not self.game:
            raise GameError('请先退出回放或新建对局')
        g = self.game
        finished = bool(g.position.result)
        if command == 'undo':
            if finished and any(s.name and s.name != u for s, u in zip(self.seats, self.users)):
                raise GameError('请先恢复原账号，再撤销终局')
            g.undo()
        else:
            g.act(command, *args)
        if (finished or g.position.result) and any(s.name for s in self.seats):
            self.accounts.settle(g, self.seats)

    def automatic(self):
        if not self.active or self.replay:
            return False
        move = self.seats[self.game.position.turn-1].choose(self.game, self.rng)
        if not move:
            return False
        self.act(*move)
        return True

    def labels(self, seats):
        labels = []
        for seat in seats:
            label = seat.label
            if seat.name:
                games, wins = self.accounts.stats(seat.name)
                label += f'  {games}局 {wins}胜'
            labels.append(label)
        return labels
