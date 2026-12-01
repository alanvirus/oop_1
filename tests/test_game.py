import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from boardgame.core import Game, GameError, Position, GoRules, GomokuRules
from boardgame.client import Client
from boardgame.storage import JsonStore

class GameTests(unittest.TestCase):
    def test_sizes(self):
        for n in (8,19): self.assertEqual(len(Game('go',n).position.board),n*n)
        for n in (7,20,True,8.5):
            with self.assertRaises(GameError): Game('go',n)
        with self.assertRaises(GameError): Game('chess',8)

    def test_alternation_and_invalid_atomicity(self):
        g=Game('gomoku',8);g.act('place',1,1);p=g.position
        for rc in ((1,1),(0,1),(9,1),(1,9)):
            with self.assertRaises(GameError):g.act('place',*rc)
            self.assertIs(g.position,p)
        g.act('place',2,2);self.assertEqual(g.position.turn,1)

    def test_four_directions_and_overline(self):
        for dr,dc in ((0,1),(1,0),(1,1),(1,-1)):
            board=[0]*64;r,c=(1,5) if dc<0 else (1,1)
            for k in range(4):board[(r+k*dr)*8+c+k*dc]=1
            p=Position(tuple(board));q=GomokuRules().place(p,(r+4*dr)*8+c+4*dc,8,[p])
            self.assertEqual(q.result,'黑方胜')
        board=[0]*64
        for c in (0,1,2,4,5):board[c]=1
        self.assertEqual(GomokuRules().place(Position(tuple(board)),3,8,[]).result,'黑方胜')

    def test_draw(self):
        # 每两列换色、每行翻色，无水平/竖直/对角五连。
        board=[1+((r+c//2)%2) for r in range(8) for c in range(8)]
        color=board[-1];board[-1]=0
        self.assertEqual(GomokuRules().place(Position(tuple(board),turn=color),63,8,[]).result,'平局')

    def test_capture(self):
        g=Game('go',8)
        for rc in ((1,2),(1,1),(2,1)):g.act('place',*rc)
        self.assertEqual(g.position.board[0],0);self.assertEqual(g.position.captured,(1,0))
        g.undo();self.assertEqual(g.position.board[0],2);self.assertEqual(g.position.captured,(0,0))

    def test_suicide(self):
        b=[0]*64;b[1]=b[8]=1;p=Position(tuple(b),turn=2)
        with self.assertRaises(GameError):GoRules().place(p,0,8,[p])

    def test_capture_before_suicide(self):
        b=[0]*64;b[1]=b[8]=2;b[2]=b[9]=b[16]=1;p=Position(tuple(b))
        q=GoRules().place(p,0,8,[p]);self.assertEqual(q.captured,(2,0))

    def test_ko(self):
        b=[0]*64
        for r,c in ((1,2),(2,1),(3,2)):b[r*8+c]=1
        for r,c in ((2,2),(1,3),(3,3),(2,4)):b[r*8+c]=2
        p=Position(tuple(b));q=GoRules().place(p,2*8+3,8,[p])
        with self.assertRaises(GameError):GoRules().place(q,2*8+2,8,[p,q])
        self.assertEqual(GoRules().place(p,2*8+3,8,[p,replace(q,phase='scoring')]),q)

    def test_pass_score_agreement(self):
        g=Game('go',8);g.act('pass');self.assertEqual(g.position.phase,'playing')
        g.act('pass');self.assertEqual(g.position.phase,'scoring')
        g.act('agree');g.act('agree');self.assertIn('白方胜',g.position.result)
        with self.assertRaises(GameError):g.act('place',1,1)
        g.undo();self.assertEqual(g.position.phase,'scoring')

    def test_dead_resume(self):
        g=Game('go',8);g.act('place',1,1);g.act('place',2,2);g.act('pass');g.act('pass')
        g.act('dead',1,1);self.assertEqual(g.position.board[0],0)
        g.act('agree');g.act('resume');self.assertEqual(g.position.board[0],1)
        self.assertEqual(g.position.phase,'playing');self.assertEqual(g.position.turn,1)

    def test_area(self):
        b=[0]*64
        for i in (1,8):b[i]=1
        # 唯一边界黑色，所有空点都是黑地。
        self.assertEqual(GoRules.score(tuple(b),8),(64,7.5))
        b[63]=2
        self.assertEqual(GoRules.score(tuple(b),8),(3,8.5))

    def test_no_legal_moves(self):
        g=Game('go',8)
        self.assertTrue(g._neither_can_play(Position((1,)*64)))
        self.assertFalse(g._neither_can_play(g.position))

    def test_resign_undo_limit(self):
        g=Game('gomoku',8)
        with self.assertRaises(GameError):g.undo()
        for _ in range(3):g.act('place',1,1);g.undo()
        g.act('resign');self.assertIn('白方胜',g.position.result)
        with self.assertRaises(GameError):g.undo()
        with self.assertRaises(GameError):Game('gomoku',8).act('pass')

    def test_storage_all_phases_and_history(self):
        store=JsonStore()
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'测试 存档.json'
            g=Game('go',8);g.act('place',1,1);g.act('place',2,2);g.undo()
            for action in (None,('pass',),('pass',),('dead',1,1),('agree',),('agree',)):
                if action:g.act(*action)
                store.save(g,path);loaded=store.load(path,None)
                self.assertEqual(loaded.history,g.history);self.assertEqual(loaded.undos,g.undos)

    def test_bad_saves_preserve_current(self):
        c=Client();c.execute('new go 8');old=c.game
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'bad.json'
            base=dict(version=1,kind='go',size=8,actions=[],undos=0)
            bad=[{},[],dict(base,size=20),dict(base,undos=True),dict(base,version=2),dict(base,actions=[['place',1,1],['place',1,1]]),dict(base,actions=[['place',True,1]])]
            for data in bad:
                path.write_text(json.dumps(data));message,_=c.execute(f'load {path}')
                self.assertTrue(message.startswith('错误'));self.assertIs(c.game,old)
            path.write_text('{');self.assertTrue(c.execute(f'load {path}')[0].startswith('错误'))
            path.write_bytes(b'x'*1_000_001);self.assertTrue(c.execute(f'load {path}')[0].startswith('错误'))
            self.assertTrue(c.execute(f'save {path}/no.json')[0].startswith('错误'))

    def test_client_commands(self):
        c=Client()
        for cmd in ('','new go abc','new go 7','oops','place 1 1','"bad'):
            self.assertTrue(c.execute(cmd)[0].startswith('错误'))
        c.execute('new gomoku 8');c.execute('hints off');self.assertNotIn('save "路径"',c.render())
        c.execute('hints on');self.assertIn('save "路径"',c.render())
        for cmd in ('new go 8','place 1','pass','place a b','undo','show x'):
            self.assertTrue(c.execute(cmd)[0].startswith('错误'))
        c.execute('place 1 1');c.execute('restart');self.assertFalse(any(c.game.position.board))
        c.execute('resign');c.execute('new go 19');self.assertEqual(c.game.size,19)
        self.assertTrue(c.execute('quit')[1])

    def test_real_cli(self):
        p=subprocess.run([sys.executable,'main.py'],input='new gomoku 8\nplace 1 1\nundo\nquit\n',text=True,capture_output=True)
        self.assertEqual(p.returncode,0);self.assertIn('成功：undo',p.stdout);self.assertIn('已退出',p.stdout)

if __name__=='__main__':unittest.main(verbosity=2)
