from pathlib import Path
import tempfile
import unittest
from boardgame.core import GameError
from server import Lobby


class RoomTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.api = Lobby(temp.name, 10).request
        self.host = self.api(dict(cmd='open'))['token']

    def test_sync(self):
        for side in (1, 2):
            host = self.api(dict(cmd='open'))['token']
            s = self.api(dict(cmd='new',token=host,rev=0,side=side,kind='reversi',
                              size=8,modes=['human','human']))
            with self.assertRaises(GameError):
                self.api(dict(cmd='place',token=host,rev=1,row=3,col=4))
            peer = self.api(dict(cmd='join',code=s['code']))['token']
            with self.assertRaises(GameError):
                self.api(dict(cmd='join',code=s['code']))
            black, white = (host,peer) if side == 1 else (peer,host)
            for token, rev in ((white,2),(black,1)):
                with self.assertRaises(GameError):
                    self.api(dict(cmd='place',token=token,rev=rev,row=3,col=4))
            first = self.api(dict(cmd='place',token=black,rev=2,row=3,col=4))
            self.assertEqual(first['board'],self.api(dict(cmd='poll',token=white))['board'])
            self.api(dict(cmd='undo',token=white,rev=3))
            second = self.api(dict(cmd='poll',token=black))
            self.assertEqual(second['board'],s['board'])
            self.assertEqual(second['undos'],1)
            self.api(dict(cmd='resign',token=black,rev=4))
            self.assertIn('白方胜',self.api(dict(cmd='poll',token=white))['result'])

    def test_files_and_replay(self):
        def do(cmd, rev, **kw):
            return self.api(dict(cmd=cmd,token=self.host,rev=rev,**kw))
        do('new',0,side=0,kind='gomoku',size=8,modes=['human','ai2'])
        do('place',1,row=4,col=4)
        end = do('ai',2)
        with self.assertRaises(GameError):
            do('save',3,file='../outside')
        do('save',3,file='demo')
        do('replay',4,file='demo')
        self.assertEqual(do('seek',5,step=2)['board'],end['board'])
        self.assertEqual(do('exit',6)['board'],end['board'])
        self.assertEqual(do('load',7,file='demo')['board'],end['board'])
