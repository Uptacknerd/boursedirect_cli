"""Command-line interface for the Bourse Direct API client."""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Mapping
from typing import Any, Optional

import httpx

from boursedirect_api import BourseDirectClient, SessionPersistenceError
from boursedirect_api.two_factor import (
    get_enabled_2fa_methods,
    normalize_2fa_method,
)


class CLIError(Exception):
    """An expected command-line operation error."""


def _select_2fa_method(methods: list[str], preferred: Optional[str]) -> str:
    if preferred is not None:
        method = normalize_2fa_method(preferred)
        if method is None:
            raise CLIError(f"Unsupported 2FA method: {preferred!r}")
        if method not in methods:
            raise CLIError(f"2FA method {preferred!r} is not enabled")
        return method
    if len(methods) == 1:
        return methods[0]

    choice = input(f"2FA method ({'/'.join(methods)}): ").strip().casefold()
    choice = normalize_2fa_method(choice) or choice
    if choice not in methods:
        raise CLIError("Select one of the enabled 2FA methods")
    return choice


def _print_sessions(result: Any) -> None:
    if isinstance(result, Mapping) and result.get("success") is False:
        raise CLIError("Bourse Direct could not retrieve active sessions.")
    sessions = result.get("sessions") if isinstance(result, Mapping) else result
    if not isinstance(sessions, list) or not all(
        isinstance(session, Mapping) for session in sessions
    ):
        raise CLIError("Bourse Direct returned an invalid sessions response")
    if not sessions:
        print("No active sessions found.")
        return

    print(f"Active sessions: {len(sessions)}")
    for index, session in enumerate(sessions, start=1):
        status = session.get("status")
        if isinstance(status, str) and status:
            print(f"Session {index}: {status}.")
        else:
            print(f"Session {index}.")


def _print_two_factor_state(result: Any) -> None:
    if not isinstance(result, Mapping):
        raise CLIError("Bourse Direct returned an invalid 2FA state response")
    if result.get("success") is False:
        raise CLIError("Bourse Direct could not retrieve the 2FA state.")
    state = result.get("state")
    if isinstance(state, str) and state.strip():
        print(f"Two-factor authentication state: {state.replace('_', ' ').lower()}.")
        return
    enabled = result.get("enabled")
    if isinstance(enabled, bool):
        status = "enabled" if enabled else "disabled"
        print(f"Two-factor authentication is {status}.")
        return
    raise CLIError("Bourse Direct returned an unrecognized 2FA state")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="boursedirect",
        description="Use Bourse Direct authentication and session features.",
    )
    parser.add_argument("--branding", default="boursedirect")
    parser.add_argument("--user-agent", help="Override the default browser User-Agent")
    commands = parser.add_subparsers(dest="command", required=True)

    login = commands.add_parser("login", help="Sign in")
    login.add_argument("username", nargs="?")
    login.add_argument(
        "--two-factor",
        choices=("totp", "otp"),
        help="Select TOTP or SMS when multiple enabled 2FA methods are available",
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
    if args.command == "login" and args.username is None:
        args.username = input("Username: ")

    async with BourseDirectClient(
        branding=args.branding, user_agent=args.user_agent
    ) as client:
        if args.command == "login":
            password = getpass.getpass("Password: ")
            result = await client.login(args.username, password)
            if result.get("two_factor_required"):
                active_systems = await client.get_2fa_active_systems()
                state = await client.get_2fa_state()
                if str(state.get("state", "")).casefold() != "activated":
                    raise CLIError("Bourse Direct did not confirm that 2FA is active")

                method = _select_2fa_method(
                    get_enabled_2fa_methods(active_systems), args.two_factor
                )
                if method == "sms":
                    await client.generate_otp()
                    prompt = "Email/SMS code: "
                else:
                    prompt = "Authenticator code: "
                code = getpass.getpass(prompt)
                await client.login_with_2fa(
                    args.username,
                    password,
                    code,
                    method=method,
                    trusted_device=args.trusted_device,
                )

            print("Authentication successful.")
            return

        if args.command == "get-2fa-state":
            _print_two_factor_state(await client.get_2fa_state())
            return

        if args.command == "restore-session":
            restored = await client.restore_session(args.username)
            if not restored:
                raise CLIError(
                    f"No saved session found for {args.username!r}; sign in first."
                )
            print("Saved session restored.")
            return

        if not await client.restore_session(args.username):
            raise CLIError(
                f"No saved session found for {args.username!r}; sign in first."
            )

        if args.command == "verify-session":
            result = await client.verify_session()
            if not isinstance(result, Mapping) or any(
                key in result and result[key] is not True
                for key in ("valid", "success")
            ):
                raise CLIError("Bourse Direct did not confirm the session.")
            print("Session is valid.")
        elif args.command == "get-sessions":
            _print_sessions(await client.get_sessions())
        elif args.command == "generate-otp":
            result = await client.generate_otp()
            if isinstance(result, Mapping) and result.get("success") is False:
                raise CLIError("Bourse Direct could not send a one-time code.")
            print("One-time code sent.")
        elif args.command == "delete-session":
            result = await client.delete_session(args.session_id)
            if isinstance(result, Mapping) and (
                result.get("success") is False or result.get("deleted") is False
            ):
                raise CLIError("Bourse Direct could not delete the session.")
            print("Session deleted successfully.")
        elif args.command == "logout":
            await client.logout()
            print("Logged out successfully.")
        else:
            raise CLIError(f"Unsupported command: {args.command}")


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
