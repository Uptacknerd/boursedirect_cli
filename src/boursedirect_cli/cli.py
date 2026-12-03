"""Command-line interface for the Bourse Direct API client."""

import argparse
import asyncio
import sys
from typing import Optional

import httpx

from boursedirect_api import BourseDirectClient, SessionPersistenceError

from .errors import CLIError
from .parser import build_parser as _build_parser
from .runner import CLICommandRunner


async def _run(args: argparse.Namespace) -> None:
    runner = CLICommandRunner(client_factory=BourseDirectClient)
    await runner.run(args)


def main(argv: Optional[list[str]] = None) -> int:
    """Run the CLI and return its process exit status."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        asyncio.run(_run(args))
    except (CLIError, httpx.HTTPError, SessionPersistenceError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
