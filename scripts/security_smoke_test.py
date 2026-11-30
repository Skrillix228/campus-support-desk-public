"""Run UniDesk authorization regression checks against the local API."""

import argparse
import http.client
import json
import re
import secrets
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "evidence" / "stage-5-security-tests" / "04-http-security-results.md"


@dataclass
class Check:
    name: str
    method: str
    path: str
    expected: str
    actual: str
    passed: bool
    risk: str


def request(method, path, payload=None, token=None):
    headers = {"Accept": "application/json"}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"

    connection = http.client.HTTPConnection("127.0.0.1", 8000, timeout=10)
    try:
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        connection.request(method, path, body, headers)
        response = connection.getresponse()
        raw = response.read(65537)
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            data = None
        return response.status, data if isinstance(data, dict) else {}
    finally:
        connection.close()


def run_checks(checks):
    def check(name, method, path, expected_code, risk, *, payload=None, token=None, verify=None):
        expected = f"HTTP {expected_code}"
        if verify is not None:
            expected += f"; {verify[0]}"
        try:
            code, data = request(method, path, payload, token)
            actual = f"HTTP {code}"
            passed = code == expected_code
            if passed and verify is not None:
                passed = verify[1](data)
                actual += f"; {verify[0]}" if passed else "; проверка тела ответа не прошла"
        except (OSError, http.client.HTTPException) as error:
            data, passed = {}, False
            actual = f"HTTP-ответ не получен ({type(error).__name__})"
        checks.append(Check(name, method, path, expected, actual, passed, risk))
        return data, passed

    def valid_uuid(value):
        try:
            UUID(value)
        except (ValueError, TypeError, AttributeError):
            return False
        return True

    run_id = secrets.token_hex(8)
    users = []
    for label in ("A", "B"):
        username = f"smoke-{run_id}-{label.lower()}"
        credentials = {"username": username, "password": "Aa1!" + secrets.token_urlsafe(24)}
        account, registered = check(
            f"Регистрация Student {label}", "POST", "/api/auth/register", 201,
            "Публичная регистрация должна создавать учётную запись с ролью студента.",
            payload={**credentials, "email": f"{username}@example.com"},
            verify=("роль student, UUID пользователя и отсутствие полей пароля",
                    lambda data: data.get("role") == "student" and valid_uuid(data.get("id"))
                    and not {"password", "password_hash"} & data.keys()),
        )
        if not registered:
            return
        login, authenticated = check(
            f"Вход Student {label}", "POST", "/api/auth/login", 200,
            "Защищённые операции должны выполняться в контексте реальной серверной сессии.",
            payload=credentials,
            verify=("выдан bearer-токен",
                    lambda data: data.get("token_type") == "bearer"
                    and isinstance(data.get("access_token"), str) and bool(data["access_token"])),
        )
        if not authenticated:
            return
        users.append((account["id"], login["access_token"]))

    (owner_id, owner_token), (_, other_token) = users
    ticket, created = check(
        "Создание обращения Student A", "POST", "/api/tickets", 201,
        "Владельцем должно стать лицо, определённое серверной сессией.",
        token=owner_token,
        payload={"subject": f"Security smoke {run_id}", "description": "Synthetic test ticket"},
        verify=("владелец Student A, UUID обращения и статус open",
                lambda data: data.get("owner_id") == owner_id and valid_uuid(data.get("id"))
                and data.get("status") == "open"),
    )
    if not created:
        return

    detail_path = f"/api/tickets/{ticket['id']}"
    status_path = f"/api/admin/tickets/{ticket['id']}/status"

    def is_owner_ticket(data):
        return data.get("id") == ticket["id"] and data.get("owner_id") == owner_id

    check(
        "Просмотр владельцем", "GET", detail_path, 200,
        "Владелец должен сохранять доступ к своему обращению.", token=owner_token,
        verify=("возвращено обращение Student A", is_owner_ticket),
    )
    check(
        "BOLA: запрет чтения чужого обращения", "GET", detail_path, 404,
        "Знание UUID не должно раскрывать чужое обращение.", token=other_token,
    )
    check(
        "BFLA: запрет административной операции", "PATCH", status_path, 403,
        "Роль студента не должна позволять менять статус обращения.",
        token=other_token, payload={"status": "closed"},
    )
    check(
        "Состояние после отказа", "GET", detail_path, 200,
        "Отклонённая операция не должна изменять сохранённое состояние.", token=owner_token,
        verify=("возвращено то же обращение, статус остался open",
                lambda data: is_owner_ticket(data) and data.get("status") == "open"),
    )
    check(
        "Запрос без авторизации", "GET", detail_path, 401,
        "Без действующей сессии нельзя читать защищённые данные.",
    )


def run_pytest():
    try:
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q"],
            cwd=ROOT / "backend", capture_output=True, text=True, errors="replace", timeout=180,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, f"pytest не завершился ({type(error).__name__})."
    summary = re.search(
        r"(?m)^(?:=+\s*)?((?:\d+ (?:passed|failed|errors?|skipped|warnings?)(?:, )?)+"
        r" in \d+(?:\.\d+)?s)(?:\s*=+)?\s*$",
        result.stdout,
    )
    detail = summary[1] if summary else "Итоговая строка pytest отсутствует"
    return result.returncode == 0, f"`{detail}` (код выхода {result.returncode})."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pytest", action="store_true", help="Also run pytest in backend/")
    args = parser.parse_args()
    checks = []
    run_checks(checks)
    http_passed = len(checks) == 10 and all(check.passed for check in checks)
    pytest_passed, pytest_result = run_pytest() if args.pytest else (True, "Не запускался.")

    report = [
        "# UniDesk — проверка безопасности HTTP",
        "",
        "Цель: действующий локальный API `http://127.0.0.1:8000`. Запросы выполнены через HTTP.",
        "Скрипт создал отдельные тестовые записи с адресами `example.com`. "
        "В отчёте нет паролей, токенов и сырых тел ответов.",
        "",
        f"**HTTP: {'PASS' if http_passed else 'FAIL'}** "
        f"({sum(check.passed for check in checks)}/10 проверок пройдено).",
    ]
    if len(checks) < 10:
        report.append("Часть проверок не выполнялась после сбоя подготовки тестовых данных.")
    for index, check in enumerate(checks, 1):
        result = "PASS" if check.passed else "FAIL"
        report.extend([
            "", f"## {index}. {check.name}", "",
            f"- Запрос: `{check.method} {check.path}`",
            f"- Ожидалось: {check.expected}.",
            f"- Фактически: {check.actual}.",
            f"- Итог: **{result}**.",
            f"- Проверяемый риск: {check.risk}",
        ])
        print(f"{result} {check.method} {check.path} — {check.actual}")

    report.extend(["", "## Полный набор pytest", "", f"Команда в `backend/`: `python -m pytest -q`.",
                   f"Фактический результат: {pytest_result}"])
    if args.pytest:
        report.append(f"Итог: **{'PASS' if pytest_passed else 'FAIL'}**.")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"pytest: {pytest_result}")
    print(f"Report: {REPORT.relative_to(ROOT)}")
    return 0 if http_passed and pytest_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
