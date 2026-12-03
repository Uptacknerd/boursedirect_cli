# boursedirect-cli

Command-line interface for the asynchronous [`boursedirect-api`](../boursedirect_api)
library. The CLI covers its implemented login, two-factor, session, and
configuration operations. Portfolio and account-data commands are not
available because those API features are not implemented yet.

## Installation

Run these commands from the `boursedirect_cli` directory. The CLI's API
dependency resolves to the sibling `../boursedirect_api` directory:

```bash
python -m pip install -e .
```

The executable is `boursedirect`. Run `boursedirect --help` for the available
commands. Use `--branding` before the command to select a supported brand, and
`--user-agent` to override the API client's default browser User-Agent.

## Login

If `USERNAME` is omitted, the CLI asks for it in the terminal. The password is
always requested through a hidden terminal prompt; it is never accepted as a
command-line argument.

```bash
boursedirect login
boursedirect login USERNAME
boursedirect login USERNAME --two-factor totp
boursedirect login USERNAME --two-factor otp
```

Two-factor login completes in one process: the CLI checks the account's
enabled methods and 2FA state, then prompts for the appropriate code. SMS
triggers an OTP send first. If multiple methods are enabled, use
`--two-factor` to select one; `--trusted-device` requests a remembered device.
Successful login sessions are saved through the operating-system keyring by
the API library. The login command prints a short authentication confirmation,
not the server's response body.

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

Commands print concise human-readable confirmations or summaries, never raw
JSON or endpoint response bodies. For example, `get-sessions` prints the
number of active sessions and safe session details; it omits session IDs.
Commands that use an authenticated session restore saved cookies from the
keyring by username.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | The command completed successfully. |
| `1` | The operation failed, such as a network/API error, a missing saved session, an invalid session, or a keyring error. |
| `2` | Invalid command-line usage or arguments (reported by `argparse`). |

## Development

```bash
# Run from boursedirect_cli/
python -m pip install -e "../boursedirect_api[test]"
python -m pip install -e ".[test]" --no-deps
pytest
python -m pip install ruff
ruff check src tests
```
