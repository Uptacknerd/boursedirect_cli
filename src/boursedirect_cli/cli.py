"""Command-line interface for the Bourse Direct API client."""

import argparse
import asyncio
import getpass
import json
import sys
from collections.abc import Mapping
from typing import Any, Optional

import httpx

from boursedirect_api import BourseDirectClient


class CLIError(Exception):
    """An expected command-line operation error."""


_REDACTED = "[REDACTED]"
_SENSITIVE_KEY_PARTS = ("password", "cookie", "token", "session", "trusted_device")


def _redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            key: (
                _redact(item)
                if str(key).lower().endswith("sessions") and isinstance(item, list)
                else (
                    _REDACTED
                    if str(key).lower() == "id"
                    or any(
                        part in str(key).lower() for part in _SENSITIVE_KEY_PARTS
                    )
                    else _redact(item)
                )
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _print_result(result: Any) -> None:
    print(json.dumps(_redact(result), ensure_ascii=False, indent=2))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="boursedirect",
        description="Use Bourse Direct authentication and session features.",
    )
    parser.add_argument("--branding", default="boursedirect")
    parser.add_argument("--user-agent", help="Override the default browser User-Agent")
    commands = parser.add_subparsers(dest="command", required=True)

    login = commands.add_parser("login", help="Sign in")
    login.add_argument("username")
    login.add_argument(
        "--two-factor",
        choices=("totp", "otp"),
        help="Complete a TOTP or email/SMS OTP challenge during this command",
    )
    login.add_argument(
        "--trusted-device",
        action="store_true",
        help="Remember this device after successful two-factor validation",
    )

    restore = commands.add_parser("restore-session", help="Restore a saved session")
    restore.add_argument("username")

    for name, help_text in (
        ("verify-session", "Verify a saved session"),
        ("get-sessions", "List active sessions"),
        ("generate-otp", "Send an OTP to the account"),
        ("logout", "End the saved session"),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("username")

    delete = commands.add_parser("delete-session", help="Delete an active session")
    delete.add_argument("username")
    delete.add_argument("session_id")

    commands.add_parser("get-2fa-state", help="Show two-factor configuration")
    return parser


async def _run(args: argparse.Namespace) -> None:
    async with BourseDirectClient(
        branding=args.branding, user_agent=args.user_agent
    ) as client:
        if args.command == "login":
            password = getpass.getpass("Password: ")
            if args.two_factor is None:
                _print_result(await client.login(args.username, password))
                return

            await client.login_with_2fa(args.username, password)
            if args.two_factor == "otp":
                await client.generate_otp()
                prompt = "Email/SMS code: "
                validate = client.validate_otp
            else:
                prompt = "Authenticator code: "
                validate = client.validate_totp
            code = getpass.getpass(prompt)
            _print_result(
                await validate(code, trusted_device=args.trusted_device)
            )
            return

        if args.command == "get-2fa-state":
            _print_result(await client.get_2fa_state())
            return

        if args.command == "restore-session":
            restored = await client.restore_session(args.username)
            _print_result({"restored": restored})
            return

        if not await client.restore_session(args.username):
            raise CLIError(
                f"No saved session found for {args.username!r}; sign in first."
            )

        if args.command == "verify-session":
            result = await client.verify_session()
        elif args.command == "get-sessions":
            result = await client.get_sessions()
        elif args.command == "generate-otp":
            result = await client.generate_otp()
        elif args.command == "delete-session":
            result = await client.delete_session(args.session_id)
        elif args.command == "logout":
            await client.logout()
            result = {"status": "logged out"}
        else:
            raise CLIError(f"Unsupported command: {args.command}")
        _print_result(result)


def main(argv: Optional[list[str]] = None) -> int:
    """Run the CLI and return its process exit status."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        asyncio.run(_run(args))
    except (CLIError, httpx.HTTPError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
