"""与输入输出无关的规则策略、游戏会话和不可变快照。"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, replace

class GameError(ValueError):
    """可以向玩家展示的业务错误。"""

@dataclass(frozen=True)
class Position:
    board: tuple
    turn: int = 1
    passes: int = 0
    result: str = ''
    captured: tuple = (0, 0)
    phase: str = 'playing'
    approvals: int = 0

class Board:
    @staticmethod
    def neighbors(index, size):
        row, col = divmod(index, size)
        for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            r, c = row + dr, col + dc
            if 0 <= r < size and 0 <= c < size:
                yield r * size + c

    @staticmethod
    def group(board, index, size):
        color = board[index]
        group, liberties, stack = {index}, set(), [index]
        while stack:
            for j in Board.neighbors(stack.pop(), size):
                if board[j] == 0:
                    liberties.add(j)
                elif board[j] == color and j not in group:
                    group.add(j)
                    stack.append(j)
        return group, liberties

class Rules(ABC):
    @abstractmethod
    def place(self, position, index, size, history):
        """返回新状态；失败不得修改旧状态。"""

    def pass_turn(self, position):
        raise GameError('五子棋不允许虚着')

class GomokuRules(Rules):
    def place(self, p, index, size, history):
        board = list(p.board)
        board[index] = p.turn
        row, col = divmod(index, size)
        win = False
        for dr, dc in ((1, 0), (0, 1), (1, 1), (1, -1)):
            count = 1
            for sign in (-1, 1):
                r, c = row + sign * dr, col + sign * dc
                while 0 <= r < size and 0 <= c < size and board[r * size + c] == p.turn:
                    count += 1
                    r, c = r + sign * dr, c + sign * dc
            win |= count >= 5
        result = ('黑方胜' if p.turn == 1 else '白方胜') if win else ('平局' if all(board) else '')
        return replace(p, board=tuple(board), turn=3-p.turn, result=result,
                       phase='finished' if result else 'playing')

class GoRules(Rules):
    def place(self, p, index, size, history):
        board = list(p.board)
        board[index] = p.turn
        captured = set()
        for j in Board.neighbors(index, size):
            if board[j] == 3-p.turn:
                group, liberties = Board.group(board, j, size)
                if not liberties:
                    captured.update(group)
        for j in captured:
            board[j] = 0
        if not Board.group(board, index, size)[1]:
            raise GameError('禁入点：落子后己方棋块无气')
        if tuple(board) in {old.board for old in history if old.phase == 'playing'}:
            raise GameError('劫争：落子不得重复历史棋盘')
        counts = list(p.captured)
        counts[p.turn-1] += len(captured)
        return replace(p, board=tuple(board), turn=3-p.turn, passes=0, captured=tuple(counts))

    def pass_turn(self, p):
        passes = p.passes + 1
        return replace(p, turn=3-p.turn, passes=passes,
                       phase='scoring' if passes >= 2 else 'playing', approvals=0)

    @staticmethod
    def score(board, size, komi=7.5):
        scores = [board.count(1), board.count(2) + komi]
        visited = set()
        for i, cell in enumerate(board):
            if cell or i in visited:
                continue
            region, borders, stack = {i}, set(), [i]
            while stack:
                for j in Board.neighbors(stack.pop(), size):
                    if board[j]:
                        borders.add(board[j])
                    elif j not in region:
                        region.add(j)
                        stack.append(j)
            visited.update(region)
            if len(borders) == 1:
                scores[next(iter(borders))-1] += len(region)
        return tuple(scores)

class RuleFactory:
    def __init__(self):
        self._rules = {'gomoku': GomokuRules(), 'go': GoRules()}

    def get(self, kind):
        if kind not in self._rules:
            raise GameError('游戏类型只能为 gomoku 或 go')
        return self._rules[kind]

class Game:
    """快照为备忘录，actions为可校验重放的命令日志。"""
    def __init__(self, kind, size, factory=None):
        if type(size) is not int or not 8 <= size <= 19:
            raise GameError('棋盘大小必须是8至19的整数')
        self.kind, self.size = kind, size
        self.rules = (factory or RuleFactory()).get(kind)
        self.history = [Position((0,) * (size * size))]
        self.actions = []
        self.undos = 0
        self.undo_limit = 3

    @property
    def position(self):
        return self.history[-1]

    def _index(self, row, col):
        if type(row) is not int or type(col) is not int or not (1 <= row <= self.size and 1 <= col <= self.size):
            raise GameError('坐标越界，行列均从1开始')
        return (row-1)*self.size + col-1

    def act(self, command, *args):
        p = self.position
        if p.phase == 'finished':
            raise GameError('棋局已结束，请新建、重开或悔棋')
        if command == 'resign' and not args:
            q = replace(p, result='白方胜（黑方认负）' if p.turn == 1 else '黑方胜（白方认负）', phase='finished')
        elif p.phase == 'scoring':
            if command == 'dead' and len(args) == 2:
                i = self._index(*args)
                if not p.board[i]:
                    raise GameError('请选择待移除的死子棋块')
                board = list(p.board)
                for j in Board.group(board, i, self.size)[0]:
                    board[j] = 0
                q = replace(p, board=tuple(board), approvals=0)
            elif command == 'agree' and not args:
                q = replace(p, turn=3-p.turn, approvals=p.approvals+1)
                if q.approvals == 2:
                    black, white = GoRules.score(q.board, self.size)
                    result = f'{"黑方胜" if black > white else "白方胜" if white > black else "平局"}（黑{black:g}，白{white:g}）'
                    q = replace(q, phase='finished', result=result)
            elif command == 'resume' and not args:
                # 回到连续虚着之前的完整棋盘，撤销所有死子标记。
                base = next(x for x in reversed(self.history) if x.phase == 'playing' and x.passes == 0)
                q = replace(base, phase='playing', passes=0, approvals=0)
            else:
                raise GameError('数子阶段：dead 行 列、agree 或 resume')
        elif command == 'place' and len(args) == 2:
            i = self._index(*args)
            if p.board[i]:
                raise GameError('此位置已有棋子')
            q = self.rules.place(p, i, self.size, self.history)
            if self.kind == 'go' and self._neither_can_play(q):
                q = replace(q, phase='scoring', approvals=0)
        elif command == 'pass' and not args:
            q = self.rules.pass_turn(p)
        else:
            raise GameError('命令或参数不合法')
        self.history.append(q)
        self.actions.append([command, *args])

    def _neither_can_play(self, p):
        for color in (1, 2):
            for i, cell in enumerate(p.board):
                if not cell:
                    try:
                        self.rules.place(replace(p, turn=color), i, self.size, self.history+[p])
                        return False
                    except GameError:
                        pass
        return True

    def undo(self):
        if len(self.history) == 1:
            raise GameError('没有可悔的操作')
        if self.undos >= self.undo_limit:
            raise GameError('本局悔棋已达3次上限')
        self.history.pop()
        self.actions.pop()
        self.undos += 1
