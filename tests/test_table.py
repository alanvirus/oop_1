from pathlib import Path
import tempfile
import unittest
from boardgame.accounts import Accounts
from boardgame.client import Client
from boardgame.core import GameError


class TableTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name)/'棋谱.json'
        self.db = Accounts(Path(temp.name)/'local.db')
        self.client = Client(self.db, 5)

    def test_accounts(self):
        c = self.client
        c.account(1, '小山', 'password1', True)
        c.account(2, '白鹭', 'password2', True)
        with self.assertRaises(GameError):
            c.account(1, '白鹭', 'password2')
        with self.assertRaises(GameError):
            c.account(2, '白鹭', 'wrong')
        c.new('reversi', 8)
        c.act('place', 3, 4)
        c.act('resign')
        c.save(self.file)
        self.assertEqual(self.db.recordings('小山'), [str(self.file.resolve())])
        self.assertNotIn('password', self.file.read_text())
        self.assertEqual(self.db.stats('小山'), (1, 1))
        self.assertEqual(self.db.stats('白鹭'), (1, 0))
        c.load(self.file)
        self.assertEqual(self.db.stats('小山'), (1, 1))
        c.act('undo')
        self.assertEqual(self.db.stats('小山'), (0, 0))
        c.act('resign')
        other = Client(Accounts(self.db.path))
        with self.assertRaises(GameError):
            other.load(self.file)
        other.load(self.file, replay=True)
        other.replay.seek(2)
        self.assertEqual(other.replay.frame.position, c.game.position)
        self.assertEqual(self.db.stats('小山'), (1, 1))
        other.execute('exit')
        other.account(1, '小山', 'password1')
        other.account(2, '白鹭', 'password2')
        other.load(self.file)
        self.assertIn('小山  1局 1胜', other.render())

    def test_replay_undo(self):
        c = self.client
        for cmd in ('new go 8', 'place 1 1','undo','place 2 2','pass','pass','agree','agree'):
            self.assertTrue(c.execute(cmd)[0].startswith('成功'))
        c.save(self.file)
        original = c.game
        c.load(self.file, True)
        self.assertIn('错误', c.execute('resign')[0])
        for cmd, count in [('next',1),('next',0),('prev',1),('seek 0',0),('seek 7',1)]:
            c.execute(cmd)
            self.assertEqual(sum(c.replay.frame.position.board), count)
        self.assertEqual(c.replay.frame.position, original.position)
        c.execute('exit')
        self.assertIs(c.game, original)

    def test_v1(self):
        c = self.client
        c.load('demo/围棋.json')
        c.save(self.file)
        c.load(self.file)
        self.assertEqual(c.game.position.captured, (1,0))

    def test_ai_cli(self):
        c = self.client
        c.execute('new gomoku 8 human ai2')
        c.execute('place 3 3')
        self.assertEqual(len(c.game.events), 2)
        c.execute('resign')
        c.execute('new reversi 8 ai1 ai2')
        self.assertTrue(c.game.position.result)
        self.assertIn('AI 2级', c.render())

    def test_logout_protects_result(self):
        c = self.client
        c.account(1, '棋手', 'local-only', True)
        c.new('gomoku', 8)
        c.act('resign')
        c.account(1)
        with self.assertRaises(GameError):
            c.act('undo')
        self.assertEqual(self.db.stats('棋手'), (1,0))

    def test_recorded_match(self):
        c = self.client
        c.load('demo/黑白棋.json', True)
        c.replay.seek(3)
        self.assertEqual(sum(bool(x) for x in c.replay.frame.position.board), 5)
        c.replay.seek(62)
        self.assertEqual(c.replay.frame.position.result, '白方胜（黑19，白45）')

    def test_auto_scoring_resume(self):
        from unittest.mock import patch
        c = self.client
        c.new('go', 8)
        with patch.object(c.game, '_neither_can_play', return_value=True):
            c.act('place', 2, 1)
        self.assertEqual(c.game.position.phase, 'scoring')
        c.act('dead', 2, 1)
        c.act('resume')
        self.assertEqual(c.game.position.board[8], 1)
        self.assertEqual(c.game.position.turn, 2)
