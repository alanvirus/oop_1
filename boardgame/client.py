"""客户端只解析命令和渲染组件，不判断落子规则。"""
import shlex
from .core import GameError, GoRules
from .table import Table
from .players import Seat
import sqlite3

class Header:
    def render(self, game):
        if game is None:
            return '棋类对战平台 / 尚未开始'
        p = game.position
        if p.result:
            return f'{game.kind} {game.size}×{game.size} | 终局 | 悔棋{game.undos}/3'
        return f'{game.kind} {game.size}×{game.size} | {"黑X" if p.turn==1 else "白O"}行棋 | {p.phase} | 悔棋{game.undos}/3'

class BoardView:
    def render(self, game):
        if game is None:
            return ''
        n = game.size
        lines = ['   '+' '.join(f'{i:2}' for i in range(1,n+1))]
        for row in range(n):
            lines.append(f'{row+1:2} '+' '.join(f'{".XO"[c]:>2}' for c in game.position.board[row*n:(row+1)*n]))
        p = game.position
        if game.kind == 'reversi':
            lines.append(f'黑{p.board.count(1)} 白{p.board.count(2)}')
            if p.passes:
                lines.append('对手无合法棋步，自动跳过')
            if not p.result:
                lines.append('合法落点 ' + ' '.join(f'({i//n+1},{i%n+1})' for i in game.rules.legal(p,n,[])))
        if game.kind == 'go':
            lines.append(f'提子：黑{p.captured[0]} 白{p.captured[1]}；连续虚着{p.passes}；白贴7.5目')
            if p.phase == 'scoring':
                b,w = GoRules.score(p.board,n)
                lines.append(f'自动预估：黑{b:g} 白{w:g}；双方确认死活后各执行agree')
        if p.result:
            lines.append('终局：'+p.result)
        return '\n'.join(lines)

class Hints:
    def render(self, game):
        return ('new gomoku/go/reversi 大小 [黑方 白方] | restart | place 行 列 | pass | undo | resign\n'
                'save "路径" | load "路径" | hints on/off | show | help | quit\n'
                '角色 human/ai1/ai2/ai3（三级仅五子棋） | step | auto\n'
                'register/login black/white 用户名 | logout black/white | list black/white\n'
                'replay "路径" | next | prev | seek 步数 | exit（退出回放）\n'
                '围棋数子：dead 行 列（移除整块）| agree（双方各一次）| resume（争议续弈）')

class ConsoleView:
    def __init__(self, components):
        self.components = components
    def render(self, game):
        return '\n'.join(part for c in self.components if (part := c.render(game)))

class ViewBuilder:
    """先配置组件，再创建视图；组件在客户端中复用。"""
    def __init__(self):
        self.parts = []
    def header(self): self.parts.append(Header()); return self
    def board(self): self.parts.append(BoardView()); return self
    def hints(self): self.parts.append(Hints()); return self
    def build(self): return ConsoleView(tuple(self.parts))

class Client(Table):
    def __init__(self, accounts=None, seed=None):
        super().__init__(accounts, seed)
        self.hints = True
        self.view = ViewBuilder().header().board().build()
        self.help_view = ViewBuilder().hints().build()

    def render(self):
        replay = self.replay
        game = replay.frame if replay else self.game
        seats = replay.seats if replay else self.seats if game else [Seat(u) for u in self.users]
        black, white = self.labels(seats)
        prefix = f'回放 {replay.cursor}/{len(replay.source.events)}\n' if replay else ''
        return (prefix + f'黑X {black}    白O {white}\n' + self.view.render(game) +
                ('\n'+self.help_view.render(game) if self.hints else ''))

    def execute(self, line, password=None):
        try:
            words = shlex.split(line)
            if not words:
                raise GameError('请输入命令，help 显示帮助')
            cmd, *args = words
            if cmd == 'quit' and not args:
                return '已退出', True
            if cmd == 'help' and not args:
                return self.help_view.render(self.game), False
            if cmd == 'hints' and args in (['on'], ['off']):
                self.hints = args == ['on']
                return '操作提示已'+('显示' if self.hints else '隐藏'), False
            if cmd == 'show' and not args:
                return '局面如下', False
            if self.replay:
                if cmd == 'exit' and not args:
                    self.replay = None
                elif cmd in ('next', 'prev') and not args:
                    self.replay.seek(self.replay.cursor + (1 if cmd == 'next' else -1))
                elif cmd == 'seek' and len(args) == 1:
                    self.replay.seek(int(args[0]))
                else:
                    raise GameError('回放只读，请使用 next、prev、seek 或 exit')
                return '成功：'+line, False
            if cmd in ('login', 'register', 'logout', 'list'):
                if len(args) != (2 if cmd in ('login','register') else 1) or args[0] not in ('black','white'):
                    raise GameError('请输入 black 或 white，注册和登录另需用户名')
                side = 1 if args[0] == 'black' else 2
                if cmd == 'list':
                    return '\n'.join(self.accounts.recordings(self.users[side-1])) or '没有关联录像', False
                if cmd == 'logout':
                    self.account(side)
                else:
                    if password is None:
                        from getpass import getpass
                        password = getpass('密码：')
                    self.account(side, args[1], password, cmd == 'register')
                return f'{args[0]} 当前为 '+(self.users[side-1] or '游客'), False
            if cmd == 'new' and len(args) in (2, 4):
                self.new(args[0], int(args[1]), *args[2:])
            elif cmd in ('load','replay') and len(args) == 1:
                self.load(args[0], cmd == 'replay')
            elif not self.game:
                raise GameError('请先new创建对局或load读取存档')
            elif cmd == 'restart' and not args:
                self.restart()
            elif cmd == 'save' and len(args) == 1:
                self.save(args[0])
            elif cmd == 'undo' and not args:
                self.act(cmd)
            elif cmd in ('step', 'auto') and not args:
                if not self.automatic():
                    raise GameError('当前没有 AI 待落子')
            elif self.active and self.seats[self.game.position.turn-1].level:
                raise GameError('当前为 AI 回合，请输入 step 或 auto')
            elif cmd in ('place','dead') and len(args) == 2:
                self.act(cmd, *(int(a) for a in args))
            elif cmd in ('pass','resign','agree','resume') and not args:
                self.act(cmd)
            else:
                raise GameError('未知指令或参数数量不正确')
            count = int(cmd in ('step', 'auto'))
            if cmd not in ('undo','step','save','replay','load'):
                while self.automatic():
                    count += 1
            return '成功：'+line + (f'，AI 执行 {count} 步' if count else ''), False
        except (ValueError, OSError, OverflowError, sqlite3.Error) as error:
            return '错误：'+str(error), False
