"""Batch B tests: handoff distillation, micro-notes (#记住/#勘误), gap attribution & alias verify."""
from __future__ import annotations

import sqlite3

from app import config, db
from app.adapters.base import CHANNEL_QQ_OFFICIAL, CHAT_PRIVATE, IncomingMessage
from app.services import bot_pipeline, wiki_builder


def test_batch_b_migration_adds_columns(clean_state):
    with sqlite3.connect(str(config.DB_PATH)) as conn:
        conn.executescript(
            """
            DROP TABLE IF EXISTS knowledge_gaps;
            CREATE TABLE knowledge_gaps (
                id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                normalized_key TEXT NOT NULL,
                sample_message_id TEXT,
                channel TEXT NOT NULL DEFAULT 'web',
                count INTEGER NOT NULL DEFAULT 1,
                reasons TEXT NOT NULL DEFAULT '[]',
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                priority INTEGER NOT NULL DEFAULT 0,
                linked_page_id TEXT,
                linked_document_id TEXT,
                assignee_id TEXT,
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
    db.init_db()
    cols = {r["name"] for r in db.query("PRAGMA table_info(knowledge_gaps)")}
    assert {"gap_kind", "suggested_page_id", "verified_at", "verified_hit"}.issubset(cols)


def test_handoff_distill_redacts_pii_and_creates_draft(client, fake_llm, seeded_wiki):
    chat = client.post(
        "/api/chat",
        json={"message": "请问怎么补办校园卡？手机号 13812345678", "session_key": "web:distill"},
    ).json()
    conv_id = chat["conversation_id"]

    created = client.post(
        "/api/handoff",
        json={"conversation_id": conv_id, "reason": "not_solved", "contact": "13812345678"},
    ).json()
    handoff_id = client.get("/api/handoff").json()["items"][0]["id"]

    # 未回复前不允许沉淀
    early = client.post(f"/api/handoff/{handoff_id}/distill", json={})
    assert early.status_code == 400

    client.post(
        f"/api/handoff/{handoff_id}/reply",
        json={"content": "先在手机一卡通挂失，再去自助机补办，联系老师 13900009999（办公室 029-88491234）。"},
    )
    distilled = client.post(f"/api/handoff/{handoff_id}/distill", json={})
    assert distilled.status_code == 200, distilled.text
    payload = distilled.json()
    assert payload["ok"] is True
    assert payload["already_distilled"] is False
    page = payload["page"]
    assert page["status"] == "needs_review"
    assert "13812345678" not in page["body_md"]
    assert "13900009999" not in page["body_md"]
    assert "029-88491234" in page["body_md"]

    # 幂等：重复调用返回同一个词条
    again = client.post(f"/api/handoff/{handoff_id}/distill", json={}).json()
    assert again["already_distilled"] is True
    assert again["page"]["id"] == page["id"]


def test_bot_micro_note_command_and_upsert(client, fake_llm):
    channel = {"type": "qq_official", "config": {"admin_user_ids": ["admin-1"]}}
    non_admin = IncomingMessage(
        channel=CHANNEL_QQ_OFFICIAL,
        channel_id="ch-1",
        text="#记住 东区浴室维修",
        user_id="student-1",
        user_name="学生",
        chat_type=CHAT_PRIVATE,
    )
    res_denied = bot_pipeline.handle_incoming(non_admin, channel_config=channel["config"])
    assert "仅限管理员" in res_denied["reply"]

    admin_msg = IncomingMessage(
        channel=CHANNEL_QQ_OFFICIAL,
        channel_id="ch-1",
        text="#记住 东区澡堂维修通知：本周六东区澡堂停水维修，有效期至 2026-12-30",
        user_id="admin-1",
        user_name="辅导员",
        chat_type=CHAT_PRIVATE,
    )
    res_ok = bot_pipeline.handle_incoming(admin_msg, channel_config=channel["config"])
    assert "已新增微知识词条" in res_ok["reply"]
    assert "2026-12-30" in res_ok["reply"]

    # 学生立即提问应能命中
    ans = client.post("/api/chat", json={"message": "东区澡堂维修通知是什么时候？"}).json()
    assert ans["retrieval"]["wiki_used"] is True
    assert any("东区澡堂维修通知" in c["page_title"] for c in ans["citations"])


def test_gap_alias_classification_and_verify_flow(client, fake_llm):
    # 创建一个“本科生综合测评细则”词条，未包含“综测打分”别名
    page = wiki_builder.upsert_micro_note(
        "综合测评包含学业成绩与素质加分两部分。",
        title="本科生综合测评细则",
        tags=["奖助学金"],
    )
    page_id = page["id"]

    # 插入一条与该词条有重叠但命中了 no_hit 的缺口
    from app.services import insights

    gap = insights._upsert_gap(
        question="综合测评细则打分怎么算？",
        channel="web",
        message_id="m-1",
        reasons=["no_hit"],
    )
    assert gap is not None
    detail = insights.get_gap(gap["id"])
    assert detail["gap_kind"] == "alias_gap"
    assert detail["suggested_page_id"] == page_id

    # 一键补充别名并自动回归验证命中
    fixed = client.post(
        f"/api/insights/gaps/{gap['id']}/alias",
        json={"page_id": page_id, "aliases": ["综合测评细则打分", "综测打分"]},
    )
    assert fixed.status_code == 200, fixed.text
    gap_after = fixed.json()["gap"]
    assert gap_after["status"] == "linked"
    assert gap_after["verified_hit"] == 1


def test_rephrase_followup_captures_implicit_gap(client, fake_llm, seeded_wiki):
    first = client.post("/api/chat", json={"message": "奖学金怎么评定？", "session_key": "web:rephrase-1"}).json()
    conv_id = first["conversation_id"]
    second = client.post(
        "/api/chat",
        json={"message": "不是这个，我是问研究生奖学金", "conversation_id": conv_id},
    )
    assert second.status_code == 200
    gaps = client.get("/api/insights/gaps?status=open").json()["items"]
    assert any("rephrase_followup" in (g.get("reasons") or []) for g in gaps)
