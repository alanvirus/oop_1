"""与输入输出无关的规则策略、游戏会话和不可变快照。"""
from uuid import uuid4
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
    def initial(self, size):
        return Position((0,) * (size * size))

    def legal(self, p, size, history):
        for i, stone in enumerate(p.board):
            if not stone:
                try:
                    self.place(p, i, size, history)
                    yield i
                except GameError:
                    continue

    @abstractmethod
    def place(self, position, index, size, history):
        """返回新状态；失败不得修改旧状态。"""

    def pass_turn(self, position):
        raise GameError('只有围棋允许主动虚着')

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

class ReversiRules(Rules):
    """每条射线必须以己子收尾，不能跨行绕到另一侧。"""
    def initial(self, size):
        board = [0] * (size * size)
        k = size // 2 - 1
        for dr, dc in ((0, 0), (0, 1), (1, 0), (1, 1)):
            board[(k + dr) * size + k + dc] = 1 if dr != dc else 2
        return Position(tuple(board))

    @staticmethod
    def flips(board, index, color, size):
        if board[index]:
            return []
        result = []
        row, col = divmod(index, size)
        for dr, dc in ((1,0), (-1,0), (0,1), (0,-1), (1,1), (1,-1), (-1,1), (-1,-1)):
            r, c = row + dr, col + dc
            line = []
            while 0 <= r < size and 0 <= c < size:
                j = r * size + c
                if board[j] != 3 - color:
                    if board[j] == color:
                        result.extend(line)
                    break
                line.append(j)
                r, c = r + dr, c + dc
        return result

    def legal(self, p, size, history):
        return (i for i, cell in enumerate(p.board)
                if not cell and self.flips(p.board, i, p.turn, size))

    def place(self, p, index, size, history):
        flips = self.flips(p.board, index, p.turn, size)
        if not flips:
            raise GameError('黑白棋必须至少翻转一枚对方棋子')
        board = list(p.board)
        for cell in [index] + flips:
            board[cell] = p.turn
        q = replace(p, board=tuple(board), turn=3-p.turn, passes=0)
        if next(self.legal(q, size, history), None) is not None:
            return q
        # 对手无棋可下时直接跳过，悔棋仍只需撤销本次落子。
        skipped = replace(q, turn=p.turn, passes=1)
        if next(self.legal(skipped, size, history), None) is not None:
            return skipped
        b, w = board.count(1), board.count(2)
        winner = '黑方胜' if b > w else '白方胜' if w > b else '平局'
        return replace(q, phase='finished', result=f'{winner}（黑{b}，白{w}）')


class RuleFactory:
    def __init__(self):
        self._rules = {'gomoku': GomokuRules(), 'go': GoRules(), 'reversi': ReversiRules()}

    def get(self, kind):
        if kind not in self._rules:
            raise GameError('游戏类型只能为 gomoku、go 或 reversi')
        return self._rules[kind]

class Game:
    """快照为备忘录，actions为可校验重放的命令日志。"""
    def __init__(self, kind, size, factory=None):
        if type(size) is not int or not 8 <= size <= 19:
            raise GameError('棋盘大小必须是8至19的整数')
        self.uid = uuid4().hex
        self.kind, self.size = kind, size
        self.rules = (factory or RuleFactory()).get(kind)
        self.history = [self.rules.initial(size)]
        self.actions = []
        # 独立日志保留撤销前的画面，history 只存有效分支。
        self.events = []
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
                # 找到本轮数子的第一帧，保留触发自动数子的最后一手。
                start = len(self.history)-1
                while start and self.history[start-1].phase == 'scoring':
                    start -= 1
                q = replace(self.history[start], phase='playing', passes=0, approvals=0)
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
        self.events.append(self.actions[-1])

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
        self.events.append(['undo'])
