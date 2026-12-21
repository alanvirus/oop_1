import unittest
from random import Random
from boardgame.core import Game, GameError
from boardgame.players import Seat, parse_seat, gomoku


class PlayerTests(unittest.TestCase):
    def test_win_block(self):
        for color in (1, 2):
            for level in (2, 3):
                board = (color,)*4+(0,)*60
                self.assertEqual(gomoku(board, 1, 8, level, Random(2)), 4)

    def test_full_games(self):
        for kind in ('gomoku', 'reversi', 'go'):
            g, rng = Game(kind, 8), Random(1)
            while not g.position.result:
                g.act(*Seat(level=g.position.turn).choose(g, rng))
                self.assertLess(len(g.actions), 140)

    def test_human_and_limits(self):
        self.assertIsNone(parse_seat('human','go').choose(None, None))
        with self.assertRaises(GameError):
            parse_seat('ai3','go')
        self.assertEqual(parse_seat('ai3','gomoku').level, 3)
