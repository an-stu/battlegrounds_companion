from __future__ import annotations

import argparse
import json
import webbrowser
from pathlib import Path

from .card_db import default_database
from .powerlog import newest_power_log, parse_power_log
from .server import run_server
from .simulator import simulate


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="bg-companion", description="本地酒馆战棋助手")
    sub = root.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="启动本地网页仪表盘")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--log", type=Path)
    serve.add_argument("--no-browser", action="store_true")
    inspect = sub.add_parser("inspect", help="解析一次 Power.log 并输出 JSON")
    inspect.add_argument("--log", type=Path)
    cards = sub.add_parser("cards", help="搜索当前版本战棋卡池")
    cards.add_argument("query", nargs="?", default="")
    cards.add_argument("--tier", type=int, default=0)
    simulation = sub.add_parser("simulate", help="从 JSON 文件运行近似胜率模拟")
    simulation.add_argument("input", type=Path)
    return root


def main() -> None:
    args = parser().parse_args()
    if args.command == "serve":
        if not args.no_browser:
            webbrowser.open(f"http://{args.host}:{args.port}")
        run_server(args.host, args.port, args.log)
    elif args.command == "inspect":
        path = args.log or newest_power_log()
        if not path:
            raise SystemExit("没有找到 /Applications/Hearthstone/Logs 下的 Power.log")
        print(json.dumps(parse_power_log(path).snapshot(), ensure_ascii=False, indent=2))
    elif args.command == "cards":
        print(json.dumps(default_database().search(args.query, args.tier), ensure_ascii=False, indent=2))
    elif args.command == "simulate":
        print(json.dumps(simulate(json.loads(args.input.read_text(encoding="utf-8"))), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
