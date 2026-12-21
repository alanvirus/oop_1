"""座位只提供下一条指令，落子仍由 Game 统一校验。"""
import math
import random
from dataclasses import dataclass
from functools import lru_cache
from .core import GameError, Board


@dataclass(frozen=True)
class Seat:
    name: str = ''
    level: int = 0

    @property
    def label(self):
        return f'AI {self.level}级' if self.level else self.name or '游客'

    def choose(self, game, rng):
        if not self.level:
            return None
        p, n = game.position, game.size
        if p.phase == 'scoring':
            return ('agree',)
        if game.kind == 'gomoku':
            i = gomoku(p.board, p.turn, n, self.level, rng)
        elif game.kind == 'reversi':
            moves = list(game.rules.legal(p, n, game.history))
            if self.level == 1:
                i = rng.choice(moves)
            else:
                def value(m):
                    r, c = divmod(m, n)
                    edge = sum(x in (0, n-1) for x in (r, c))
                    return (100 if edge == 2 else 6*edge) + len(
                        game.rules.flips(p.board, m, p.turn, n))
                i = max(moves, key=value)
        else:
            # 避免无意义地在己方眼内填子。过长的机器对局主动收官。
            if len(game.actions) >= n*n*2 or (p.passes and len(game.actions) >= n*n//2):
                return ('pass',)
            moves = [i for i in game.rules.legal(p, n, game.history)
                     if any(p.board[j] != p.turn for j in Board.neighbors(i, n))]
            if not moves:
                return ('pass',)
            if self.level == 1:
                i = rng.choice(moves)
            else:
                def value(m):
                    q = game.rules.place(p, m, n, game.history)
                    return 10*sum(q.captured) + len(Board.group(q.board, m, n)[1])
                i = max(moves, key=value)
        return ('place', i//n+1, i%n+1)


def parse_seat(mode, kind, user=''):
    if mode == 'human':
        return Seat(user)
    if mode in ('ai1', 'ai2') or (mode == 'ai3' and kind == 'gomoku'):
        return Seat(level=int(mode[-1]))
    raise GameError('可选 human、ai1、ai2，五子棋另支持 ai3')


@lru_cache(maxsize=12)
def windows(n):
    """缓存所有恰好五格的线段，供双方共用。"""
    return tuple(tuple(i+k*(dr*n+dc) for k in range(5))
                 for i in range(n*n) for dr, dc in ((1,0),(0,1),(1,1),(1,-1))
                 if 0 <= i//n+4*dr < n and 0 <= i%n+4*dc < n)


def rank_moves(board, color, n, rng, strong):
    attack, block = [0]*len(board), [0]*len(board)
    weights = (0, 1, 12, 220, 100000)
    for line in windows(n):
        a, b, c, d, e = line
        cells = (board[a], board[b], board[c], board[d], board[e])
        own, other = cells.count(color), cells.count(3-color)
        if own and other or not (own or other):
            continue
        target = attack if own else block
        weight = weights[own or other]
        for i in line:
            if not board[i]:
                target[i] = target[i]+weight if strong else max(target[i], weight)
    empty = [i for i, stone in enumerate(board) if not stone]
    rng.shuffle(empty)
    wins = [i for i in empty if attack[i] >= 100000]
    threats = [i for i in empty if block[i] >= 100000]
    if wins or threats:
        return (wins or threats)[:1], bool(wins)
    if strong:
        empty.sort(key=lambda i: attack[i]*1.2+block[i], reverse=True)
    else:
        empty.sort(key=lambda i: max(attack[i]*1.1, block[i]), reverse=True)
    return empty, False


def gomoku(board, color, n, level, rng):
    if level == 1:
        return rng.choice([i for i, stone in enumerate(board) if not stone])
    if level == 2:
        return rank_moves(board, color, n, rng, False)[0][0]
    if not any(board):
        return (n//2)*n + n//2
    return search(board, color, n, rng)


class Node:
    """收益从上一手的角度累计，轮到对手时也按自身收益选子节点。"""
    def __init__(self, board, turn, n, rng, move=None, won=False):
        self.board, self.turn, self.move = board, turn, move
        self.winner = 3-turn if won else 0
        self.visits, self.reward, self.children = 0, 0., []
        ranked, self.immediate = ([], False) if won else rank_moves(board, turn, n, rng, True)
        self.untried = ranked[:5][::-1]

    def select(self):
        factor = 1.4 * math.log(self.visits)
        return max(self.children, key=lambda c: c.reward/c.visits + math.sqrt(factor/c.visits))

    def expand(self, n, rng):
        m = self.untried.pop()
        board = self.board[:m] + (self.turn,) + self.board[m+1:]
        child = Node(board, 3-self.turn, n, rng, m, self.immediate)
        self.children.append(child)
        return child

    def rollout(self, n, rng):
        if self.winner:
            return self.winner
        board, turn = list(self.board), self.turn
        for step in range(7):
            moves, won = rank_moves(board, turn, n, rng, True)
            if won:
                return turn
            if not moves:
                break
            m = moves[0] if rng.random() < .85 else rng.choice(moves[:3])
            board[m] = turn
            turn = 3-turn
        return 0


def search(board, color, n, rng):
    root = Node(board, color, n, rng)
    if len(root.untried) == 1:
        return root.untried[0]
    for _ in range(48):
        node, path = root, [root]
        while not node.untried and node.children:
            node = node.select()
            path.append(node)
        if node.untried:
            node = node.expand(n, rng)
            path.append(node)
        winner = node.rollout(n, rng)
        for ancestor in path:
            ancestor.visits += 1
            ancestor.reward += .5 if not winner else float(winner != ancestor.turn)
    return max(root.children, key=lambda c: c.visits).move
