from pathlib import Path

from fastapi.testclient import TestClient

from src.api.main import _get_registry, app

FRONTEND_ORIGIN = "http://localhost:5173"


def test_frontend_origin_can_request_health_and_knowledge_bases() -> None:
    with TestClient(app) as client:
        health = client.get("/health", headers={"Origin": FRONTEND_ORIGIN})
        knowledge_bases = client.get(
            "/knowledge-bases", headers={"Origin": FRONTEND_ORIGIN}
        )

    assert health.status_code == 200
    assert health.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert knowledge_bases.status_code == 200
    assert knowledge_bases.headers["access-control-allow-origin"] == FRONTEND_ORIGIN


def test_frontend_origin_preflight_allows_json_post() -> None:
    response = TestClient(app).options(
        "/knowledge-bases",
        headers={
            "Origin": FRONTEND_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "content-type" in response.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in response.headers


def test_unconfigured_origin_is_not_allowed() -> None:
    response = TestClient(app).get(
        "/health", headers={"Origin": "http://localhost:5174"}
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_knowledge_base_crud_accepts_frontend_origin(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("KB_ROOT", str(tmp_path))
    _get_registry.cache_clear()
    headers = {"Origin": FRONTEND_ORIGIN}

    try:
        with TestClient(app) as client:
            listed = client.get("/knowledge-bases", headers=headers)
            created = client.post(
                "/knowledge-bases",
                json={"id": "team-docs", "name": "Team Docs"},
                headers=headers,
            )
            deleted = client.delete("/knowledge-bases/team-docs", headers=headers)

        assert listed.status_code == 200
        assert listed.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
        assert created.status_code == 201
        assert created.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
        assert deleted.status_code == 204
        assert deleted.headers["access-control-allow-origin"] == FRONTEND_ORIGIN
    finally:
        _get_registry.cache_clear()
