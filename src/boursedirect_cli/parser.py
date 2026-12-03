"""Argument parser construction for the Bourse Direct CLI."""

import argparse


def build_parser() -> argparse.ArgumentParser:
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
