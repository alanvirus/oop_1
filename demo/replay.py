"""在临时目录中复现控制台用例，不覆盖用户的同名存档。"""
from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from boardgame.accounts import Accounts
from boardgame.client import Client


def run():
    with TemporaryDirectory() as temp:
        original = Path.cwd()
        try:
            os.chdir(temp)
            client = Client(Accounts(Path(temp)/'local'/'users.db'), seed=7)
            for command in (root/'demo/commands.txt').read_text(encoding='utf-8').splitlines():
                print('> '+command)
                message, done = client.execute(command)
                print(message)
                if done:
                    break
                print(client.render())
        finally:
            os.chdir(original)


if __name__ == '__main__':
    run()
