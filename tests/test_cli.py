import httpx
import pytest

from boursedirect_cli import cli


class FakeClient:
    def __init__(self, **kwargs):
        self.branding = kwargs["branding"]
        self.calls = []
        self.login_result = {"status": "ok"}
        self.active_systems = {
            "systems": [
                {"type": "sms", "enabled": False},
                {"type": "totp", "enabled": True},
            ]
        }
        self.two_factor_state = {"enabled": True}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def login(self, username, password):
        self.calls.append(("login", username, password))
        return self.login_result

    async def login_with_2fa(
        self, username, password, code, method="totp", trusted_device=False
    ):
        self.calls.append(
            ("login_with_2fa", username, password, code, method, trusted_device)
        )
        return {"success": True, "redirect": "/fr/page/inventaire"}

    async def validate_totp(self, code, trusted_device=False):
        self.calls.append(("validate_totp", code, trusted_device))
        return {"status": "authenticated"}

    async def validate_otp(self, code, trusted_device=False):
        self.calls.append(("validate_otp", code, trusted_device))
        return {"status": "authenticated"}

    async def generate_otp(self):
        self.calls.append(("generate_otp",))
        return {"success": True, "status": "sent"}

    async def get_2fa_state(self):
        self.calls.append(("get_2fa_state",))
        return self.two_factor_state

    async def get_2fa_active_systems(self):
        self.calls.append(("get_2fa_active_systems",))
        return self.active_systems

    async def restore_session(self, username):
        self.calls.append(("restore_session", username))
        return True

    async def verify_session(self):
        self.calls.append(("verify_session",))
        return {"valid": True}

    async def get_sessions(self):
        self.calls.append(("get_sessions",))
        return {"sessions": [{"id": "secret-session-id", "status": "active"}]}

    async def delete_session(self, session_id):
        self.calls.append(("delete_session", session_id))
        return {"deleted": True}

    async def logout(self):
        self.calls.append(("logout",))


def test_login_discovers_totp_and_completes_flow(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    client.login_result = {"two_factor_required": True}
    client.two_factor_state = {"state": "ACTIVATED"}
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    prompts = iter(("password", "123456"))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(prompts))

    result = cli.main(["login", "user@example.com"])

    assert result == 0
    assert client.calls == [
        ("login", "user@example.com", "password"),
        ("get_2fa_active_systems",),
        ("get_2fa_state",),
        (
            "login_with_2fa",
            "user@example.com",
            "password",
            "123456",
            "totp",
            False,
        ),
    ]
    assert capsys.readouterr().out == "Authentication successful.\n"


def test_login_with_otp_generates_code_before_validation(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    client.login_result = {"two_factor_required": True}
    client.active_systems = {"systems": [{"type": "sms", "enabled": True}]}
    client.two_factor_state = {"state": "ACTIVATED"}
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    prompts = iter(("password", "654321"))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(prompts))

    assert cli.main(["login", "user@example.com", "--two-factor", "otp"]) == 0

    assert client.calls == [
        ("login", "user@example.com", "password"),
        ("get_2fa_active_systems",),
        ("get_2fa_state",),
        ("generate_otp",),
        (
            "login_with_2fa",
            "user@example.com",
            "password",
            "654321",
            "sms",
            False,
        ),
    ]
    assert capsys.readouterr().out == "Authentication successful.\n"


def test_session_command_restores_session_before_query(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["get-sessions", "user@example.com"]) == 0

    assert client.calls == [
        ("restore_session", "user@example.com"),
        ("get_sessions",),
    ]
    assert capsys.readouterr().out == (
        "Active sessions: 1\nSession 1: active.\n"
    )


@pytest.mark.parametrize(
    ("argv", "operation", "message"),
    [
        (
            ["verify-session", "user@example.com"],
            ("verify_session",),
            "Session is valid.\n",
        ),
        (
            ["generate-otp", "user@example.com"],
            ("generate_otp",),
            "One-time code sent.\n",
        ),
        (
            ["delete-session", "user@example.com", "session-id"],
            ("delete_session", "session-id"),
            "Session deleted successfully.\n",
        ),
        (
            ["logout", "user@example.com"],
            ("logout",),
            "Logged out successfully.\n",
        ),
    ],
)
def test_authenticated_commands_restore_then_call_api(
    monkeypatch, capsys, argv, operation, message
):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(argv) == 0

    assert client.calls == [
        ("restore_session", "user@example.com"),
        operation,
    ]
    assert capsys.readouterr().out == message


def test_session_command_fails_when_no_saved_session(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")

    async def no_saved_session(username):
        client.calls.append(("restore_session", username))
        return False

    client.restore_session = no_saved_session
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["verify-session", "user@example.com"]) == 1

    assert client.calls == [("restore_session", "user@example.com")]
    assert "no saved session" in capsys.readouterr().err.lower()


