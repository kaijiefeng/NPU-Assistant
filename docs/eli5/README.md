# ELI5 通俗技术设计报告目录

本目录存放按项目交付流程（见 `AGENTS.md` §7）输出的**图文并茂 HTML 技术报告**，面向开发者、评审人员与新人交接：用生活化类比讲透设计初衷，再用内联 SVG 架构/数据流图与模块级实现细节解释技术落地。

## 报告索引

| 报告 | 覆盖特性 | 核心内容（通俗解释 + 技术实现） |
|---|---|---|
| [LLM Wiki 核心引擎](llm-wiki-architecture.html) | 无向量库知识库底座 | 单 LLM 编译流水线、逐字 `source_quote` 锚点校验、三层 50ms 导航、`[n]` 双层引用、完整性裁判与联网兜底 |
| [管理助手、运维与多渠道机器人](admin-agent-and-ops.html) | Agent 运行时与外延 | 47 工具循环与 200K/180K 上下文压缩、DSML/空正文自愈、60s 调度器、`ops_agent` 隔离 worktree 修 bug、QQ/微信网关 |
| [安全、隐私、时效与韧性基线](safety-privacy-freshness.html) | 校园安全与稳定性 | 危机先于模型拦截、双向隐私脱敏、读取期动态保质期、4 级角色/PBKDF2/CSRF/审计、SQLite 队列与熔断 |
| [Personal Campus Agent 演进（Batch A–D）](campus-agent-evolution.html) | 事务减负、自进化与跨校迁移 | 办事卡与封闭系统预审台、工单沉淀与 `#记住` 微知识、Campus Pack 去 NWPU 化、学生身份加权、ToolProvider 与 MCP 预留、审阅复盘 |

> 提示：所有报告均为零外部依赖单文件 HTML（内联 CSS 与 SVG 图表），直接双击或在静态服务器打开即可浏览。
