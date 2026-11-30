import argparse
import getpass
import sys
import warnings

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.auth.accounts import create_user
from app.auth.schemas import RegisterRequest
from app.db.database import create_database_engine
from app.db.models import UserRole

MAX_PASSWORD_ATTEMPTS = 3
FIELD_REQUIREMENTS = {
    "username": "Use 3–64 ASCII letters, digits, periods, underscores or hyphens. Start with a letter or digit.",
    "email": "Enter a valid email address of at most 254 characters.",
}
PASSWORD_REQUIREMENTS = {
    "password_min_length": "Use at least 12 characters.",
    "too_long": "Use at most 128 characters.",
    "password_uppercase": "Include an uppercase letter.",
    "password_lowercase": "Include a lowercase letter.",
    "password_digit": "Include a digit.",
}


def prompt_registration(
    parser: argparse.ArgumentParser, username: str, email: str
) -> RegisterRequest:
    if not sys.stdin.isatty():
        parser.exit(2, "An interactive terminal is required. Run without redirects or Docker -T.\n")

    for _ in range(MAX_PASSWORD_ATTEMPTS):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                password = getpass.getpass("Password: ")
                confirmation = getpass.getpass("Confirm password: ")
        except EOFError:
            parser.exit(2, "Password input ended before it was complete (EOF).\n")
        except KeyboardInterrupt:
            parser.exit(130, "\nPassword input cancelled.\n")
        except (getpass.GetPassWarning, OSError):
            parser.exit(2, "Secure password input is unavailable. Use an interactive terminal with a TTY.\n")

        if password != confirmation:
            print("Passwords do not match.", file=sys.stderr)
            continue
        try:
            return RegisterRequest(username=username, email=email, password=password)
        except ValidationError as error:
            errors = error.errors(include_input=False, include_context=False, include_url=False)
            password_only = True
            for issue in errors:
                field = issue["loc"][0] if issue["loc"] else None
                if field == "password":
                    requirement = PASSWORD_REQUIREMENTS.get(
                        issue["type"], "Use 12–128 characters with upper and lower case letters and a digit."
                    )
                    print(f"password: {requirement}", file=sys.stderr)
                elif field in FIELD_REQUIREMENTS:
                    password_only = False
                    print(f"{field}: {FIELD_REQUIREMENTS[field]}", file=sys.stderr)
                else:
                    password_only = False
                    print("Account details failed validation.", file=sys.stderr)
            if not password_only:
                parser.exit(2, "Correct the command arguments and try again.\n")

    parser.exit(2, "Too many password attempts. Run the command again to retry.\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create a UniDesk administrator.")
    parser.add_argument("--username", required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args(argv)
    registration = prompt_registration(parser, args.username, args.email)

    engine = create_database_engine()
    try:
        with Session(engine) as db:
            if create_user(db, registration, UserRole.ADMIN) is None:
                parser.exit(1, "Username or email already registered.\n")
    finally:
        engine.dispose()

    print("Administrator created.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
