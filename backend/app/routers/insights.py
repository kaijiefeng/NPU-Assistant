"""Service-desk / RSI routes (v0.2.0).

Public:
* ``POST /api/chat/feedback`` — student rates an assistant answer.

Admin (requires ``X-Admin-Token``):
* ``GET  /api/insights/overview``
* ``GET  /api/insights/gaps`` / ``GET /api/insights/gaps/{id}``
* ``POST /api/insights/gaps/{id}/link|resolve|ignore|assign``
* ``GET  /api/insights/feedback``
* ``POST /api/insights/feedback/{id}/status``
* ``POST /api/insights/recompute``
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..security import require_admin_token
from ..services import discovery, insights, jobs

logger = logging.getLogger("npu-assistant")

router = APIRouter(tags=["insights"])


class FeedbackRequest(BaseModel):
    message_id: str
    rating: int = Field(description="1=helpful, -1=unhelpful")
    reason_code: str = ""
    comment: str = ""
    voter_key: str = ""


class GapLinkRequest(BaseModel):
    page_id: str = ""
    document_id: str = ""
    note: str = ""


class GapNoteRequest(BaseModel):
    note: str = ""
    assignee_id: str = ""


class FeedbackStatusRequest(BaseModel):
    status: str
    note: str = ""


@router.post("/chat/feedback")
def submit_feedback(payload: FeedbackRequest) -> dict:
    """学生提交回答反馈（公开接口，限流由中间件统一处理）。"""
    try:
        return insights.submit_feedback(
            message_id=payload.message_id,
            voter_key=payload.voter_key,
            rating=payload.rating,
            reason_code=payload.reason_code,
            comment=payload.comment,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/chat/feedback/{message_id}")
def get_feedback(message_id: str, voter_key: str = "") -> dict:
    row = insights.feedback_for_message(message_id, voter_key)
    if not row:
        return {"item": None}
    return {
        "item": {
            "rating": int(row.get("rating") or 0),
            "reason_code": row.get("reason_code") or "",
            "comment": row.get("comment") or "",
        }
    }


@router.get(
    "/insights/overview", dependencies=[Depends(require_admin_token)]
)
def overview(days: int = 7) -> dict:
    return insights.overview(days=max(1, min(int(days or 7), 90)))


@router.get("/insights/gaps", dependencies=[Depends(require_admin_token)])
def list_gaps(
    status: str = "open",
    days: int = 30,
    channel: str = "",
    q: str = "",
    limit: int = 50,
    offset: int = 0,
) -> dict:
    return insights.list_gaps(
        status=status,
        days=days,
        channel=channel,
        query=q,
        limit=limit,
        offset=offset,
    )


@router.get("/insights/gaps/{gap_id}", dependencies=[Depends(require_admin_token)])
def get_gap(gap_id: str) -> dict:
    try:
        return insights.get_gap(gap_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class GapSuggestRequest(BaseModel):
    """``POST /insights/gaps/{id}/suggest`` 请求体（预留参数，当前为空）。"""


class GapCollectRequest(BaseModel):
    url: str
    title: str = ""


class GapAliasRequest(BaseModel):
    page_id: str = ""
    aliases: list[str] = Field(default_factory=list)


class SubscriptionCreateRequest(BaseModel):
    name: str = ""
    url: str


class SubscriptionToggleRequest(BaseModel):
    enabled: bool


class SubscriptionCollectRequest(BaseModel):
    url: str
    title: str = ""


@router.get("/insights/subscriptions", dependencies=[Depends(require_admin_token)])
def list_subscriptions() -> dict:
    return discovery.list_subscriptions()


@router.post(
    "/insights/subscriptions",
    status_code=201,
    dependencies=[Depends(require_admin_token)],
)
def create_subscription(payload: SubscriptionCreateRequest) -> dict:
    try:
        return discovery.create_subscription(payload.name, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete(
    "/insights/subscriptions/{sub_id}",
    dependencies=[Depends(require_admin_token)],
)
def delete_subscription(sub_id: str) -> dict:
    try:
        return discovery.delete_subscription(sub_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/insights/subscriptions/{sub_id}/toggle",
    dependencies=[Depends(require_admin_token)],
)
def toggle_subscription(sub_id: str, payload: SubscriptionToggleRequest) -> dict:
    try:
        return discovery.toggle_subscription(sub_id, payload.enabled)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/insights/subscriptions/{sub_id}/check",
    status_code=202,
    dependencies=[Depends(require_admin_token)],
)
def check_subscription(sub_id: str) -> dict:
    """立即检查订阅：抓列表页发现新内容（异步任务，结果写回订阅卡片）。"""
    try:
        discovery.get_subscription(sub_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    job = jobs.create_job(
        "subscription_check", {"subscription_id": sub_id}, created_by="admin"
    )
    return {
        "job_id": job["id"],
        "status": "queued",
        "message": "已开始检查订阅，发现的新内容稍后显示在订阅卡片中。",
    }


@router.post(
    "/insights/subscriptions/{sub_id}/collect",
    dependencies=[Depends(require_admin_token)],
)
def collect_subscription_discovery(sub_id: str, payload: SubscriptionCollectRequest) -> dict:
    try:
        return discovery.collect_discovery(sub_id, payload.url, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/subscriptions/{sub_id}/ignore",
    dependencies=[Depends(require_admin_token)],
)
def ignore_subscription_discovery(sub_id: str, payload: SubscriptionCollectRequest) -> dict:
    try:
        return discovery.ignore_discovery(sub_id, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/suggest",
    status_code=202,
    dependencies=[Depends(require_admin_token)],
)
def suggest_for_gap(gap_id: str, payload: GapSuggestRequest | None = None) -> dict:
    """AI 找备选：白名单源检索 + LLM 裁决，候选写回缺口（异步任务）。"""
    from ..services import gap_suggest

    try:
        insights.get_gap(gap_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    job = jobs.create_job("gap_suggest", {"gap_id": gap_id}, created_by="admin")
    return {
        "job_id": job["id"],
        "status": "queued",
        "message": "已开始检索白名单源并由 AI 裁决备选，结果稍后显示在缺口卡片中。",
    }


@router.post(
    "/insights/gaps/{gap_id}/collect",
    dependencies=[Depends(require_admin_token)],
)
def collect_gap_suggestion(gap_id: str, payload: GapCollectRequest) -> dict:
    """一键收录备选链接并关联缺口（status → linked）。"""
    from ..services import gap_suggest

    try:
        return gap_suggest.collect_suggestion(gap_id, payload.url, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/link", dependencies=[Depends(require_admin_token)]
)
def link_gap(gap_id: str, payload: GapLinkRequest) -> dict:
    try:
        return insights.update_gap(
            gap_id,
            "link",
            page_id=payload.page_id,
            document_id=payload.document_id,
            note=payload.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/resolve", dependencies=[Depends(require_admin_token)]
)
def resolve_gap(gap_id: str, payload: GapNoteRequest) -> dict:
    try:
        return insights.update_gap(gap_id, "resolve", note=payload.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/ignore", dependencies=[Depends(require_admin_token)]
)
def ignore_gap(gap_id: str, payload: GapNoteRequest) -> dict:
    try:
        return insights.update_gap(gap_id, "ignore", note=payload.note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/assign", dependencies=[Depends(require_admin_token)]
)
def assign_gap(gap_id: str, payload: GapNoteRequest) -> dict:
    try:
        return insights.update_gap(
            gap_id, "assign", assignee_id=payload.assignee_id, note=payload.note
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/verify", dependencies=[Depends(require_admin_token)]
)
def verify_gap(gap_id: str) -> dict:
    try:
        return insights.verify_gap_hit(gap_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post(
    "/insights/gaps/{gap_id}/alias", dependencies=[Depends(require_admin_token)]
)
def fix_gap_alias(gap_id: str, payload: GapAliasRequest | None = None) -> dict:
    try:
        return insights.apply_alias_fix(
            gap_id,
            page_id=(payload.page_id if payload else "") or "",
            aliases=(payload.aliases if payload else None) or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/insights/feedback", dependencies=[Depends(require_admin_token)])
def list_feedback(
    status: str = "",
    rating: int | None = None,
    days: int = 30,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    return insights.list_feedback(
        status=status,
        rating=rating,
        days=days,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/insights/feedback/{feedback_id}/status",
    dependencies=[Depends(require_admin_token)],
)
def feedback_status(feedback_id: str, payload: FeedbackStatusRequest) -> dict:
    try:
        return insights.update_feedback_status(feedback_id, payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/insights/recompute", dependencies=[Depends(require_admin_token)])
def recompute(days: int = 90) -> dict:
    return insights.recompute_gaps(days=max(1, min(int(days or 90), 365)))


@router.get("/insights/freshness", dependencies=[Depends(require_admin_token)])
def freshness_overview(window: int = 30) -> dict:
    """Expiring / expired / stale pages for the content desk."""
    from .. import db
    from ..services import freshness

    rows = db.query("SELECT * FROM wiki_pages ORDER BY updated_at DESC")
    expiring, expired, stale = [], [], []
    for row in rows:
        info = freshness.freshness_for(
            published_at=row.get("published_at"),
            effective_at=row.get("effective_at"),
            expires_at=row.get("expires_at"),
            verified_at=row.get("verified_at"),
            academic_year=row.get("academic_year"),
        )
        item = {
            "id": row["id"],
            "title": row.get("title") or "",
            "status": row.get("status") or "ready",
            "freshness": info,
        }
        if info["status"] == "expired":
            expired.append(item)
        elif info["status"] == "stale":
            stale.append(item)
        elif info.get("expiring_soon"):
            expiring.append(item)
    return {
        "window_days": int(window or 30),
        "expiring": expiring,
        "expired": expired,
        "stale": stale,
        "total": len(rows),
    }


__all__ = ["router"]
