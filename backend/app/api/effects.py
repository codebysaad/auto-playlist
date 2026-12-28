"""REST API for Effect Presets, Composite Effect Stacks, Plugin Reload, and Overlay Uploads."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import EffectPreset, EffectStack
from app.db.session import get_db_session
from app.effects.builtins import BUILTIN_EFFECT_CLASSES
from app.effects.plugin_loader import get_effect_class, reload_plugins
from app.schemas.effects import (
    EffectParamSchemaItem,
    EffectPresetCreateRequest,
    EffectPresetResponse,
    EffectPresetUpdateRequest,
    EffectStackCreateRequest,
    EffectStackLayerItem,
    EffectStackResponse,
    EffectStackUpdateRequest,
    OverlayAssetResponse,
    PluginReloadResponse,
    TriggerMode,
)

router = APIRouter(prefix="/effects", tags=["effects"])

_ALLOWED_OVERLAY_EXTS: frozenset[str] = frozenset({".mp4", ".mov", ".webm", ".png"})
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


async def seed_builtin_presets(session: AsyncSession) -> None:
    """Ensure all 10 built-in effect presets exist in SQLite (idempotent startup hook)."""
    existing_types = set(
        (
            await session.scalars(
                select(EffectPreset.effect_type).where(EffectPreset.is_builtin.is_(True))
            )
        ).all()
    )
    created = 0
    for cls in BUILTIN_EFFECT_CLASSES:
        if cls.effect_id in existing_types:
            continue
        session.add(
            EffectPreset(
                name=cls.display_name,
                effect_type=cls.effect_id,
                is_builtin=True,
                trigger_mode="audio_reactive",
                params_json=json.dumps(cls.get_default_params()),
            )
        )
        created += 1
    if created > 0:
        await session.commit()


def _serialize_preset(preset: EffectPreset) -> EffectPresetResponse:
    try:
        params_dict = json.loads(preset.params_json)
        if not isinstance(params_dict, dict):
            params_dict = {}
    except json.JSONDecodeError:
        params_dict = {}

    cls = get_effect_class(preset.effect_type)
    schema_items = (
        [EffectParamSchemaItem(**spec.to_dict()) for spec in cls.get_param_schema()]
        if cls is not None
        else []
    )
    trigger: TriggerMode = "timer" if preset.trigger_mode == "timer" else "audio_reactive"
    return EffectPresetResponse(
        id=preset.id,
        name=preset.name,
        effect_type=preset.effect_type,
        is_builtin=preset.is_builtin,
        trigger_mode=trigger,
        params=params_dict,
        param_schema=schema_items,
        created_at=preset.created_at,
    )


def _serialize_stack(stack: EffectStack) -> EffectStackResponse:
    layers: list[EffectStackLayerItem] = []
    try:
        raw_list = json.loads(stack.layers_json)
        if isinstance(raw_list, list):
            for item in raw_list:
                if isinstance(item, dict):
                    layers.append(EffectStackLayerItem.model_validate(item))
    except Exception:
        layers = []
    return EffectStackResponse(
        id=stack.id,
        name=stack.name,
        layers=layers,
        created_at=stack.created_at,
    )


@router.get("/presets", response_model=list[EffectPresetResponse])
async def list_presets(
    session: AsyncSession = Depends(get_db_session),
) -> list[EffectPresetResponse]:
    await seed_builtin_presets(session)
    stmt = select(EffectPreset).order_by(EffectPreset.is_builtin.desc(), EffectPreset.name.asc())
    presets = list((await session.scalars(stmt)).all())
    return [_serialize_preset(p) for p in presets]


@router.post("/presets", response_model=EffectPresetResponse, status_code=status.HTTP_201_CREATED)
async def create_preset(
    payload: EffectPresetCreateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> EffectPresetResponse:
    from app.main import AppError

    if get_effect_class(payload.effect_type) is None:
        raise AppError(
            error_code="UNKNOWN_EFFECT_TYPE",
            message=f"Tipe efek '{payload.effect_type}' tidak ditemukan (built-in maupun plugin).",
            status_code=400,
        )
    preset = EffectPreset(
        name=payload.name.strip(),
        effect_type=payload.effect_type.strip(),
        is_builtin=False,
        trigger_mode=payload.trigger_mode,
        params_json=json.dumps(payload.params),
    )
    session.add(preset)
    await session.commit()
    await session.refresh(preset)
    return _serialize_preset(preset)


@router.patch("/presets/{preset_id}", response_model=EffectPresetResponse)
async def update_preset(
    preset_id: str,
    payload: EffectPresetUpdateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> EffectPresetResponse:
    from app.main import AppError

    preset = await session.get(EffectPreset, preset_id)
    if preset is None:
        raise AppError("PRESET_NOT_FOUND", "Preset efek tidak ditemukan.", status_code=404)
    if preset.is_builtin:
        raise AppError(
            "BUILTIN_PRESET_READONLY",
            "Preset bawaan tidak bisa diubah langsung. Simpan sebagai Custom Preset baru.",
            status_code=400,
        )
    if payload.name is not None:
        preset.name = payload.name.strip()
    if payload.trigger_mode is not None:
        preset.trigger_mode = payload.trigger_mode
    if payload.params is not None:
        preset.params_json = json.dumps(payload.params)
    await session.commit()
    await session.refresh(preset)
    return _serialize_preset(preset)


@router.delete("/presets/{preset_id}")
async def delete_preset(
    preset_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.main import AppError

    preset = await session.get(EffectPreset, preset_id)
    if preset is None:
        raise AppError("PRESET_NOT_FOUND", "Preset efek tidak ditemukan.", status_code=404)
    if preset.is_builtin:
        raise AppError("BUILTIN_PRESET_READONLY", "Preset bawaan tidak dapat dihapus.", status_code=400)
    await session.delete(preset)
    await session.commit()
    return {"id": preset_id, "deleted": True}


@router.get("/stacks", response_model=list[EffectStackResponse])
async def list_stacks(
    session: AsyncSession = Depends(get_db_session),
) -> list[EffectStackResponse]:
    stmt = select(EffectStack).order_by(EffectStack.created_at.desc())
    stacks = list((await session.scalars(stmt)).all())
    return [_serialize_stack(s) for s in stacks]


@router.post("/stacks", response_model=EffectStackResponse, status_code=status.HTTP_201_CREATED)
async def create_stack(
    payload: EffectStackCreateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> EffectStackResponse:
    stack = EffectStack(
        name=payload.name.strip(),
        layers_json=json.dumps([layer.model_dump() for layer in payload.layers]),
    )
    session.add(stack)
    await session.commit()
    await session.refresh(stack)
    return _serialize_stack(stack)


@router.patch("/stacks/{stack_id}", response_model=EffectStackResponse)
async def update_stack(
    stack_id: str,
    payload: EffectStackUpdateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> EffectStackResponse:
    from app.main import AppError

    stack = await session.get(EffectStack, stack_id)
    if stack is None:
        raise AppError("EFFECT_STACK_NOT_FOUND", "Effect stack tidak ditemukan.", status_code=404)
    if payload.name is not None:
        stack.name = payload.name.strip()
    if payload.layers is not None:
        stack.layers_json = json.dumps([layer.model_dump() for layer in payload.layers])
    await session.commit()
    await session.refresh(stack)
    return _serialize_stack(stack)


@router.delete("/stacks/{stack_id}")
async def delete_stack(
    stack_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    from app.main import AppError

    stack = await session.get(EffectStack, stack_id)
    if stack is None:
        raise AppError("EFFECT_STACK_NOT_FOUND", "Effect stack tidak ditemukan.", status_code=404)
    await session.delete(stack)
    await session.commit()
    return {"id": stack_id, "deleted": True}


@router.post("/plugins/reload", response_model=PluginReloadResponse)
async def post_reload_plugins(
    session: AsyncSession = Depends(get_db_session),
) -> PluginReloadResponse:
    res = reload_plugins()
    # Ensure newly loaded plugins are visible as selectable presets if user creates one.
    await seed_builtin_presets(session)
    return PluginReloadResponse(
        loaded_plugin_ids=res.loaded_plugin_ids,
        errors=res.errors,
        total_available_effects=res.total_available_effects,
    )


@router.post("/overlays/upload", response_model=OverlayAssetResponse)
async def upload_overlay_asset(file: UploadFile = File(...)) -> OverlayAssetResponse:
    from app.main import AppError

    orig_name = Path(file.filename or "overlay.png").name
    ext = Path(orig_name).suffix.lower()
    if ext not in _ALLOWED_OVERLAY_EXTS:
        raise AppError(
            error_code="UNSUPPORTED_OVERLAY_FORMAT",
            message=f"Format overlay '{ext}' tidak didukung. Gunakan .mp4, .mov, .webm, atau .png.",
            status_code=400,
        )
    safe_stem = _SAFE_FILENAME_RE.sub("_", Path(orig_name).stem).strip("._") or "overlay"
    settings.overlays_dir.mkdir(parents=True, exist_ok=True)
    dest = settings.overlays_dir / f"{safe_stem}{ext}"
    data = await file.read()
    dest.write_bytes(data)
    return OverlayAssetResponse(
        file_name=dest.name,
        file_path=str(dest.resolve()),
        size_bytes=len(data),
    )


@router.get("/overlays", response_model=list[OverlayAssetResponse])
async def list_overlay_assets() -> list[OverlayAssetResponse]:
    settings.overlays_dir.mkdir(parents=True, exist_ok=True)
    items: list[OverlayAssetResponse] = []
    for p in sorted(settings.overlays_dir.iterdir(), key=lambda x: x.name.lower()):
        if p.is_file() and p.suffix.lower() in _ALLOWED_OVERLAY_EXTS:
            items.append(
                OverlayAssetResponse(
                    file_name=p.name,
                    file_path=str(p.resolve()),
                    size_bytes=p.stat().st_size,
                )
            )
    return items
