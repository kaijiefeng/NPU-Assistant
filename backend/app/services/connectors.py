"""外部事务连接器与 MCP / OpenAPI 适配器预留（Batch D）。

设计目标：
- 不引入重型 MCP SDK，保持单进程轻量；
- 定义统一 ``ExecutionContext``（含身份透传、风险分级 ``read|draft|commit`` 与 ``ephemeral`` 标记）
  和 ``ToolProvider`` 抽象协议；
- 支持注册外部 ``mcp_http`` / ``openapi`` / ``webhook`` 连接器，凭证存储服务端、列表脱敏，
  连接器不可达时优雅降级返回可读错误，绝不阻塞核心 Wiki 问答。
"""
from __future__ import annotations

import ipaddress
import json
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

import httpx

from .. import config, db

logger = logging.getLogger("npu-assistant")

ALLOWED_CONNECTOR_KINDS = {"mcp_http", "openapi", "webhook"}
ALLOWED_SCOPES = {"student", "admin"}
ALLOWED_AUTH_MODES = {"none", "bearer", "user_oauth"}
ALLOWED_RISK_LEVELS = {"read", "draft", "commit"}


@dataclass
class ExecutionContext:
    """统一工具执行上下文（隔离学生端与管理端、透传用户委托凭证）。"""

    role: str = "viewer"
    user_id: str = ""
    username: str = ""
    channel: str = "web"
    session_id: str = ""
    scope: str = "admin"  # student|admin
    delegated_token: str = ""
    student_profile: dict[str, str] = field(default_factory=dict)

    def to_principal(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "user_id": self.user_id,
            "username": self.username,
            "channel": self.channel,
            "scope": self.scope,
        }


