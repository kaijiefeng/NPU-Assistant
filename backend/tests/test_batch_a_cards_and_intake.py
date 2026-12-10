"""Batch A tests: Wiki action cards / templates & structured handoff intake."""
from __future__ import annotations

import json
import sqlite3

from app import db
from app.services import wiki_builder


def test_db_migration_adds_batch_a_columns(clean_state):
    """Older databases without page_kind/action_card/request_type upgrade cleanly."""
    from app import config

    db_path = config.DB_PATH
    with sqlite3.connect(str(db_path)) as conn:
        conn.executescript(
            """
            DROP TABLE IF EXISTS wiki_pages;
            DROP TABLE IF EXISTS handoff_requests;
            CREATE TABLE wiki_pages (
                id TEXT PRIMARY KEY,
                slug TEXT NOT NULL UNIQUE,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                body_md TEXT NOT NULL DEFAULT '',
                aliases TEXT NOT NULL DEFAULT '[]',
                tags TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'ready',
                version INTEGER NOT NULL DEFAULT 1,
                source_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE handoff_requests (
                id TEXT PRIMARY KEY,
                ticket_no TEXT NOT NULL UNIQUE,
                ticket_token TEXT NOT NULL,
                conversation_id TEXT NOT NULL,
                message_id TEXT,
                channel TEXT NOT NULL DEFAULT 'web',
                session_key TEXT NOT NULL DEFAULT '',
                user_label TEXT,
                contact TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL,
                priority TEXT NOT NULL DEFAULT 'normal',
                status TEXT NOT NULL DEFAULT 'pending',
                summary TEXT NOT NULL DEFAULT '',
                assignee_id TEXT,
                resolution TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'student',
                created_at TEXT NOT NULL,
                claimed_at TEXT,
                first_response_at TEXT,
                resolved_at TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()

    db.init_db()
    page_cols = {r["name"] for r in db.query("PRAGMA table_info(wiki_pages)")}
    handoff_cols = {r["name"] for r in db.query("PRAGMA table_info(handoff_requests)")}
    assert {"page_kind", "action_card"}.issubset(page_cols)
    assert {"request_type", "structured_payload", "precheck_note", "oa_summary"}.issubset(handoff_cols)


def test_normalize_action_card_sanitizes_urls_and_lists():
    entry = wiki_builder.normalize_entry(
        {
            "title": "在读证明办理指南",
            "summary": "在读证明自助打印与人工盖章流程。",
            "body_md": "## 流程\n自助打印机或学院盖章。",
            "page_kind": "template",
            "action_card": {
                "applicable_to": "全日制本科生/研究生",
                "steps": ["登录教务系统", "自助机打印"],
                "checklist": ["校园卡", "学生证"],
                "location": "教学西楼大厅",
                "phone": "029-88490000",
                "portal_url": "javascript:alert(1)",
            },
            "source_section": "全文",
            "source_quote": "在读证明办理",
        },
        {"text": "在读证明办理需要携带校园卡。", "sections": ["全文"]},
        {"id": "doc-1", "title": "证明指南", "tags": "[]"},
    )
    assert entry is not None
    assert entry["page_kind"] == "template"
    assert "portal_url" not in entry["action_card"]
    assert entry["action_card"]["steps"] == ["登录教务系统", "自助机打印"]
    assert entry["action_card"]["checklist"] == ["校园卡", "学生证"]


def test_wiki_kind_filter_and_chat_returns_action_cards(client, fake_llm, seeded_wiki):
    listed = client.get("/api/wiki/pages?limit=10").json()
    page_id = listed["items"][0]["id"]

    updated = client.put(
        f"/api/wiki/pages/{page_id}",
        json={
            "page_kind": "guide",
            "action_card": {
                "applicable_to": "全校本科生",
                "steps": ["准备材料", "系统提交"],
                "checklist": ["申请表", "成绩单"],
                "location": "学院学工办 302",
                "phone": "029-88491234",
                "portal_url": "https://example.edu.cn/apply",
            },
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["page_kind"] == "guide"
    assert updated.json()["action_card"]["location"] == "学院学工办 302"

    guides = client.get("/api/wiki/pages?kind=guide").json()
    assert any(item["id"] == page_id for item in guides["items"])
    templates = client.get("/api/wiki/pages?kind=template").json()
    assert all(item["id"] != page_id for item in templates["items"])

    title = updated.json()["title"]
    resp = client.post("/api/chat", json={"message": f"我要请假，查看{title}", "session_key": "web:batch-a"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    cards = body.get("cards") or []
    assert any(c.get("kind") == "action_card" and c.get("page_id") == page_id for c in cards)
    assert any(c.get("kind") == "intake_trigger" and c.get("request_type") == "leave" for c in cards)


def test_structured_handoff_precheck_oa_summary_and_csv_export(client, fake_llm, seeded_wiki):
    tpls = client.get("/api/handoff/templates")
    assert tpls.status_code == 200
    assert any(item["type"] == "leave" for item in tpls.json()["items"])

    chat = client.post("/api/chat", json={"message": "我要请假回家几天", "session_key": "web:leave-1"}).json()
    conv_id = chat["conversation_id"]

    created = client.post(
        "/api/handoff",
        json={
            "conversation_id": conv_id,
            "reason": "confirm",
            "contact": "13900001111",
            "request_type": "leave",
            "structured_payload": {
                "student_name": "张三",
                "student_id": "2024001",
                "leave_type": "事假",
                "start_time": "2026-12-12 08:00",
                "end_time": "2026-12-16 20:00",
                "destination": "西安市外探亲",
                "parent_notified": "已知情同意",
            },
        },
    )
    assert created.status_code == 200, created.text
    ticket = created.json()
    assert ticket["request_type"] == "leave"
    assert "超过 3 天" in ticket["precheck_note"]

    listed = client.get("/api/handoff").json()
    row = next(item for item in listed["items"] if item["ticket_no"] == ticket["ticket_no"])
    assert row["structured_payload"]["student_name"] == "张三"
    assert "【请假审批预审】" in row["oa_summary"]
    assert "姓名：张三" in row["oa_summary"]

    exported = client.get("/api/handoff/export")
    assert exported.status_code == 200
    assert "text/csv" in exported.headers["content-type"]
    assert ticket["ticket_no"] in exported.text
    assert "请假审批预审" in exported.text
