import unittest
from boardgame.core import Game, GameError, Position, ReversiRules


class ReversiTest(unittest.TestCase):
    def test_opening(self):
        g = Game('reversi', 8)
        p = g.position
        self.assertEqual(list(g.rules.legal(p, 8, [])), [19, 26, 37, 44])
        for action in [('place', 1, 1), ('pass',), ('place', 4, 4)]:
            with self.assertRaises(GameError):
                g.act(*action)
        self.assertIs(g.position, p)
        g.act('place', 3, 4)
        self.assertEqual(g.position.board.count(1), 4)
        g.undo()
        self.assertEqual(g.position, p)

    def test_eight_rays(self):
        b = [0]*64
        for step in [1, -1, 8, -8, 7, -7, 9, -9]:
            b[27+step], b[27+2*step] = 2, 1
        q = ReversiRules().place(Position(tuple(b)), 27, 8, [])
        self.assertEqual(q.board.count(1), 17)
        self.assertIn('黑方胜', q.result)
        self.assertIn(0, q.board)

    def test_skip_and_end(self):
        g = Game('reversi', 8)
        skips = 0
        while not g.position.result:
            p = g.position
            i = next(g.rules.legal(p, 8, []))
            g.act('place', i//8+1, i%8+1)
            if g.position.passes:
                skips += 1
                self.assertEqual(g.position.turn, p.turn)
        self.assertGreater(skips, 0)
        self.assertEqual(len(g.actions), 60)
        self.assertEqual(g.position.result, '白方胜（黑19，白45）')

    def test_draw(self):
        b = [2]*64
        b[0], b[2] = 0, 1
        b[3:32] = [1]*29
        b[8], b[9] = 2, 2
        b[3], b[4] = 1, 1
        q = ReversiRules().place(Position(tuple(b)), 0, 8, [])
        self.assertEqual(q.phase, 'finished')
        self.assertIn('平局', q.result)
