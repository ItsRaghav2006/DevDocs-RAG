from pathlib import Path

from fastapi.testclient import TestClient

from src.api.main import _get_registry, app


def test_knowledge_base_endpoints_use_isolated_registry(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("KB_ROOT", str(tmp_path))
    _get_registry.cache_clear()
with TestClient(app) as client:
    listed = client.get("/knowledge-bases")
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == "fastapi"
    created = client.post("/knowledge-bases", json={"id": "team-docs", "name": "Team Docs"})
    assert created.status_code == 201
    assert client.get("/knowledge-bases/team-docs").status_code == 200
    duplicate = client.post(
        "/knowledge-bases",
        json={"id": "team-docs", "name": "Other"},
    )
    assert duplicate.status_code == 409
    assert client.get("/knowledge-bases/missing").status_code == 404
    assert client.get("/knowledge-bases/../bad").status_code in {400, 404}
    assert client.delete("/knowledge-bases/fastapi").status_code == 409
    assert client.delete("/knowledge-bases/team-docs").status_code == 204

    _get_registry.cache_clear()
