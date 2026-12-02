# boursedirect-cli

Command-line interface for the asynchronous [`boursedirect-api`](../boursedirect_api)
library. The CLI covers its implemented login, two-factor, session, and
configuration operations. Portfolio and account-data commands are not
available because those API features are not implemented yet.

## Installation

Install the CLI in your virtual environment. Its API dependency is installed
from the project GitHub repository automatically:

```bash
python -m pip install -e .
```

The executable is `boursedirect`. Run `boursedirect --help` for the available
commands. Use `--branding` before the command to select a supported brand, and
`--user-agent` to override the API client's default browser User-Agent.

## Login

The password is requested through a hidden terminal prompt; it is never
accepted as a command-line argument.

```bash
boursedirect login USERNAME
boursedirect login USERNAME --two-factor totp
boursedirect login USERNAME --two-factor otp
```

Two-factor login completes in one process: TOTP asks for the authenticator
code, while OTP first sends an email/SMS code and then asks for it. Add
`--trusted-device` to the two-factor command to request a remembered device.
Successful login sessions are saved through the operating-system keyring by
the API library.

## Session commands

Commands that operate on an existing authenticated session restore its saved
cookies by username and fail clearly if no saved session exists:

```bash
boursedirect restore-session USERNAME
boursedirect verify-session USERNAME
boursedirect get-sessions USERNAME
boursedirect delete-session USERNAME SESSION_ID
boursedirect generate-otp USERNAME
boursedirect logout USERNAME
boursedirect get-2fa-state
```

Command results are printed as JSON. Passwords, cookies, tokens, session
identifiers, and trusted-device values are redacted from result fields.

## Development

```bash
python -m pip install -e ".[test]"
pytest
```
