"""Isolated CLI & async subprocess wrapper for cross-platform tkinter folder picking.

Running ``tkinter`` directly inside a Uvicorn worker thread can deadlock or crash
the main GUI loop on Windows and Linux. This module runs as a short-lived child
process via ``sys.executable`` and returns structured UTF-8 JSON over ``stdout``.
"""

from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import sys
from pathlib import Path
from typing import Any


def _enable_windows_dpi_awareness() -> None:
    """Enable high-DPI rendering on Windows so the native dialog is crisp."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        return


def _resolve_initial_dir(initial_dir: str | None) -> str:
    """Return an existing directory string, falling back safely to Path.home()."""
    if initial_dir:
        try:
            candidate = Path(initial_dir).expanduser()
            if candidate.is_dir():
                return str(candidate.resolve())
        except OSError:
            pass
    home = Path.home()
    return str(home.resolve()) if home.is_dir() else str(Path.cwd().resolve())


def run_tk_folder_dialog(title: str, initial_dir: str | None = None) -> tuple[int, dict[str, Any]]:
    """Open the native OS folder dialog in the current process and return (exit_code, payload)."""
    _enable_windows_dpi_awareness()
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        return 2, {
            "error_code": "FOLDER_PICKER_UNAVAILABLE",
            "message": f"Modul tkinter tidak tersedia di instalasi Python ini: {exc}",
        }

    root: Any = None
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        root.update_idletasks()

        selected = filedialog.askdirectory(
            parent=root,
            title=title,
            initialdir=_resolve_initial_dir(initial_dir),
            mustexist=True,
        )
    except Exception as exc:
        return 2, {
            "error_code": "FOLDER_PICKER_GUI_ERROR",
            "message": f"Gagal membuka dialog folder native (gunakan input path manual): {exc}",
        }
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass

    if not selected or not isinstance(selected, str):
        return 0, {"cancelled": True, "path": None}

    resolved_path = str(Path(selected).resolve())
    return 0, {"cancelled": False, "path": resolved_path}


async def _terminate_async_process(proc: asyncio.subprocess.Process) -> None:
    """Gracefully terminate a child process, escalating to kill if needed."""
    if proc.returncode is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), timeout=2.0)
    except TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            return
        await proc.wait()


async def pick_folder_subprocess(
    title: str = "Pilih Folder",
    initial_dir: str | None = None,
    timeout_sec: float = 300.0,
    script_path: Path | None = None,
) -> dict[str, Any]:
    """Spawn an isolated Python subprocess to open the native folder picker safely."""
    from app.main import AppError

    target_script = (script_path if script_path is not None else Path(__file__)).resolve()
    cmd: list[str] = [sys.executable, str(target_script), "--title", title]
    if initial_dir:
        cmd.extend(["--initial-dir", initial_dir])

    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            proc.communicate(), timeout=timeout_sec
        )
    except TimeoutError as exc:
        await _terminate_async_process(proc)
        raise AppError(
            error_code="FOLDER_PICKER_TIMEOUT",
            message="Waktu pemilihan folder habis. Silakan coba lagi atau isi path secara manual.",
            status_code=408,
            details={"timeout_sec": timeout_sec},
        ) from exc
    except asyncio.CancelledError:
        await _terminate_async_process(proc)
        raise

    stdout_text = stdout_bytes.decode("utf-8", errors="replace").strip()
    stderr_text = stderr_bytes.decode("utf-8", errors="replace").strip()

    parsed: dict[str, Any] | None = None
    if stdout_text:
        last_line = stdout_text.splitlines()[-1].strip()
        try:
            candidate = json.loads(last_line)
            if isinstance(candidate, dict):
                parsed = candidate
        except json.JSONDecodeError:
            parsed = None

    if proc.returncode != 0:
        err_code = (
            str(parsed["error_code"])
            if parsed and "error_code" in parsed
            else "FOLDER_PICKER_FAILED"
        )
        err_msg = (
            str(parsed["message"])
            if parsed and "message" in parsed
            else (stderr_text or "Subprocess folder picker berhenti dengan kode error.")
        )
        raise AppError(
            error_code=err_code,
            message=err_msg,
            status_code=503,
            details={"exit_code": proc.returncode},
        )

    if parsed is None or "cancelled" not in parsed:
        raise AppError(
            error_code="FOLDER_PICKER_INVALID_OUTPUT",
            message="Output subprocess folder picker tidak valid.",
            status_code=500,
            details={"stdout": stdout_text, "stderr": stderr_text},
        )

    return parsed


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Playlist Gen's native folder picker helper.")
    parser.add_argument("--title", default="Pilih Folder", help="Dialog window title")
    parser.add_argument("--initial-dir", default=None, help="Initial directory to display")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    exit_code, payload = run_tk_folder_dialog(
        title=str(args.title),
        initial_dir=args.initial_dir,
    )

    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
