"""Foundation tests for Task T1.1 (config, path escaping, health, error contract)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.config import build_settings, escape_ffmpeg_path
from app.main import AppError, create_app


def test_build_settings_and_workspace_dirs(tmp_path: Path) -> None:
    custom_settings = build_settings(root_override=tmp_path)
    custom_settings.ensure_workspace_dirs()

    assert custom_settings.workspace_dir.is_dir()
    assert custom_settings.overlays_dir.is_dir()
    assert custom_settings.lufs_cache_dir.is_dir()
    assert custom_settings.temp_dir.is_dir()
    assert custom_settings.outputs_dir.is_dir()
    assert custom_settings.plugins_dir.is_dir()


def test_escape_ffmpeg_path_handles_colons_and_quotes(tmp_path: Path) -> None:
    sample = tmp_path / "Track's Folder" / "audio.wav"
    escaped = escape_ffmpeg_path(sample)

    assert "\\" not in escaped.replace("\\:", "").replace("\\'", "")
    assert "\\'" in escaped
    if ":" in sample.resolve().as_posix():
        assert "\\:" in escaped


def test_system_health_endpoint() -> None:
    test_app = create_app()
    with TestClient(test_app) as client:
        response = client.get("/api/v1/system/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app_name"] == "Playlist Gen's"
    assert body["version"] == "0.1.0"
    assert isinstance(body["os_platform"], str) and len(body["os_platform"]) > 0
    assert body["workspace_ready"] is True


def test_structured_error_contract() -> None:
    test_app = create_app()

    @test_app.get("/api/v1/test-domain-error")
    async def trigger_error() -> None:
        raise AppError(
            error_code="SAMPLE_DOMAIN_ERROR",
            message="Domain rule violated.",
            status_code=409,
            details={"limit": 10},
        )

    with TestClient(test_app) as client:
        domain_resp = client.get("/api/v1/test-domain-error")
        not_found_resp = client.get("/api/v1/non-existent-route")

    assert domain_resp.status_code == 409
    assert domain_resp.json() == {
        "error_code": "SAMPLE_DOMAIN_ERROR",
        "message": "Domain rule violated.",
        "details": {"limit": 10},
    }

    assert not_found_resp.status_code == 404
    nf_body = not_found_resp.json()
    assert nf_body["error_code"] == "HTTP_404"
    assert "message" in nf_body
    assert nf_body["details"] == {}
