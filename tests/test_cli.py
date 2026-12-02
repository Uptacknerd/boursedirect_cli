import json

import httpx
import pytest

from boursedirect_cli import cli


class FakeClient:
    def __init__(self, **kwargs):
        self.branding = kwargs["branding"]
        self.calls = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    async def login(self, username, password):
        self.calls.append(("login", username, password))
        return {"status": "ok"}

    async def login_with_2fa(self, username, password):
        self.calls.append(("login_with_2fa", username, password))
        return {"two_factor_required": True}

    async def validate_totp(self, code, trusted_device=False):
        self.calls.append(("validate_totp", code, trusted_device))
        return {"status": "authenticated"}

    async def validate_otp(self, code, trusted_device=False):
        self.calls.append(("validate_otp", code, trusted_device))
        return {"status": "authenticated"}

    async def generate_otp(self):
        self.calls.append(("generate_otp",))
        return {"status": "sent"}

    async def get_2fa_state(self):
        self.calls.append(("get_2fa_state",))
        return {"enabled": True}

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


def test_login_with_totp_completes_flow_and_prints_json(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    prompts = iter(("password", "123456"))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(prompts))

    result = cli.main(["login", "user@example.com", "--two-factor", "totp"])

    assert result == 0
    assert client.calls == [
        ("login_with_2fa", "user@example.com", "password"),
        ("validate_totp", "123456", False),
    ]
    assert json.loads(capsys.readouterr().out) == {"status": "authenticated"}


def test_login_with_otp_generates_code_before_validation(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)
    prompts = iter(("password", "654321"))
    monkeypatch.setattr(cli.getpass, "getpass", lambda _prompt: next(prompts))

    assert cli.main(["login", "user@example.com", "--two-factor", "otp"]) == 0

    assert client.calls == [
        ("login_with_2fa", "user@example.com", "password"),
        ("generate_otp",),
        ("validate_otp", "654321", False),
    ]
    assert json.loads(capsys.readouterr().out) == {"status": "authenticated"}


def test_session_command_restores_session_before_query(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["get-sessions", "user@example.com"]) == 0

    assert client.calls == [
        ("restore_session", "user@example.com"),
        ("get_sessions",),
    ]
    assert json.loads(capsys.readouterr().out) == {
        "sessions": [{"id": "[REDACTED]", "status": "active"}]
    }


@pytest.mark.parametrize(
    ("argv", "operation"),
    [
        (["verify-session", "user@example.com"], ("verify_session",)),
        (["generate-otp", "user@example.com"], ("generate_otp",)),
        (
            ["delete-session", "user@example.com", "session-id"],
            ("delete_session", "session-id"),
        ),
        (["logout", "user@example.com"], ("logout",)),
    ],
)
def test_authenticated_commands_restore_then_call_api(
    monkeypatch, capsys, argv, operation
):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(argv) == 0

    assert client.calls == [
        ("restore_session", "user@example.com"),
        operation,
    ]
    json.loads(capsys.readouterr().out)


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


def test_basic_login_never_prints_password_or_session_id(monkeypatch, capsys):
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
    assert json.loads(output) == {
        "status": "ok",
        "session_id": "[REDACTED]",
    }


def test_get_2fa_state_does_not_require_a_saved_session(monkeypatch, capsys):
    client = FakeClient(branding="boursedirect")
    monkeypatch.setattr(cli, "BourseDirectClient", lambda **kwargs: client)

    assert cli.main(["get-2fa-state"]) == 0

    assert client.calls == [("get_2fa_state",)]
    assert json.loads(capsys.readouterr().out) == {"enabled": True}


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
