import getpass
import warnings
from secrets import token_hex

import pytest

from app import create_admin


@pytest.fixture
def prompt(monkeypatch):
    monkeypatch.setattr("sys.argv", [
        "create_admin", "--username", "support-admin", "--email", "admin@example.com",
    ])
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)

    def fail_on_database():
        pytest.fail("Invalid CLI input must not open the database")

    monkeypatch.setattr(create_admin, "create_database_engine", fail_on_database)

    def set_inputs(*values):
        inputs = iter(values)

        def read(_):
            value = next(inputs)
            if isinstance(value, getpass.GetPassWarning):
                warnings.warn(value)
            if isinstance(value, BaseException):
                raise value
            return value

        monkeypatch.setattr(create_admin.getpass, "getpass", read)

    return set_inputs


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("Aa1", "password: Use at least 12 characters."),
        ("a" * 12 + "7", "password: Include an uppercase letter."),
        ("Aa" * 7, "password: Include a digit."),
        ("A" * 12 + "7", "password: Include a lowercase letter."),
        ("Aa1" * 43, "password: Use at most 128 characters."),
    ],
)
def test_invalid_password_retries_without_printing_input(prompt, capsys, value, message):
    prompt(*([value, value] * 3))
    with pytest.raises(SystemExit) as failure:
        create_admin.main()
    captured = capsys.readouterr()
    assert failure.value.code == 2
    assert captured.err.count(message) == 3
    assert "Too many password attempts." in captured.err
    assert value not in captured.out + captured.err


def test_password_mismatch_retries_then_accepts_valid_password(prompt, capsys):
    first, second = ("Aa1" + token_hex(12) for _ in range(2))
    prompt(first, second, second, second)
    registration = create_admin.prompt_registration(
        create_admin.argparse.ArgumentParser(), "support-admin", "admin@example.com"
    )
    assert registration.password.get_secret_value() == second
    captured = capsys.readouterr()
    assert "Passwords do not match." in captured.err
    assert not any(value in captured.out + captured.err for value in (first, second))


def test_invalid_email_and_username_are_reported_without_echo(prompt, monkeypatch, capsys):
    invalid_username, invalid_email = "invalid username", "invalid private email"
    monkeypatch.setattr("sys.argv", [
        "create_admin", "--username", invalid_username, "--email", invalid_email,
    ])
    password = "Aa1" + token_hex(12)
    prompt(password, password)
    with pytest.raises(SystemExit) as failure:
        create_admin.main()
    captured = capsys.readouterr()
    assert failure.value.code == 2
    assert "username: Use 3" in captured.err
    assert "email: Enter a valid email address" in captured.err
    assert not any(value in captured.out + captured.err for value in (password, invalid_username, invalid_email))


@pytest.mark.parametrize(
    ("failure", "code", "message"),
    [
        (EOFError(), 2, "(EOF)"),
        (getpass.GetPassWarning("terminal diagnostic"), 2, "Secure password input is unavailable"),
        (OSError("terminal diagnostic"), 2, "Secure password input is unavailable"),
        (KeyboardInterrupt(), 130, "Password input cancelled"),
    ],
)
def test_terminal_errors_abort_without_writes(prompt, capsys, failure, code, message):
    first = "Aa1" + token_hex(12)
    prompt(first, failure)
    with pytest.raises(SystemExit) as exit_error:
        create_admin.main()
    captured = capsys.readouterr()
    assert exit_error.value.code == code
    assert message in captured.err
    assert first not in captured.out + captured.err
    assert "terminal diagnostic" not in captured.out + captured.err


def test_noninteractive_terminal_is_rejected(prompt, monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    prompt()
    with pytest.raises(SystemExit) as failure:
        create_admin.main()
    assert failure.value.code == 2
    assert "An interactive terminal is required" in capsys.readouterr().err
