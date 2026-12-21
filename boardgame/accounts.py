"""账号、战绩和按账号索引的棋谱均在同一台机器上保存。"""
from contextlib import closing
from hashlib import pbkdf2_hmac
from hmac import compare_digest
import re
import secrets
import sqlite3
from pathlib import Path
from .core import GameError


class Accounts:
    def __init__(self, path=None):
        path = Path(path or Path(__file__).resolve().parents[1]/'local'/'users.db')
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users(
                    name TEXT PRIMARY KEY, salt BLOB NOT NULL, digest BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS scores(
                    game TEXT, name TEXT, win INTEGER, PRIMARY KEY(game,name));
                CREATE TABLE IF NOT EXISTS recordings(
                    name TEXT, file TEXT, PRIMARY KEY(name,file));
            """)

    def connect(self):
        return sqlite3.connect(self.path)

    def authenticate(self, name, password, register=False):
        if not re.fullmatch(r'[\w-]{1,20}', name) or name in ('游客','AI'):
            raise GameError('用户名限 1 至 20 个中英文、数字、下划线或短横线，不能用游客或 AI')
        if not 1 <= len(password) <= 128:
            raise GameError('密码长度须为 1 至 128 个字符')
        with closing(self.connect()) as db, db:
            user = db.execute('SELECT salt,digest FROM users WHERE name=?', (name,)).fetchone()
            salt = user[0] if user else secrets.token_bytes(16)
            digest = pbkdf2_hmac('sha256', password.encode(), salt, 600000)
            if register:
                if user:
                    raise GameError('用户名已注册')
                db.execute('INSERT INTO users VALUES(?,?,?)', (name, salt, digest))
            elif not user or not compare_digest(user[1], digest):
                raise GameError('用户名或密码错误')

    def stats(self, name):
        with closing(self.connect()) as db:
            return db.execute('SELECT count(*),coalesce(sum(win),0) FROM scores WHERE name=?',
                              (name,)).fetchone()

    def settle(self, game, seats):
        # 以对局和账号为键，终局悔棋撤回本局，读档和回放不触发结算。
        with closing(self.connect()) as db, db:
            for side, seat in enumerate(seats, 1):
                if not seat.name:
                    continue
                db.execute('DELETE FROM scores WHERE game=? AND name=?', (game.uid, seat.name))
                if game.position.result:
                    win = int(game.position.result.startswith('黑白'[side-1]+'方胜'))
                    db.execute('INSERT INTO scores VALUES(?,?,?)', (game.uid, seat.name, win))

    def index(self, path, seats):
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM recordings WHERE file=?', (str(path),))
            for seat in seats:
                if seat.name:
                    db.execute('INSERT INTO recordings VALUES(?,?)', (seat.name, str(path)))

    def recordings(self, name):
        with closing(self.connect()) as db:
            return [r[0] for r in db.execute(
                'SELECT file FROM recordings WHERE name=? ORDER BY rowid DESC', (name,))]