def test_restore_session_reports_success(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["restore-session", "user@example.com"]) == 0

    assert client.calls == [("restore_session", "user@example.com")]
    assert capsys.readouterr().out == "Saved session restored.\n"


def test_restore_session_failure_returns_nonzero(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")

    async def no_saved_session(username):
        client.calls.append(("restore_session", username))
        return False

    client.restore_session = no_saved_session
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["restore-session", "user@example.com"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no saved session" in captured.err.lower()


def test_login_does_not_claim_success_when_keyring_save_fails(monkeypatch, capsys):
    class FailingClient(FakeClient):
        async def login(self, username, password):
            raise cli.SessionPersistenceError("keyring unavailable")

    client = FailingClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "private-password")

    assert cli.main(["login", "user@example.com"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "keyring unavailable" in captured.err


def test_basic_login_reports_success_without_printing_response_or_secrets(
    monkeypatch, capsys
):
    class LoginClient(FakeClient):
        async def login(self, username, password):
            self.calls.append(("login", username, password))
            return {"status": "ok", "session_id": "private-session-id"}

    client = LoginClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "private-password")

    assert cli.main(["login", "user@example.com"]) == 0

    output = capsys.readouterr().out
    assert client.calls == [
        ("login", "user@example.com", "private-password"),
    ]
    assert "private-password" not in output
    assert "private-session-id" not in output
    assert "session_id" not in output
    assert output == "Authentication successful.\n"


def test_login_without_username_prompts_in_terminal(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    prompts = []
    monkeypatch.setattr(
        "builtins.input",
        lambda prompt: prompts.append(prompt) or "user@example.com",
    )
    monkeypatch.setattr(
        cli.getpass,
        "getpass",
        lambda prompt: prompts.append(prompt) or "private-password",
    )

    assert cli.main(["login"]) == 0

    assert prompts == ["Username: ", "Password: "]
    assert client.calls == [
        ("login", "user@example.com", "private-password"),
    ]
    assert capsys.readouterr().out == "Authentication successful.\n"


def test_get_2fa_state_does_not_require_a_saved_session(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    client.two_factor_state = {"state": "ACTIVATED"}
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["get-2fa-state"]) == 0

    assert client.calls == [("get_2fa_state",)]
    assert capsys.readouterr().out == (
        "Two-factor authentication state: activated.\n"
    )


def test_get_2fa_state_reports_enabled_boolean(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    client.two_factor_state = {"enabled": True}
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["get-2fa-state"]) == 0

    assert capsys.readouterr().out == "Two-factor authentication is enabled.\n"


def test_verify_session_failure_returns_nonzero(monkeypatch, capsys):
    class InvalidSessionClient(FakeClient):
        async def verify_session(self):
            self.calls.append(("verify_session",))
            return {"valid": False}

    client = InvalidSessionClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["verify-session", "user@example.com"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "did not confirm the session" in captured.err.lower()


def test_verify_session_accepts_successful_response_without_valid_flag(
    monkeypatch, capsys
):
    class StatusResponseClient(FakeClient):
        async def verify_session(self):
            self.calls.append(("verify_session",))
            return {"status": "authenticated"}

    client = StatusResponseClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["verify-session", "user@example.com"]) == 0

    assert capsys.readouterr().out == "Session is valid.\n"


def test_generate_otp_failure_returns_nonzero(monkeypatch, capsys):
    class FailedOtpClient(FakeClient):
        async def generate_otp(self):
            self.calls.append(("generate_otp",))
            return {"success": False}

    client = FailedOtpClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["generate-otp", "user@example.com"]) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "could not send a one-time code" in captured.err.lower()


def test_delete_session_failure_returns_nonzero(monkeypatch, capsys):
    class FailedDeleteClient(FakeClient):
        async def delete_session(self, session_id):
            self.calls.append(("delete_session", session_id))
            return {"deleted": False}

    client = FailedDeleteClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(
        ["delete-session", "user@example.com", "session-id"]
    ) == 1

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "could not delete the session" in captured.err.lower()


def test_invalid_command_line_uses_argparse_exit_code_two():
    with pytest.raises(SystemExit) as error:
        cli.main(["not-a-command"])

    assert error.value.code == 2


def test_http_errors_are_reported_without_traceback(monkeypatch, capsys):
    class FailingClient(FakeClient):
        async def login(self, username, password):
            raise httpx.ConnectError("connection failed")

    client = FailingClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: "private-password")

    assert cli.main(["login", "user@example.com"]) == 1

    error = capsys.readouterr().err
    assert "connection failed" in error
    assert "Traceback" not in error
    assert "private-password" not in error
