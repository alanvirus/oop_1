"""标准库 Web 入口。只提供固定静态资源与同源 JSON 请求。"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from threading import Lock
from boardgame.accounts import Accounts
from boardgame.rooms import Room
from boardgame.core import GameError

ROOT = Path(__file__).resolve().parent


class Lobby:
    def __init__(self, directory, seed=None):
        self.directory = Path(directory).resolve()/'games'
        self.directory.mkdir(exist_ok=True, parents=True)
        self.db = Accounts(self.directory.parent/'users.db')
        self.sessions, self.rooms = {}, {}
        self.lock, self.seed = Lock(), seed

    def request(self, data):
        with self.lock:
            if data['cmd'] == 'open':
                room = Room(self.db, self.directory, self.seed)
                self.sessions[room.host] = self.rooms[room.code] = room
                token = room.host
            elif data['cmd'] == 'join':
                room = self.rooms.get(data['code'])
                if not room:
                    raise GameError('房间号错误')
                token = room.join()
                self.sessions[token] = room
            else:
                token = data['token']
                room = self.sessions.get(token)
                if not room:
                    raise GameError('连接已失效，请刷新页面')
        if data['cmd'] in ('open','join'):
            return dict(token=token, **room.update(token, {'cmd':'poll'}))
        return room.update(token, data)


class Handler(BaseHTTPRequestHandler):
    def reply(self, body, mime='application/json'):
        self.send_response(200)
        self.send_header('Content-Type', mime+'; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        asset = {'/': ('index.html','text/html'), '/style.css': ('style.css','text/css'),
                 '/app.js': ('app.js','text/javascript')}.get(self.path)
        if not asset:
            return self.send_error(404)
        self.reply((ROOT/'web'/asset[0]).read_bytes(), asset[1])

    def do_POST(self):
        if self.path != '/api' or self.headers.get_content_type() != 'application/json':
            return self.send_error(400)
        if self.headers.get('Origin', 'http://'+self.headers['Host']) != 'http://'+self.headers['Host']:
            return self.send_error(403)
        try:
            length = int(self.headers['Content-Length'])
            if not 0 < length <= 8192:
                raise GameError('请求大小错误')
            answer = self.server.lobby.request(json.loads(self.rfile.read(length)))
        except GameError as error:
            answer = {'error': str(error)}
        except (OSError, sqlite3.Error):
            answer = {'error': '文件或数据库操作失败，请检查文件名和权限'}
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, RecursionError):
            answer = {'error': '请求参数错误'}
        self.reply(json.dumps(answer).encode())

    def log_message(self, *args):
        pass


def create_server(host='127.0.0.1', port=8765, directory=ROOT/'local', seed=None):
    server = ThreadingHTTPServer((host, port), Handler)
    server.lobby = Lobby(directory, seed)
    return server


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', default=8765, type=int)
    parser.add_argument('--data', dest='directory', default=ROOT/'local')
    parser.add_argument('--seed', type=int)
    with create_server(**vars(parser.parse_args())) as server:
        print('浏览器打开 http://%s:%d/  停止服务请按 Ctrl+C' % server.server_address, flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
