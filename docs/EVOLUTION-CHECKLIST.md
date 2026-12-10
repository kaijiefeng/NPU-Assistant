# NPU-Assistant 演进 Checklist（Personal Campus Agent · 易用与自进化）

> 目标：在不依赖封闭校内系统 API 的前提下，将系统打造为**可跨校迁移、主攻校园事务预处理与物料分发、且随辅导员日常工作自然进化**的校园智能助手。
>
> 约束：单 LLM 驱动、FastAPI + stdlib `sqlite3`（兼容旧库迁移）、原生 ES Module 前端、无向量库。

---

## 批次 A：办事卡 / 物料直达 + 结构化事务预审工单（已完成）

- [x] **A1. 数据库兼容迁移（`backend/app/db.py`）**
  - [x] `wiki_pages` 增加 `page_kind`（`policy|guide|template|contact`）与 `action_card`（JSON）
  - [x] `handoff_requests` 增加 `request_type`、`structured_payload`、`precheck_note`、`oa_summary`
- [x] **A2. 词条办事卡与物料直达（`wiki_builder.py` / `wiki_nav.py` / `routers/wiki.py` / `counselor.py`）**
  - [x] 编译提示词支持可选抽取 `page_kind` 与 `action_card`，严格不编造 + URL 安全过滤
  - [x] `GET /api/wiki/pages` 支持 `kind` 筛选；`PUT /api/wiki/pages/{id}` 支持编辑 `page_kind` / `action_card`
  - [x] `wiki_nav.build_cards()` 汇总办事清单、联系方式、模板下载链接；`counselor.answer()` 与流式 SSE 返回 `cards`
- [x] **A3. 结构化事务预审与标准工单收口（`services/intake.py` / `services/handoff.py` / `routers/handoff.py`）**
  - [x] 内置高频校园事务模板（请假、开证明/盖章、缓考、报销资助、一般咨询）
  - [x] `GET /api/handoff/templates` 返回结构化表单模板；问答触发事务意图时在 `cards` 提供预审入口卡
  - [x] `POST /api/handoff` 自动生成 `precheck_note`（合规预检）与 `oa_summary`（一键复制入封闭 OA 摘要）
  - [x] `GET /api/handoff/export` 导出 CSV 台账（受管理员权限保护）
- [x] **A4. 前端体验落地（`chat.js` / `knowledge.js` / `insights-board.js` / `insights.js` / `api.js` / `styles.css`）**
  - [x] 对话页渲染结构化办事卡（可勾选材料清单、电话/地点、下载表格、打开事务预审单）
  - [x] 联系辅导员弹窗升级为「咨询 / 结构化事务预审单」切换
  - [x] 知识库页增加「政策 / 办事指南 / 表格模板 / 联系方式」类型筛选
  - [x] 服务台工单详情展示预检结果与「一键复制 OA 摘要」、支持导出 CSV 台账
- [x] **A5. 契约文档与全量回归验证**
  - [x] 更新 `docs/API.md`、`docs/CONTRACT.md`
  - [x] 新增 `backend/tests/test_batch_a_cards_and_intake.py` 并通过定向回归与前端 `node --check` 校验

---

## 批次 B：融入辅导员日常的自进化闭环（已完成）

- [x] **B1. 工单人工回复一键脱敏沉淀为 Wiki 草稿**（`POST /api/handoff/{id}/distill` + `wiki_builder.distill_qa_draft` + 服务台回复勾选与一键按钮）
- [x] **B2. 管理助手与机器人「随口一句话」微知识/临时勘误**（`upsert_micro_note` + `add_page_aliases` 工具，及机器人 `#记住`/`#勘误`，带 `expires_at` 自动退场）
- [x] **B3. 缺口精细归因与隐性失败捕获**（`missing_doc`/`alias_gap`/`detail_gap`/`conflict` 归因；连续追问与转人工自动入缺口；`POST /insights/gaps/{id}/alias` 一键补别名与 `/verify` 回归检验）

---

## 批次 C：去 NWPU 化（Campus Pack）与学生轻量身份（已完成）

- [x] **C1. 抽离 `Campus Pack` 配置层**（`services/campus_pack.py` + `packs/nwpu/pack.json`，移除 `config.py`/`redaction.py`/`counselor.py`/`wiki_builder.py`/`handoff.py` 中的西工大硬编码）
- [x] **C2. 设置页新增「学校与园区档案」配置**（支持零代码换校、设置学校名/简称/工单前缀/校区/邮箱后缀白名单）
- [x] **C3. 学生轻量身份上下文**（对话页顶部可选 `本科生/研究生` 与 `校区` 胶囊，注入 `wiki_nav` 柔和加权与回答提示词）

---

## 批次 D：远期外部事务连接器与 MCP 接口预留（已完成）

- [x] **D1. 抽象 `ToolProvider` 与 `ExecutionContext`**（隔离 `student` 与 `admin` 工具范围，支持 `read|draft|commit` 风险分级与 `ephemeral` 不落库标记）
- [x] **D2. 预留 `tool_connectors` 注册与轻量 MCP HTTP/OpenAPI 适配器口子**（`db.py`、`services/connectors.py`、`routers/agent.py` `/api/agent/connectors` CRUD 与密钥脱敏）
