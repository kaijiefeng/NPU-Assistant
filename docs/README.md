# NPU-Assistant 文档导航

> **AI 生成声明**：本项目完全由 AI 生成，贡献模型包括 **Deepseek-v4.1-flash** 和 **GLM-5.3-flash**；文档同样由 AI 编写，请结合代码与实际部署核对。
>
> 先按角色选文档；所有文档随版本更新，发现过期内容请提 issue 或直接改。
> 当前版本：v0.2.2（2026-11-20 发布）

## 1. 客户 / 使用者

| 文档 | 适合 | 内容 |
|------|------|------|
| [使用手册](../frontend/manual/index.html) | 学生、辅导员 | 怎么提问、看引用、手机收录、机器人、备份 |
| [产品能力总览](../frontend/manual/product.html) | 学院/学工部门、评审 | 产品定位、核心能力、亮点、场景、部署与边界 |

> 服务启动后可直接访问：`http://127.0.0.1:8000/manual/index.html`、`/manual/product.html`。

## 2. 管理员 / 运维

| 文档 | 适合 | 内容 |
|------|------|------|
| [管理员与运维手册](ADMIN-OPS.md) | 辅导员、学院管理员、部署老师 | 部署、令牌、模型、内容运营、机器人、备份、排障、应急 |
| [机器人接入](BOT-INTEGRATION.md) | 配 QQ/微信的人 | QQ 官方、微信公众号的详细配置 |
| [移动端运维](MOBILE-OPS.md) | 手机运营/部署 | 扫码、快速收录、公网隧道、PWA |
| [安全与数据合规](DATA-PROVENANCE.md) | 部署/合规 | 数据来源、外部数据政策、审计 |

## 3. 开发 / 交接

| 文档 | 适合 | 内容 |
|------|------|------|
| [开发手册](DEVELOPER.md) | 接手开发、二次开发 | 架构、模块、数据模型、链路、测试、扩展 recipes、坑 |
| [架构设计](ARCHITECTURE.md) | 开发/评审 | 总体架构、核心链路、模块职责、部署建议 |
| [Wiki 设计](WIKI-DESIGN.md) | 知识层开发 | 编译/导航/引用/提示词/验收标准；v0.2.2 规模与助手预算说明 |
| [开发契约](CONTRACT.md) | 协作开发 | 范围、写作用域、API 概览、纪律 |
| [API 速览](API.md) | 前后端联调 | 接口清单与示例 |
| [检索控制](RETRIEVAL-CONTROL.md) | 问答质量 | 完整性判断、远程兜底 |
| [ELI5 通俗技术报告](eli5/README.md) | 开发/新人交接 | 图文并茂 HTML 设计报告（演进原理、数据流与审阅复盘） |
| [演进 Checklist](EVOLUTION-CHECKLIST.md) | 产品/开发 | Personal Campus Agent Batch A–D 任务清单与交付状态 |
| [v0.2.2 验收](AGENT-MULTITURN-TOOLS-VERIFICATION.md) | 开发/测试 | 管理助手多轮、45 工具、真实模型全功能验收 |
| [代码审阅 2026-11-14（历史）](CODE-REVIEW-2026-11-14.md) | 开发/评审 | 多子智能体交叉复核结论与当时修复优先级 |
| [E2E 交互验收](E2E-VERIFICATION.md) | 开发/测试 | computer use 场景引擎、沙箱隔离、人类化操作、覆盖率与 CI |
| [RSI 自进化与端到端门禁](RSI.md) | 开发/产品 | 反馈→缺口→补料→重编译闭环，以及含移动端的 E2E 准入证据 |
| [采集语料导入报告](HANDBOOK-IMPORT.md) | 运维/产品 | 2585 篇公开文档全量导入结果：词条 287→3686、失败与复跑方式 |
| [检索性能](RETRIEVAL-PERFORMANCE.md) | 开发/运维 | 词条 13 倍后检索为何仍是 50ms：瓶颈、缓存修复与复测脚本 |
| [个人信息保护](PRIVACY.md) | 开发/产品 | 个人信息请求拒绝规则、发布包脱敏与测试 |

## 4. 产品 / 排期

| 文档 | 适合 | 内容 |
|------|------|------|
| [路线图](ROADMAP.md) | 产品/项目 | Top 20 优先级、版本节奏、里程碑、门禁 |
| [v0.2.0 PRD（历史）](PRD-v0.2.0.md) | 产品/开发 | 当时 Top 5 详细设计：反馈/转人工/账号/时效/异步流式 |
| [变更记录](../CHANGELOG.md) | 所有人 | 已发布版本与升级注意 |

## 5. 数据 / 评测

| 文档 | 内容 |
|------|------|
| [NPU 学生手册数据集](../sources/handbook/README.md) | 数据集、版本、指标 |
| [评测报告](../sources/eval/) | 真实问题、覆盖矩阵、检索评测 |
| [校园内容计划](CAMPUS-CONTENT-PLAN.md) | 内容领域与更新方案 |
| [人工下载队列](CAMPUS-MANUAL-QUEUE.md) | WAF/扫描件的人工收录清单 |

## 6. 维护约定

- 客户手册改 `frontend/manual/index.html` / `product.html`，共用样式 `manual.css`。
- 管理员手册改 `ADMIN-OPS.md`；开发手册改 `DEVELOPER.md`；排期改 `ROADMAP.md`。
- 接口/数据模型变更先改 `CONTRACT.md` / `API.md`，再改代码。
- 发布时同步更新：`CHANGELOG.md`、`ROADMAP.md` 状态、README 版本号、客户手册版本号；打 tag 用 `../scripts/release.ps1`，GitHub Release 由 Actions 自动生成（见 `DEVELOPER.md` §17）。
