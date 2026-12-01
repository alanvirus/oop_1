#!/usr/bin/env python3
from boardgame.client import Client

def main():
    client = Client()
    print(client.render())
    while True:
        try:
            line = input('> ')
        except (EOFError, KeyboardInterrupt):
            print('\n已退出')
            break
        message, done = client.execute(line)
        print(message)
        if done:
            break
        print(client.render())

if __name__ == '__main__':
    main()
