"""校园包（Campus Pack）与学校档案配置（Batch C1）。

将学校名称、简称、工单前缀、校区、官方邮箱域名/座机前缀、远程检索源等从核心逻辑剥离：
1. 默认从 ``packs/<NPU_CAMPUS_PACK>/pack.json`` 加载（缺省 ``nwpu``，设为 ``generic`` 时退回通用高校模式）；
2. 管理后台 ``settings`` 表中的对应字段优先级高于文件配置，实现“不改代码即可换校”。
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from .. import config, db

GENERIC_PACK: dict[str, Any] = {
    "id": "generic",
    "school_name": "高校",
    "short_name": "校园",
    "ticket_prefix": "CAMPUS",
    "assistant_name": "校园助手",
    "default_department": "",
    "campuses": [],
    "official_email_domains": [],
    "official_phone_prefixes": [],
    "remote_source_ids": [],
}


def active_pack_id() -> str:
    return (os.environ.get("NPU_CAMPUS_PACK") or "nwpu").strip().lower() or "nwpu"


@lru_cache(maxsize=8)
def load_pack_file(pack_id: str) -> dict[str, Any]:
    if not pack_id or pack_id == "generic":
        return dict(GENERIC_PACK)
    path = Path(config.REPO_DIR) / "packs" / pack_id / "pack.json"
    if not path.is_file():
        return dict(GENERIC_PACK)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            merged = dict(GENERIC_PACK)
            merged.update(data)
            return merged
    except (OSError, ValueError):
        pass
    return dict(GENERIC_PACK)


def _setting_str(key: str, fallback: str) -> str:
    try:
        value = db.get_setting(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    except Exception:  # pragma: no cover - 单元测试尚未建库时回退 pack 文件
        pass
    return fallback


def _setting_list(key: str, fallback: list[str]) -> list[str]:
    try:
        raw = db.get_setting(key)
        if raw is not None and str(raw).strip():
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                items = [str(x).strip() for x in parsed if str(x).strip()]
                if items:
                    return items
    except Exception:  # pragma: no cover
        pass
    return list(fallback)


def current_pack() -> dict[str, Any]:
    base = load_pack_file(active_pack_id())
    return {
        "id": base.get("id") or active_pack_id(),
        "school_name": _setting_str("school_name", str(base.get("school_name") or "高校")),
        "short_name": _setting_str("school_short_name", str(base.get("short_name") or "校园")),
        "ticket_prefix": _setting_str("ticket_prefix", str(base.get("ticket_prefix") or "CAMPUS")).upper(),
        "assistant_name": _setting_str("counselor_name", str(base.get("assistant_name") or "校园助手")),
        "default_department": str(base.get("default_department") or ""),
        "campuses": _setting_list("school_campuses", list(base.get("campuses") or [])),
        "official_email_domains": _setting_list(
            "official_email_domains", list(base.get("official_email_domains") or [])
        ),
        "official_phone_prefixes": _setting_list(
            "official_phone_prefixes", list(base.get("official_phone_prefixes") or [])
        ),
        "remote_source_ids": list(base.get("remote_source_ids") or []),
    }


def school_name() -> str:
    return current_pack()["school_name"]


def short_name() -> str:
    return current_pack()["short_name"]


def ticket_prefix() -> str:
    prefix = "".join(ch for ch in current_pack()["ticket_prefix"] if ch.isalnum())
    return (prefix or "CAMPUS")[:12]


def official_email_domains() -> list[str]:
    return [d.lower() for d in current_pack()["official_email_domains"] if d]


def official_phone_prefixes() -> list[str]:
    return [p for p in current_pack()["official_phone_prefixes"] if p]


def remote_source_ids() -> list[str]:
    return list(current_pack()["remote_source_ids"])


def default_department() -> str:
    return current_pack()["default_department"]


__all__ = [
    "GENERIC_PACK",
    "active_pack_id",
    "current_pack",
    "default_department",
    "load_pack_file",
    "official_email_domains",
    "official_phone_prefixes",
    "remote_source_ids",
    "school_name",
    "short_name",
    "ticket_prefix",
]
