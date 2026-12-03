"""Authentication command mixin."""

import argparse
import getpass
from typing import Optional

from boursedirect_api import BourseDirectClient
from boursedirect_api.two_factor import (
    get_enabled_2fa_methods,
    normalize_2fa_method,
)

from .errors import CLIError


class AuthenticationMixin:
    def _select_2fa_method(
        self, methods: list[str], preferred: Optional[str]
    ) -> str:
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

    async def _run_login(
        self, client: BourseDirectClient, args: argparse.Namespace
    ) -> None:
        password = getpass.getpass("Password: ")
        result = await client.login(args.username, password)
        if result.get("two_factor_required"):
            active_systems = await client.get_2fa_active_systems()
            state = await client.get_2fa_state()
            if str(state.get("state", "")).casefold() != "activated":
                raise CLIError("Bourse Direct did not confirm that 2FA is active")

            method = self._select_2fa_method(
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
