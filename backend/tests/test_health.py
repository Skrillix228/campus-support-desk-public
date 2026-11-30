import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_health() -> None:
    response = TestClient(app, base_url="http://127.0.0.1:8000").get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("host", "expected"),
    [("localhost:8000", 200), ("external.example:8000", 400)],
)
def test_local_host_policy(host: str, expected: int) -> None:
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        response = client.get("/health", headers={"Host": host})
    assert response.status_code == expected


def test_external_host_is_rejected_on_all_api_operations() -> None:
    with TestClient(app, base_url="http://localhost:8000") as client:
        for path, operations in app.openapi()["paths"].items():
            if not path.startswith("/api/"):
                continue
            url = path.replace("{ticket_id}", "00000000-0000-0000-0000-000000000000")
            for method in operations:
                response = client.request(method, url, headers={"Host": "external.example:8000"})
                assert response.status_code == 400, f"{method.upper()} {url}"
                assert response.text == "Invalid host header"