class ToolProvider(ABC):
    """工具提供者抽象：Builtin / CampusPack / ExternalConnector 统一实现。"""

    provider_name: str = "base"

    @abstractmethod
    def list_tools(self, *, scope: str = "admin", role: str = "") -> list[dict[str, Any]]:
        """返回符合 ToolSpec 元数据字典列表。"""

    @abstractmethod
    def invoke(self, name: str, args: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
        """执行指定工具。"""


def _validate_base_url(url: str) -> str:
    clean = str(url or "").strip()
    if not clean:
        raise ValueError("base_url 不能为空")
    parts = urlsplit(clean)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("base_url 必须是有效的 http(s):// 地址")
    host = (parts.hostname or "").strip().lower()
    if not getattr(config, "URL_IMPORT_ALLOW_PRIVATE", False):
        if host in {"localhost", "127.0.0.1", "::1"}:
            raise ValueError("默认禁止注册本机回环地址（内网测试请配置 NPU_URL_IMPORT_ALLOW_PRIVATE=1）")
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local:
                raise ValueError("默认禁止注册内网私有地址")
        except ValueError as exc:
            if "禁止" in str(exc):
                raise
    return clean.rstrip("/")


def _mask_secret(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    if len(text) <= 6:
        return "***"
    return f"{text[:3]}***{text[-3:]}"


def _row_to_connector(row: dict) -> dict[str, Any]:
    cfg = db.from_json(row.get("config"), {})
    if not isinstance(cfg, dict):
        cfg = {}
    safe_cfg = dict(cfg)
    if "auth_secret" in safe_cfg:
        safe_cfg["auth_secret_masked"] = _mask_secret(str(safe_cfg.pop("auth_secret") or ""))
    return {
        "id": row["id"],
        "name": row.get("name") or "",
        "kind": row.get("kind") or "mcp_http",
        "base_url": row.get("base_url") or "",
        "auth_mode": row.get("auth_mode") or "none",
        "scope": row.get("scope") or "student",
        "risk_level": row.get("risk_level") or "read",
        "ephemeral": bool(row.get("ephemeral", 1)),
        "enabled": bool(row.get("enabled", 1)),
        "config": safe_cfg,
        "created_at": row.get("created_at") or "",
        "updated_at": row.get("updated_at") or "",
    }


def list_connectors(*, enabled_only: bool = False) -> dict[str, Any]:
    sql = "SELECT * FROM tool_connectors"
    if enabled_only:
        sql += " WHERE enabled = 1"
    sql += " ORDER BY created_at DESC, rowid DESC"
    rows = db.query(sql)
    return {"items": [_row_to_connector(r) for r in rows], "total": len(rows)}


def create_connector(
    *,
    name: str,
    kind: str = "mcp_http",
    base_url: str,
    auth_mode: str = "none",
    scope: str = "student",
    risk_level: str = "read",
    ephemeral: bool = True,
    enabled: bool = True,
    config_data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_name = str(name or "").strip()[:60]
    if len(clean_name) < 2:
        raise ValueError("连接器名称至少 2 个字符")
    clean_kind = str(kind or "mcp_http").strip().lower()
    if clean_kind not in ALLOWED_CONNECTOR_KINDS:
        raise ValueError(f"不支持的连接器类型：{clean_kind}")
    clean_url = _validate_base_url(base_url)
    clean_auth = str(auth_mode or "none").strip().lower()
    if clean_auth not in ALLOWED_AUTH_MODES:
        raise ValueError(f"不支持的鉴权模式：{clean_auth}")
    clean_scope = str(scope or "student").strip().lower()
    if clean_scope not in ALLOWED_SCOPES:
        raise ValueError(f"不支持的权限范围：{clean_scope}")
    clean_risk = str(risk_level or "read").strip().lower()
    if clean_risk not in ALLOWED_RISK_LEVELS:
        raise ValueError(f"不支持的风险分级：{clean_risk}")

    cfg = dict(config_data) if isinstance(config_data, dict) else {}
    connector_id = db.new_id()
    timestamp = db.now()
    db.execute(
        "INSERT INTO tool_connectors(id, name, kind, base_url, auth_mode, scope, risk_level, "
        "ephemeral, enabled, config, created_at, updated_at) "
        "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            connector_id,
            clean_name,
            clean_kind,
            clean_url,
            clean_auth,
            clean_scope,
            clean_risk,
            1 if ephemeral else 0,
            1 if enabled else 0,
            db.to_json(cfg),
            timestamp,
            timestamp,
        ),
    )
    row = db.query_one("SELECT * FROM tool_connectors WHERE id = ?", (connector_id,))
    return _row_to_connector(row or {"id": connector_id})


def delete_connector(connector_id: str) -> dict[str, Any]:
    row = db.query_one("SELECT id FROM tool_connectors WHERE id = ?", (connector_id,))
    if not row:
        raise ValueError("连接器不存在")
    db.execute("DELETE FROM tool_connectors WHERE id = ?", (connector_id,))
    return {"ok": True, "id": connector_id}


def invoke_connector(connector_id: str, action: str, arguments: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    """轻量调用外部连接器（支持 mcp_http JSON-RPC 与 openapi/webhook POST）；失败降级返回 error。"""
    row = db.query_one("SELECT * FROM tool_connectors WHERE id = ?", (connector_id,))
    if not row or not row.get("enabled"):
        return {"error": "外部事务连接器未启用或不存在"}
    scope = str(row.get("scope") or "student")
    if scope == "admin" and ctx.scope != "admin":
        return {"error": "权限不足：学生端禁止调用管理级连接器"}
    risk = str(row.get("risk_level") or "read")
    if risk == "commit" and not bool((arguments or {}).get("confirm")):
        return {
            "need_confirm": True,
            "message": f"该外部事务（{row.get('name')}）属于提交级操作，请确认后带 confirm=true 再执行，或前往官方系统完成。",
        }
    auth_mode = str(row.get("auth_mode") or "none")
    headers: dict[str, str] = {"Content-Type": "application/json"}
    cfg = db.from_json(row.get("config"), {}) or {}
    if auth_mode == "user_oauth":
        if not ctx.delegated_token:
            return {"error": "该操作需要个人身份授权凭证（delegated_token）"}
        headers["Authorization"] = f"Bearer {ctx.delegated_token}"
    elif auth_mode == "bearer" and cfg.get("auth_secret"):
        headers["Authorization"] = f"Bearer {cfg['auth_secret']}"

    base_url = str(row.get("base_url") or "")
    kind = str(row.get("kind") or "mcp_http")
    payload = (
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": action, "arguments": arguments}}
        if kind == "mcp_http"
        else {"action": action, "arguments": arguments, "user_id": ctx.user_id}
    )
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.post(base_url, json=payload, headers=headers)
            resp.raise_for_status()
            if len(resp.content or b"") > 256 * 1024:
                return {"error": "外部系统返回数据过大，已截断拒绝"}
            data = resp.json() if resp.content else {}
    except Exception as exc:  # noqa: BLE001 - 外部内网系统不可达时优雅降级
        logger.warning("外部连接器调用失败 %s: %s", connector_id, exc)
        return {"error": f"外部系统暂不可达，已降级为政策引导模式（{exc.__class__.__name__}）"}
    return {
        "ok": True,
        "ephemeral": bool(row.get("ephemeral", 1)),
        "risk_level": risk,
        "data": data,
    }


__all__ = [
    "ALLOWED_AUTH_MODES",
    "ALLOWED_CONNECTOR_KINDS",
    "ALLOWED_RISK_LEVELS",
    "ALLOWED_SCOPES",
    "ExecutionContext",
    "ToolProvider",
    "create_connector",
    "delete_connector",
    "invoke_connector",
    "list_connectors",
]
