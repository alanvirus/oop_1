"""客户端只解析命令和渲染组件，不判断落子规则。"""
import shlex
from .core import Game, GameError, RuleFactory, GoRules
from .storage import JsonStore

class Header:
    def render(self, game):
        if game is None:
            return '棋类对战平台 / 尚未开始'
        p = game.position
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
        return ('new gomoku/go 大小 | restart | place 行 列 | pass | undo | resign\n'
                'save "路径" | load "路径" | hints on/off | show | help | quit\n'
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

class Client:
    def __init__(self):
        self.factory = RuleFactory()
        self.store = JsonStore()
        self.game = None
        self.hints = True
        self.view = ViewBuilder().header().board().build()
        self.help_view = ViewBuilder().hints().build()

    def render(self):
        return self.view.render(self.game) + ('\n'+self.help_view.render(self.game) if self.hints else '')

    def execute(self, line):
        try:
            words = shlex.split(line)
            if not words:
                raise GameError('请输入命令；help显示帮助')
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
            if cmd == 'new' and len(args) == 2:
                if self.game and self.game.position.phase != 'finished':
                    raise GameError('当前对局未结束，请先认负或使用restart')
                self.game = Game(args[0], int(args[1]), self.factory)
            elif cmd == 'load' and len(args) == 1:
                candidate = self.store.load(args[0], self.factory)
                self.game = candidate
            elif not self.game:
                raise GameError('请先new创建对局或load读取存档')
            elif cmd == 'restart' and not args:
                self.game = Game(self.game.kind, self.game.size, self.factory)
            elif cmd == 'save' and len(args) == 1:
                self.store.save(self.game, args[0])
            elif cmd == 'undo' and not args:
                self.game.undo()
            elif cmd in ('place','dead') and len(args) == 2:
                self.game.act(cmd, *(int(a) for a in args))
            elif cmd in ('pass','resign','agree','resume') and not args:
                self.game.act(cmd)
            else:
                raise GameError('未知指令或参数数量不正确')
            return '成功：'+line, False
        except (ValueError, OSError, OverflowError) as error:
            return '错误：'+str(error), False
