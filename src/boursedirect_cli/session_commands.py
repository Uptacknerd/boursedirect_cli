"""Session and 2FA-state command mixin."""

import argparse
from collections.abc import Mapping
from typing import Any

from boursedirect_api import BourseDirectClient

from .errors import CLIError


class SessionCommandMixin:
    def _print_sessions(self, result: Any) -> None:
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

    def _print_two_factor_state(self, result: Any) -> None:
        if not isinstance(result, Mapping):
            raise CLIError("Bourse Direct returned an invalid 2FA state response")
        if result.get("success") is False:
            raise CLIError("Bourse Direct could not retrieve the 2FA state.")
        state = result.get("state")
        if isinstance(state, str) and state.strip():
            print(
                f"Two-factor authentication state: "
                f"{state.replace('_', ' ').lower()}."
            )
            return
        enabled = result.get("enabled")
        if isinstance(enabled, bool):
            status = "enabled" if enabled else "disabled"
            print(f"Two-factor authentication is {status}.")
            return
        raise CLIError("Bourse Direct returned an unrecognized 2FA state")

    async def _run_session_command(
        self, client: BourseDirectClient, args: argparse.Namespace
    ) -> None:
        if args.command == "get-2fa-state":
            self._print_two_factor_state(await client.get_2fa_state())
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
            self._print_sessions(await client.get_sessions())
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
