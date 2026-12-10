"""Batch C & D tests: Campus Pack portability, student_profile boost & ToolProvider/connectors."""
from __future__ import annotations

from app import config, db
from app.services import agent_tools, campus_pack, connectors, redaction, wiki_builder


def test_campus_pack_generic_mode_and_settings_override(client, monkeypatch):
    monkeypatch.setenv("NPU_CAMPUS_PACK", "generic")
    assert campus_pack.school_name() == "高校"
    assert campus_pack.ticket_prefix() == "CAMPUS"
    # generic 模式下 @nwpu.edu.cn 不在白名单，会被脱敏
    assert "***@nwpu.edu.cn" in redaction.redact_text("邮箱 test@nwpu.edu.cn")

    # 通过设置界面改成任意高校，无需改代码
    res = client.put(
        "/api/settings",
        json={
            "school_name": "西安示例大学",
            "school_short_name": "西示大",
            "ticket_prefix": "XDU",
            "school_campuses": ["北校区", "南校区"],
            "official_email_domains": ["xdu.edu.cn"],
        },
    )
    assert res.status_code == 200, res.text
    try:
        assert campus_pack.school_name() == "西安示例大学"
        assert "office@xdu.edu.cn" in redaction.redact_text("office@xdu.edu.cn")

        chat = client.post("/api/chat", json={"message": "你好"}).json()
        handoff = client.post(
            "/api/handoff",
            json={"conversation_id": chat["conversation_id"], "reason": "other"},
        ).json()
        assert handoff["ticket_no"].startswith("XDU-")
    finally:
        # 还原全局临时库中的学校配置，避免污染后续不依赖 clean_state 的纯单元测试
        for key, val in (
            ("school_name", ""),
            ("school_short_name", ""),
            ("ticket_prefix", ""),
            ("school_campuses", "[]"),
            ("official_email_domains", "[]"),
        ):
            db.set_setting(key, val)


def test_student_profile_boosts_matching_degree_page(client, fake_llm):
    wiki_builder.upsert_micro_note(
        "本科生国家奖学金评定需要综合测评前10%。",
        title="本科生奖学金评定办法",
        tags=["奖助学金"],
    )
    wiki_builder.upsert_micro_note(
        "研究生学业奖学金评定按科研成果与课程成绩计算。",
        title="研究生奖学金评定办法",
        tags=["奖助学金"],
    )

    grad_resp = client.post(
        "/api/chat",
        json={
            "message": "奖学金评定办法是什么？",
            "student_profile": {"degree": "研究生", "campus": "长安校区"},
        },
    )
    assert grad_resp.status_code == 200, grad_resp.text
    cites = grad_resp.json()["citations"]
    assert cites and cites[0]["page_title"] == "研究生奖学金评定办法"
    assert any("研究生" in call for call in fake_llm.calls)


def test_connectors_crud_redaction_scope_isolation_and_fallback(client, monkeypatch):
    # 注册学生可用连接器（含 bearer 密钥）与管理级连接器
    monkeypatch.setattr(config, "URL_IMPORT_ALLOW_PRIVATE", False)
    bad = client.post(
        "/api/agent/connectors",
        json={"name": "本机恶意", "kind": "mcp_http", "base_url": "http://127.0.0.1:9000/mcp"},
    )
    assert bad.status_code == 400

    res_student = client.post(
        "/api/agent/connectors",
        json={
            "name": "校历接口",
            "kind": "mcp_http",
            "base_url": "https://campus.example.edu/mcp",
            "auth_mode": "bearer",
            "scope": "student",
            "risk_level": "read",
            "ephemeral": True,
            "config": {"auth_secret": "super-secret-token-123"},
        },
    )
    assert res_student.status_code == 201, res_student.text
    student_conn = res_student.json()
    assert "auth_secret" not in student_conn["config"]
    assert student_conn["config"]["auth_secret_masked"].endswith("123")

    res_admin = client.post(
        "/api/agent/connectors",
        json={
            "name": "内部审批流",
            "kind": "openapi",
            "base_url": "https://oa.example.edu/api",
            "scope": "admin",
            "risk_level": "commit",
        },
    )
    assert res_admin.status_code == 201
    admin_conn = res_admin.json()

    # 学生工具列表只能看到 scope=student 连接器，绝不暴露管理员内建工具
    student_tools = agent_tools.student_tools_for()
    names = {t["name"] for t in student_tools}
    assert f"connector.{student_conn['id']}" in names
    assert f"connector.{admin_conn['id']}" not in names
    assert "read_logs" not in names and "delete_document" not in names

    # 学生上下文越权调用管理级连接器或内建管理工具必须被拒
    student_ctx = connectors.ExecutionContext(role="viewer", scope="student", user_id="stu-1")
    denied_admin = agent_tools.call_tool_with_context(
        f"connector.{admin_conn['id']}", {"action": "approve"}, student_ctx
    )
    assert "权限不足" in denied_admin["error"]
    denied_builtin = agent_tools.call_tool_with_context("read_logs", {}, student_ctx)
    assert "权限不足" in denied_builtin["error"]

    # 管理端 commit 级连接器未带 confirm 时进入确认门
    admin_ctx = connectors.ExecutionContext(role="super_admin", scope="admin", user_id="admin-1")
    need_confirm = agent_tools.call_tool_with_context(
        f"connector.{admin_conn['id']}", {"action": "approve", "arguments": {}}, admin_ctx
    )
    assert need_confirm.get("need_confirm") is True

    # 删除连接器
    deleted = client.delete(f"/api/agent/connectors/{student_conn['id']}")
    assert deleted.status_code == 200
