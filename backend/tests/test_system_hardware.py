"""Tests for Task T1.3 (real 1-frame hardware probe, folder picker subprocess, system API)."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.hardware import (
    clear_hardware_probe_cache,
    compute_worker_recommendations,
    get_candidate_encoders,
    probe_single_encoder,
    probe_system_hardware,
)
from app.main import AppError, create_app
from app.utils.folder_picker import pick_folder_subprocess, run_tk_folder_dialog


def test_candidate_encoders_and_worker_recommendations() -> None:
    assert get_candidate_encoders("Windows") == (
        "h264_nvenc",
        "h264_qsv",
        "h264_amf",
        "libx264",
    )
    assert get_candidate_encoders("Linux") == (
        "h264_nvenc",
        "h264_vaapi",
        "h264_qsv",
        "libx264",
    )

    p1, t1 = compute_worker_recommendations(1)
    assert p1 == 1 and t1 == 1

    p8, t8 = compute_worker_recommendations(8)
    assert p8 == 4 and t8 == 2


def test_real_hardware_probe_and_system_endpoint() -> None:
    clear_hardware_probe_cache()
    test_app = create_app()

    with TestClient(test_app) as client:
        resp = client.get("/api/v1/system/hardware?refresh=true")

    assert resp.status_code == 200
    body = resp.json()
    assert body["cpu_cores"] >= 1
    assert body["recommended_parallel_renders"] >= 1
    assert body["recommended_threads_per_worker"] >= 1
    assert body["ffmpeg_available"] is True
    assert body["ffprobe_available"] is True
    assert isinstance(body["ffmpeg_version"], str) and "ffmpeg version" in body["ffmpeg_version"]
    assert "libx264" in body["available_encoders"]
    assert body["preferred_encoder"] in body["available_encoders"]


def test_hardware_probe_handles_missing_ffmpeg_and_missing_vaapi(tmp_path: Path) -> None:
    missing_bin = str(tmp_path / "non_existent_ffmpeg.exe")
    result = probe_system_hardware(
        force_refresh=True,
        ffmpeg_override=missing_bin,
        ffprobe_override=missing_bin,
    )
    assert result.ffmpeg_available is False
    assert result.ffprobe_available is False
    assert result.available_encoders == []
    assert result.preferred_encoder is None
    assert result.gpu_acceleration_available is False

    vaapi_item = probe_single_encoder(
        ffmpeg_bin="ffmpeg",
        encoder="h264_vaapi",
        os_platform="Linux",
        vaapi_device_path=tmp_path / "missing_renderD128",
    )
    assert vaapi_item.available is False
    assert vaapi_item.is_gpu is True


def test_run_tk_folder_dialog_selection_cancel_and_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class DummyRoot:
        def withdraw(self) -> None:
            return None

        def attributes(self, *_args: Any) -> None:
            return None

        def update_idletasks(self) -> None:
            return None

        def destroy(self) -> None:
            return None

    monkeypatch.setattr(tk, "Tk", DummyRoot)

    monkeypatch.setattr(filedialog, "askdirectory", lambda **_kwargs: str(tmp_path))
    code_ok, payload_ok = run_tk_folder_dialog("Pilih Folder Musik", str(tmp_path))
    assert code_ok == 0
    assert payload_ok == {"cancelled": False, "path": str(tmp_path.resolve())}

    monkeypatch.setattr(filedialog, "askdirectory", lambda **_kwargs: "")
    code_cancel, payload_cancel = run_tk_folder_dialog("Pilih Folder Musik", None)
    assert code_cancel == 0
    assert payload_cancel == {"cancelled": True, "path": None}

    def raise_tcl_error(**_kwargs: Any) -> str:
        raise tk.TclError("no display name and no $DISPLAY environment variable")

    monkeypatch.setattr(filedialog, "askdirectory", raise_tcl_error)
    code_err, payload_err = run_tk_folder_dialog("Pilih Folder Musik", None)
    assert code_err == 2
    assert payload_err["error_code"] == "FOLDER_PICKER_GUI_ERROR"


async def test_pick_folder_isolated_subprocess_lifecycle(tmp_path: Path) -> None:
    target_folder = tmp_path / "My Music Collection"
    target_folder.mkdir()

    ok_script = tmp_path / "mock_picker_ok.py"
    ok_script.write_text(
        "import json, sys\n"
        f"sys.stdout.write(json.dumps({{'cancelled': False, 'path': {str(target_folder)!r}}}) + '\\n')\n",
        encoding="utf-8",
    )
    res_ok = await pick_folder_subprocess(title="Test", script_path=ok_script)
    assert res_ok["cancelled"] is False
    assert res_ok["path"] == str(target_folder)

    err_script = tmp_path / "mock_picker_err.py"
    err_script.write_text(
        "import json, sys\n"
        "sys.stdout.write(json.dumps({'error_code': 'FOLDER_PICKER_GUI_ERROR', 'message': 'Headless OS'}) + '\\n')\n"
        "raise SystemExit(2)\n",
        encoding="utf-8",
    )
    with pytest.raises(AppError) as exc_info:
        await pick_folder_subprocess(title="Test", script_path=err_script)
    assert exc_info.value.error_code == "FOLDER_PICKER_GUI_ERROR"
    assert exc_info.value.status_code == 503

    hang_script = tmp_path / "mock_picker_hang.py"
    hang_script.write_text("import time\ntime.sleep(30)\n", encoding="utf-8")
    with pytest.raises(AppError) as timeout_exc:
        await pick_folder_subprocess(title="Test", timeout_sec=0.3, script_path=hang_script)
    assert timeout_exc.value.error_code == "FOLDER_PICKER_TIMEOUT"
    assert timeout_exc.value.status_code == 408


def test_post_pick_folder_api_endpoint(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import app.api.system as system_api

    chosen_dir = str(tmp_path.resolve())

    async def fake_subprocess(
        title: str = "Pilih Folder",
        initial_dir: str | None = None,
    ) -> dict[str, Any]:
        assert len(title) > 0
        return {"cancelled": False, "path": initial_dir or chosen_dir}

    monkeypatch.setattr(system_api, "pick_folder_subprocess", fake_subprocess)

    test_app = create_app()
    with TestClient(test_app) as client:
        empty_body_resp = client.post("/api/v1/system/pick-folder")
        custom_body_resp = client.post(
            "/api/v1/system/pick-folder",
            json={"title": "Pilih Folder Sumber", "initial_dir": chosen_dir},
        )

    assert empty_body_resp.status_code == 200
    assert empty_body_resp.json() == {"path": chosen_dir, "cancelled": False}

    assert custom_body_resp.status_code == 200
    assert custom_body_resp.json() == {"path": chosen_dir, "cancelled": False}
