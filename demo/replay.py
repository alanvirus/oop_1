"""在项目根目录运行 python3 demo/replay.py，复现控制台用例和第二阶段对局记录。"""
from pathlib import Path
import os
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
os.chdir(root)
from boardgame.client import Client
client=Client(seed=7)
for command in (root/'demo/commands.txt').read_text().splitlines():
    print('> '+command)
    message,done=client.execute(command)
    print(message)
    if done:break
    print(client.render())
