"""校园事务预审编排（无需校内封闭系统 API 的前置减负层）。

功能：
1. 定义常见校园高频事务结构化表单模板（请假、证明/盖章、缓考、报销资助、人工咨询）；
2. 在对话中识别事务办理意图，返回可直接打开对应预审单的动作卡片（intake_trigger）；
3. 根据学生提交的结构化字段 + 命中的 Wiki 校规词条，生成合规预检提示（precheck_note）
   和可直接复制粘贴进校内封闭 OA/学工系统的标准摘要（oa_summary）。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

REQUEST_TYPES: dict[str, dict[str, Any]] = {
    "consult": {
        "type": "consult",
        "label": "一般人工咨询",
        "description": "对政策细节有疑问、需要辅导员进一步确认或解答。",
        "fields": [],
        "tips": "简要说明问题和联系方式，辅导员将在工作时间内回复。",
    },
    "leave": {
        "type": "leave",
        "label": "请假审批预审",
        "description": "病假、事假、实习/竞赛/回家等离校或请假申请的资料预收与校规预检。",
        "fields": [
            {"key": "student_name", "label": "姓名", "required": True, "type": "text", "placeholder": "例如：张三"},
            {"key": "student_id", "label": "学号 / 班级", "required": True, "type": "text", "placeholder": "例如：2024xxxxxx / 集成2401"},
            {"key": "leave_type", "label": "请假类型", "required": True, "type": "select", "options": ["事假", "病假", "公假/竞赛", "节假日/其他离校"]},
            {"key": "start_time", "label": "开始日期/时间", "required": True, "type": "text", "placeholder": "例如：2026-12-12 08:00"},
            {"key": "end_time", "label": "结束日期/时间", "required": True, "type": "text", "placeholder": "例如：2026-12-14 20:00"},
            {"key": "destination", "label": "去向与详细事由", "required": True, "type": "textarea", "placeholder": "说明离校/请假去向、具体事由"},
            {"key": "parent_notified", "label": "家长是否已知情同意", "required": True, "type": "select", "options": ["已知情同意", "尚未告知（需补充）", "校内不离校无需"]},
            {"key": "proof_note", "label": "证明材料说明", "required": False, "type": "text", "placeholder": "如：校医院诊断证明/家长聊天截图/竞赛通知（提交后可在微信补充原图）"},
        ],
        "tips": "病假建议准备医院证明；离校请提前告知家长并保留沟通截图，提交后辅导员核对即可直接进校内系统审批。",
    },
    "certificate": {
        "type": "certificate",
        "label": "证明 / 盖章 / 表格办理",
        "description": "在读证明、成绩单盖章、实习介绍信、各类签字盖章申请。",
        "fields": [
            {"key": "student_name", "label": "姓名", "required": True, "type": "text", "placeholder": "例如：李四"},
            {"key": "student_id", "label": "学号 / 年级", "required": True, "type": "text", "placeholder": "例如：2023xxxxxx"},
            {"key": "cert_type", "label": "办理事项", "required": True, "type": "text", "placeholder": "例如：在读证明 / 实习介绍信 / 奖学金表签字盖章"},
            {"key": "purpose", "label": "用途与接收单位", "required": True, "type": "text", "placeholder": "例如：办理签证 / 某某公司实习入职"},
            {"key": "deadline", "label": "最晚需要时间", "required": False, "type": "text", "placeholder": "例如：本周五前"},
        ],
        "tips": "请先确认是否已有对应空白模板（可在知识库「表格模板」中下载填写后再找老师签字）。",
    },
    "exam_defer": {
        "type": "exam_defer",
        "label": "缓考 / 考试异动申请",
        "description": "因病、竞赛或突发情况申请缓考或考试时间冲突协调。",
        "fields": [
            {"key": "student_name", "label": "姓名", "required": True, "type": "text", "placeholder": "例如：王五"},
            {"key": "student_id", "label": "学号 / 学院", "required": True, "type": "text", "placeholder": "例如：2024xxxxxx"},
            {"key": "course_name", "label": "课程名称", "required": True, "type": "text", "placeholder": "例如：高等数学（上）"},
            {"key": "exam_date", "label": "原定考试时间", "required": True, "type": "text", "placeholder": "例如：2026-12-20 09:00"},
            {"key": "reason", "label": "申请原因与证明材料", "required": True, "type": "textarea", "placeholder": "说明原因及是否已开具校医院/三甲医院证明等"},
        ],
        "tips": "缓考一般需在考前按学校要求提交医院或冲突证明，并在教务系统同步申请。",
    },
    "reimbursement": {
        "type": "reimbursement",
        "label": "报销 / 资助材料预审",
        "description": "奖助学金认定材料、医疗/差旅/竞赛报销单据核对与预审。",
        "fields": [
            {"key": "student_name", "label": "姓名", "required": True, "type": "text", "placeholder": "例如：赵六"},
            {"key": "student_id", "label": "学号 / 班级", "required": True, "type": "text", "placeholder": "例如：2024xxxxxx"},
            {"key": "item_type", "label": "项目类别", "required": True, "type": "text", "placeholder": "例如：大学生医保报销 / 困难补助 / 竞赛差旅报销"},
            {"key": "amount", "label": "涉及金额/学期", "required": False, "type": "text", "placeholder": "例如：约 420 元 / 2026 秋"},
            {"key": "attachments_note", "label": "已准备单据/材料", "required": True, "type": "textarea", "placeholder": "列出已准备的发票、病历、审批表或电子材料情况"},
        ],
        "tips": "报销类事项对发票抬头、病历与签字要求较严格，建议先把已备材料列清楚，由老师一次核对确认。",
    },
    "other": {
        "type": "other",
        "label": "其他校园事务",
        "description": "宿舍调整、档案派遣、三方协议等其他需要辅导员协调的事务。",
        "fields": [
            {"key": "student_name", "label": "姓名", "required": False, "type": "text", "placeholder": "选填"},
            {"key": "student_id", "label": "学号 / 班级", "required": False, "type": "text", "placeholder": "选填"},
            {"key": "detail", "label": "事务详情", "required": True, "type": "textarea", "placeholder": "请说明具体需要协助的事项与时间要求"},
        ],
        "tips": "写清楚关键时间点和前置进展，方便辅导员快速处理。",
    },
}

_INTENT_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("leave", ("我要请假", "想请假", "怎么请假", "请病假", "请事假", "离校申请", "请假审批", "销假")),
    ("exam_defer", ("申请缓考", "办缓考", "考试冲突", "缓考怎么", "重修申请", "补考申请")),
    ("certificate", ("开在读证明", "开证明", "在读证明", "盖章", "实习介绍信", "成绩单证明", "签字盖章")),
    ("reimbursement", ("报销", "医疗报销", "助学金申请", "困难补助申请", "医保报销")),
]


def allowed_request_types() -> set[str]:
    return set(REQUEST_TYPES.keys())


def request_type_label(request_type: str) -> str:
    spec = REQUEST_TYPES.get(str(request_type or "consult").strip().lower())
    return str((spec or REQUEST_TYPES["consult"])["label"])


def get_templates() -> list[dict[str, Any]]:
    return [dict(spec) for spec in REQUEST_TYPES.values()]


def detect_trigger_card(question: str) -> dict[str, Any] | None:
    """当学生问题表达了明确的事务办理需求时，返回预审单触发卡片。"""
    text = re.sub(r"\s+", "", str(question or ""))
    if not text:
        return None
    for req_type, keywords in _INTENT_RULES:
        if any(kw in text for kw in keywords):
            spec = REQUEST_TYPES[req_type]
            return {
                "kind": "intake_trigger",
                "request_type": req_type,
                "title": f"需要正式办理「{spec['label']}」？",
                "summary": spec["description"],
                "action_label": f"填写{spec['label']}单",
            }
    return None


def normalize_payload(request_type: str, raw: Any) -> dict[str, str]:
    req_type = str(request_type or "consult").strip().lower()
    if req_type not in REQUEST_TYPES:
        req_type = "other"
    if not isinstance(raw, dict):
        return {}
    allowed_keys = {f["key"] for f in REQUEST_TYPES[req_type]["fields"]}
    cleaned: dict[str, str] = {}
    for key, value in raw.items():
        k = str(key or "").strip()
        if not k or (allowed_keys and k not in allowed_keys):
            continue
        v = str(value or "").strip()
        if v:
            cleaned[k] = v[:800]
    return cleaned


def _estimate_days(start_text: str, end_text: str) -> float | None:
    date_re = re.compile(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})")
    m1 = date_re.search(start_text or "")
    m2 = date_re.search(end_text or "")
    if not m1 or not m2:
        return None
    try:
        d1 = datetime(int(m1.group(1)), int(m1.group(2)), int(m1.group(3)))
        d2 = datetime(int(m2.group(1)), int(m2.group(2)), int(m2.group(3)))
    except ValueError:
        return None
    diff = (d2 - d1).days + 1
    return float(diff) if diff >= 0 else None


def build_precheck(
    *,
    request_type: str,
    structured_payload: dict[str, str] | None,
    summary: str = "",
    contact: str = "",
    matched_titles: list[str] | None = None,
) -> dict[str, Any]:
    """根据结构化申请内容生成合规预检信息与可复制入封闭系统的标准摘要。"""
    req_type = str(request_type or "consult").strip().lower()
    if req_type not in REQUEST_TYPES:
        req_type = "consult"
    spec = REQUEST_TYPES[req_type]
    payload = structured_payload or {}

    missing: list[str] = []
    lines: list[str] = []
    for field in spec["fields"]:
        val = str(payload.get(field["key"]) or "").strip()
        if field.get("required") and not val:
            missing.append(field["label"])
        if val:
            lines.append(f"{field['label']}：{val}")

    notes: list[str] = []
    if req_type != "consult":
        if missing:
            notes.append(f"待补充必填项：{'、'.join(missing)}")
        elif spec["fields"]:
            notes.append("基础表单字段已齐全")

    if req_type == "leave":
        days = _estimate_days(payload.get("start_time", ""), payload.get("end_time", ""))
        if days is not None:
            notes.append(f"预估请假天数：约 {int(days)} 天")
            if days > 3:
                notes.append("超过 3 天通常需学院分管领导审批，请核对校规权限")
        if payload.get("leave_type") == "病假" and not payload.get("proof_note"):
            notes.append("病假建议核对医院/校医院诊断证明")
        if "尚未" in str(payload.get("parent_notified") or ""):
            notes.append("离校前需先联系家长确认知情")

    if matched_titles:
        notes.append("关联校规：" + "、".join(f"《{t}》" for t in matched_titles[:3]))

    precheck_note = "；".join(notes)
    header = f"【{spec['label']}】"
    oa_parts = [header]
    if lines:
        oa_parts.extend(lines)
    if summary and summary.strip():
        oa_parts.append(f"诉求/备注：{summary.strip()}")
    if contact and contact.strip():
        oa_parts.append(f"联系方式：{contact.strip()}")
    if precheck_note:
        oa_parts.append(f"预审提示：{precheck_note}")
    oa_summary = "\n".join(oa_parts)

    return {
        "request_type": req_type,
        "request_type_label": spec["label"],
        "missing": missing,
        "ready": len(missing) == 0,
        "precheck_note": precheck_note,
        "oa_summary": oa_summary,
    }


__all__ = [
    "REQUEST_TYPES",
    "allowed_request_types",
    "build_precheck",
    "detect_trigger_card",
    "get_templates",
    "normalize_payload",
    "request_type_label",
]
