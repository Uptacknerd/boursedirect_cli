"""Command runner composed from CLI feature mixins."""

import argparse
from collections.abc import Callable

from boursedirect_api import BourseDirectClient

from .authentication import AuthenticationMixin
from .session_commands import SessionCommandMixin


class CLICommandRunner(AuthenticationMixin, SessionCommandMixin):
    def __init__(self, client_factory: Callable[..., BourseDirectClient]) -> None:
        self._client_factory = client_factory

    async def run(self, args: argparse.Namespace) -> None:
        if args.command == "login" and args.username is None:
            args.username = input("Username: ")

        async with self._client_factory(
            branding=args.branding, user_agent=args.user_agent
        ) as client:
            if args.command == "login":
                await self._run_login(client, args)
                return
            await self._run_session_command(client, args)
