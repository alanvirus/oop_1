"""在固定种子下对同一组对手交换黑白，保存逐局结果。"""
import csv
import random
from pathlib import Path
from boardgame.core import Game
from boardgame.players import Seat


def trial(level, side, seed, size):
    rng = random.Random(seed)
    game = Game('gomoku', size)
    seats = {side: Seat(level=level), 3-side: Seat(level=level-1)}
    while not game.position.result:
        game.act(*seats[game.position.turn].choose(game, rng))
    winner = {'黑': 1, '白': 2, '平': 0}[game.position.result[0]]
    return ('和' if not winner else '胜' if winner == side else '负'), len(game.actions)


if __name__ == '__main__':
    with Path('results/benchmark.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(['棋盘', '高级方', '对手', '执子', '种子', '结果', '手数'])
        for level in (2, 3):
            for side in (1, 2):
                outcomes = []
                for seed in range(30):
                    result, steps = trial(level, side, seed, 8)
                    outcomes.append(result)
                    writer.writerow([8, level, level-1, '黑白'[side-1], seed, result, steps])
                print(level, 'vs', level-1, '黑白'[side-1], {x: outcomes.count(x) for x in '胜和负'}, flush=True)
