from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .commands import CommandRouter
from .config import ConfigError, load_config
from .scheduler import build_current_brief, run_scheduler, send_brief_once


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
        if args.command == "validate":
            response = CommandRouter(config).route("/ops validate")
            print(response.content)
            return 0
        if args.command == "brief":
            print(build_current_brief(config))
            return 0
        if args.command == "send-once":
            channels = tuple(args.channel or ())
            results = send_brief_once(config, channel_names=channels or None, dry_run=args.dry_run)
            for result in results:
                status = "dry-run" if result.dry_run else f"HTTP {result.status_code}"
                print(f"{result.channel_name}: {result.method} {status}")
            return 0
        if args.command == "scheduler":
            run_scheduler(config)
            return 0
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Scheduler stopped.", file=sys.stderr)
        return 130
    parser.print_help()
    return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="discord-ops-brief-bot",
        description="Build and deliver deterministic Discord operations briefings.",
    )
    config_parent = argparse.ArgumentParser(add_help=False)
    config_parent.add_argument(
        "--config",
        type=Path,
        default=Path("config.json"),
        help="Path to config JSON. Defaults to ./config.json.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("validate", parents=[config_parent], help="Validate config and safety boundaries.")
    subparsers.add_parser("brief", parents=[config_parent], help="Fetch endpoints and print a local brief preview.")

    send_once = subparsers.add_parser(
        "send-once",
        parents=[config_parent],
        help="Fetch endpoints and send one Discord briefing.",
    )
    send_once.add_argument("--channel", action="append", help="Channel name to send to. Can be repeated.")
    send_once.add_argument("--dry-run", action="store_true", help="Build the brief and payload selection without posting.")

    subparsers.add_parser("scheduler", parents=[config_parent], help="Run enabled schedules forever.")
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
