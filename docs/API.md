# API 速览（LLM Wiki · v0.2.2）

> 本文件是接口的快速上手版本；**字段与行为的唯一事实源是 [WIKI-DESIGN.md](WIKI-DESIGN.md) §4 与 [CONTRACT.md](CONTRACT.md) §5**。启动服务后可访问交互式文档：
>
> - Swagger UI：<http://127.0.0.1:8000/api/docs>
> - OpenAPI JSON：<http://127.0.0.1:8000/api/openapi.json>

## 1. 通用约定

| 项目 | 说明 |
|------|------|
| 前缀 | 所有接口位于 `/api` 下，JSON 响应（上传为 multipart，公众号为 XML） |
| 错误格式 | `HTTPException(status_code, detail="中文可读信息")`，前端按 `detail` 展示 |
| 鉴权 | 默认无鉴权（本地演示）；设置环境变量 `NPU_ADMIN_TOKEN` 后，除 `POST /api/chat`、`GET/HEAD/OPTIONS` 与机器人 webhook（自带通道 token/签名）外的**写操作**以及**历史会话接口**需请求头 `X-Admin-Token: <token>`；缺失/错误 → 401 |
| 时间格式 | ISO 字符串（本地时间），ID 为 32 位 hex |
| 上传限制 | 单文件 ≤ 20MB（`NPU_MAX_UPLOAD_MB`），支持 `.md/.markdown/.txt/.pdf/.docx/.doc/.xlsx/.csv/.json/.html/.htm` |
| 知识模型 | `knowledge_mode: "llm-wiki"`；无 embedding / 向量库 / rerank / chunk 检索 |
| LLM 依赖 | 上传编译、高质量回答需要真实 LLM；mock 模型下编译会被拒绝、问答降级（`fallback=true`） |
| 安全响应头 | 所有响应默认带 `Content-Security-Policy`、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: same-origin`；CORS 默认关闭（仅 `NPU_CORS_ORIGINS` 白名单） |
| 部署约束 | 监听非 `127.0.0.1` 时必须设置 `NPU_ADMIN_TOKEN`，否则拒绝启动（仅可信内网临时演示可 `NPU_ALLOW_INSECURE_LAN=1`）；`GET /system/info` 不返回任何绝对路径 |

## 2. 接口分组

| 分组 | 主要接口 | 说明 |
|------|----------|------|
| 系统 | `GET /health`、`GET /system/info`、`GET /system/stats`、`GET/PUT /settings` | 健康检查（含 `knowledge_mode`、`wiki_pages`）、运行信息、统计、可编辑设置 |
| 对话 | `POST /chat`、`GET /chat/conversations`、`GET /chat/conversations/{id}/messages`、`DELETE /chat/conversations/{id}` | Wiki 导航问答 + 双层引用 + `navigation` 元信息 |
| 源文件 | `POST/GET /knowledge/documents`、`GET/DELETE /knowledge/documents/{id}`、`GET .../download`、`POST .../reindex`、`POST /knowledge/seed`、`GET /knowledge/stats` | 上传并**同步编译**、列表/详情/下载/删除/重建、导入预编译快照、统计 |
| 快速收录 | `POST /knowledge/import/url`、`POST /knowledge/import/text`、`POST /knowledge/import/batch` | 移动端：URL 抓取正文、粘贴文本、批量链接（≤5）→ 生成源文件并编译词条（见 [MOBILE-OPS.md](MOBILE-OPS.md)） |
| 文件夹扫描 | `POST /knowledge/scan-dir` | 管理员指定服务器本地文件夹 → 后台批量扫描并收录（202 + `job_id`；目录深度默认 4 层、单次默认 ≤200 个文件） |
| Wiki | `GET /wiki/tree`、`GET /wiki/pages`、`GET/PUT/DELETE /wiki/pages/{id}`、`POST /wiki/search`、`GET /wiki/stats`、`POST /wiki/rebuild`、`GET /wiki/builds`、`GET /wiki/builds/{id}`、`POST /wiki/seed` | 目录、浏览、搜索、编辑、重建与构建记录 |
| 模型 | `GET/POST /models/providers`、`PUT/DELETE /models/providers/{id}`、`POST .../test`、`GET/POST /models`、`PUT/DELETE /models/{id}`、`POST /models/{id}/default`、`POST /models/{id}/test` | Provider / 模型 CRUD、默认模型、连通性测试 |
| 机器人 | `GET/POST /bots/channels`、`PUT/DELETE /bots/channels/{id}`、`POST .../test`、`GET /bots/logs`、`GET/POST /bots/wechat/{id}` | 通道管理、控制台模拟、公众号回调；回答复用 counselor |

> **已移除**：`GET /knowledge/documents/{id}/chunks`、`POST /knowledge/search`（经典 RAG 遗留）。

## 3. 系统

### 3.1 健康检查

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health
```

```jsonc
// GET /api/health
{
  "status": "ok", "app": "NPU-Assistant", "version": "0.2.1",
  "time": "2026-10-22T17:30:00",
  "knowledge_mode": "llm-wiki",
  "wiki_pages": 20,
  "default_model": { "id": "…", "display_name": "DeepSeek Chat",
                     "model_name": "deepseek-chat", "provider_type": "openai" }
}
```

- `GET /system/stats` 返回 `documents / ready_documents / wiki_pages / wiki_sources / messages / conversations / providers / models / bot_channels / db_size_bytes`。
- `GET /system/info` 返回公开的运行配置：`app / version / knowledge_mode / wiki_seed_available / frontend_ready / supported_exts / max_upload_mb / url_import_max_mb`（默认 `8.0`）/ `url_import_max_urls`（`5`）/ `admin_token_required` / `auto_seed` / `cors_enabled` / `insecure_bind`；**不返回 `data_dir`/`db_path` 等绝对路径**（防止泄露部署布局）。

### 3.2 设置

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/settings
```

可编辑项：`counselor_name`、`system_prompt`、`welcome_message`、`quick_questions`、`wiki_max_pages`（1–5，默认 3）、`wiki_answer_max_chars`（2000–20000，默认 9000）、`citations_enabled`、`bot_reply_footer`。

```powershell
$body = @{ wiki_max_pages = 4; wiki_answer_max_chars = 8000 } | ConvertTo-Json
Invoke-RestMethod -Method Put http://127.0.0.1:8000/api/settings `
  -ContentType "application/json; charset=utf-8" -Body $body
```

## 4. Wiki（词条）

### 4.1 目录树

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/wiki/tree
```

```jsonc
// GET /api/wiki/tree
{
  "total": 20,
  "groups": [
    { "tag": "奖助", "count": 4, "pages": [
      { "id": "…", "title": "国家奖学金申请", "summary": "……",
        "tags": ["奖助", "奖学金"], "source_count": 1, "updated_at": "…" }
    ]}
  ]
}
```

无 tag 的词条归入「其他」分组；按 tag 排序。

### 4.2 词条列表 / 详情 / 编辑 / 删除

```powershell
# 列表（支持 q / tag / limit / offset）
Invoke-RestMethod "http://127.0.0.1:8000/api/wiki/pages?q=奖学金&limit=20"

# 详情：含 body_html、来源锚点与相关词条
Invoke-RestMethod http://127.0.0.1:8000/api/wiki/pages/<page_id>

# body_html 由后端 html.escape + markdown 渲染，并做链接协议白名单清洗：
# javascript:/data:/vbscript:/file: 等危险链接移除 href；外链补 target + rel="noopener noreferrer"。

# 编辑（局部更新，version+1，status 置回 ready）
$body = @{ summary = "更新后的摘要"; body_md = "## 申请条件`n……"; tags = @("奖助") } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Put http://127.0.0.1:8000/api/wiki/pages/<page_id> `
  -ContentType "application/json; charset=utf-8" -Body $body

# 删除
Invoke-RestMethod -Method Delete http://127.0.0.1:8000/api/wiki/pages/<page_id>
```

```jsonc
// GET /api/wiki/pages/{id}
{
  "id": "…", "slug": "国家奖学金申请", "title": "国家奖学金申请",
  "summary": "……", "body_md": "## 申请条件\n……", "body_html": "<h2>申请条件</h2>…",  "aliases": ["国奖"], "tags": ["奖助"], "status": "ready", "version": 2,
  "source_count": 1, "created_at": "…", "updated_at": "…",
  "sources": [
    { "document_id": "…", "document_title": "国家奖学金与奖助学金评审办法（示例）",
      "source_file": "国家奖学金与奖助学金评审办法.md",
      "section": "五、申请材料清单", "quote": "……" }
  ],
  "links": [{ "page_id": "…", "title": "家庭经济困难认定", "relation": "related" }]
}
```

### 4.3 导航搜索（可观测 `method`）

```powershell
$body = @{ query = "国家奖学金怎么申请"; limit = 5 } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/wiki/search `
  -ContentType "application/json; charset=utf-8" -Body $body
```

```jsonc
// POST /api/wiki/search
{
  "query": "国家奖学金怎么申请",
  "method": "keyword",              // exact | keyword | llm | none
  "candidates": [{ "page_id": "…", "title": "国家奖学金申请", "summary": "…",
                   "score": 0.62, "reason": "标题/别名/关键词重合" }],
  "selected":   [{ "page_id": "…", "title": "国家奖学金申请", "summary": "…",
                   "score": 0.62, "reason": "keyword" }],
  "latency_ms": 18
}
```

- `method=exact`：标题/别名精确命中；
- `method=keyword`：关键词覆盖率得分 ≥ 0.34；
- `method=llm`：词法信号不足时由 LLM 读目录选页；
- `method=none`：无候选（`selected=[]`）。

### 4.4 统计与重建

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/wiki/stats
# → {"pages":20,"sources":23,"documents":10,"by_tag":{...},"last_build":{...}}

# 全部重建（后台任务，202）
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/wiki/rebuild `
  -ContentType "application/json" -Body "{}"
# → {"build_id":"…","status":"running"}

# 单篇同步重建
$body = @{ document_id = "<doc_id>" } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/wiki/rebuild `
  -ContentType "application/json; charset=utf-8" -Body $body

# 构建状态 / 最近记录
Invoke-RestMethod http://127.0.0.1:8000/api/wiki/builds/<build_id>
Invoke-RestMethod "http://127.0.0.1:8000/api/wiki/builds?limit=10"
```

> 全部重建会按编译单元多次调用 LLM，消耗 Token；无真实模型时构建会 `failed` 并写入中文 `error`。

## 5. 源文件（上传并编译）

### 5.1 上传

```powershell
$form = @{
  file  = Get-Item .\docs\DEMO.md
  title = "演示文件"
  tags  = "演示,测试"
}
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/documents -Form $form
```

```jsonc
// 201 Created（同步完成解析 + 编译；编译需要真实 LLM）
{
  "id": "…", "title": "演示文件", "filename": "DEMO.md", "file_ext": ".md",
  "size_bytes": 8123, "status": "ready", "error": null,
  "tags": ["演示", "测试"], "char_count": 3000, "page_count": 2,
  "source_type": "file", "source_url": "",
  "created_at": "…", "updated_at": "…"
}
```

- LLM 不可用/编译失败：仍返回 doc，但 `status="failed"` 且 `error` 为中文原因，可重试；
- 超大/不支持类型：413 / 400。

### 5.2 列表 / 详情 / 下载 / 删除 / 重建

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/knowledge/documents        # {items,total}，doc 含 page_count
Invoke-RestMethod http://127.0.0.1:8000/api/knowledge/documents/<id>   # doc + wiki_pages:[{id,slug,title,status}]

# 下载原始源文件（附件形式，文件名取上传时的原始文件名）
Invoke-WebRequest http://127.0.0.1:8000/api/knowledge/documents/<id>/download -OutFile 原文.pdf

# 删除：同时删除独占词条、移除共享词条来源、删除物理文件
Invoke-RestMethod -Method Delete http://127.0.0.1:8000/api/knowledge/documents/<id>
# → {"ok":true,"pages_removed":1}

# 重新编译单篇
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/documents/<id>/reindex
# → {"document":{...},"build":{...}}
```

> 对话引用的 `citations[].sources[]` 新增 `source_type`、`source_url`、`download_url`：
> 收录自网页的文档给原网页地址，本地上传文件给 `/api/knowledge/documents/{id}/download`；
> 机器人（QQ/微信/控制台）会在回答末尾追加「相关文件」绝对链接。

### 5.3 预编译快照与统计

```powershell
# 导入 backend/data/wiki_seed.json（幂等）
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/seed
# → {"imported":true,"documents":10,"pages":20,"sources":23,"skipped":0}

Invoke-RestMethod http://127.0.0.1:8000/api/knowledge/stats
# → {"documents":10,"ready_documents":10,"pages":20,"sources":23}
```

### 5.4 快速收录（移动端 / 机器人管理员）

> 完整行为见 [MOBILE-OPS.md](MOBILE-OPS.md) §2。三个接口均属管理类写操作：设置 `NPU_ADMIN_TOKEN` 后必须带 `X-Admin-Token`，否则 401。

**收录网页 / 公众号链接** `POST /knowledge/import/url`

```powershell
$body = @{ url = "https://mp.weixin.qq.com/s/xxxx"; tags = @("公众号", "奖助") } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/import/url `
  -ContentType "application/json; charset=utf-8" -Body $body
```

```jsonc
// 201 Created（新链接；同一 URL 再次收录返回 200 + duplicated=true，不重复编译）
{
  "duplicated": false,
  "document": {
    "id": "…", "title": "国家奖学金申请指南（公众号）", "status": "ready",
    "page_count": 3, "source_type": "url", "source_url": "https://mp.weixin.qq.com/s/xxxx",
    "error": null
  },
  "pages": [{ "id": "…", "title": "国家奖学金申请", "summary": "……" }]
}
```

- 仅支持 `http/https`；手动跟随 ≤5 次重定向、超时 30s、响应 ≤8MB（`NPU_URL_IMPORT_MAX_BYTES` 可调，超限提示会用「文本收录」或调大该变量）、仅接受 HTML/纯文本；
- 默认**拒绝私网/回环地址**（内网部署可设 `NPU_URL_IMPORT_ALLOW_PRIVATE=1`）；`file://`、带账号密码 URL 一律 400；
- 正文提取优先 `#js_content` / `.rich_media_content` / `article|main`，去脚本导航页脚；提取不到正文 → 400 中文原因。

**收录文本** `POST /knowledge/import/text`

```powershell
$body = @{ title = "请假政策（转自班级群）"; text = "……"; tags = @("微信", "请假") } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/import/text `
  -ContentType "application/json; charset=utf-8" -Body $body
```

- `text` 30–200000 字；`title` 为空时取首行（≤40 字）或「未命名资料-时间」；
- 返回结构与 URL 收录一致，`document.source_type="text"`。

**批量收录链接** `POST /knowledge/import/batch`

```powershell
$body = @{ urls = @("https://a.example/1", "https://b.example/2"); tags = @("待整理") } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/import/batch `
  -ContentType "application/json; charset=utf-8" -Body $body
```

```jsonc
// 200 OK：单次 ≤5 条，顺序处理，单条失败不影响其它
{
  "items": [
    { "url": "https://a.example/1", "ok": true, "duplicated": false,
      "document_id": "…", "pages": [{ "id": "…", "title": "…" }], "error": null },
    { "url": "https://b.example/2", "ok": false, "duplicated": false,
      "document_id": null, "pages": [], "error": "网页抓取失败：…" }
  ]
}
```

> 文档对象新增 `source_type`（`file|url|text`）与 `source_url`，在 `/knowledge/documents` 列表与详情中返回。

**扫描目录配置与预览**（均需 `content:write`，目录不向匿名/只读账号返回）：

- `GET /knowledge/scan-directory`：当前/默认目录、配置来源、项目根目录、允许根范围、扩展名、文件数与深度限制；旧配置失效时返回 `accessible=false` 和诊断信息。
- `PUT /knowledge/scan-directory {"path":"..."}`：校验后保存绝对目录；空字符串恢复系统默认目录。
- `POST /knowledge/scan-directory/preview {"path":"...","recursive":true}`：只预览，不入队；返回 `{path, files, truncated, samples:[{name,size_bytes}], max_files, max_depth}`，样例最多 12 条。
- 路径在运行服务的电脑上解析；相对路径以项目根目录为基准。

**扫描本地文件夹** `POST /knowledge/scan-dir`（管理员）

```powershell
$body = @{ path = "D:\资料\学生手册"; recursive = $true } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/knowledge/scan-dir `
  -ContentType "application/json; charset=utf-8" -Body $body
```

```jsonc
// 202 Accepted：后台逐个解析/编译，进度见 GET /api/jobs/{job_id}
{ "job_id": "…", "status": "queued", "path": "已解析的服务器目录", "files": 12,
  "message": "发现 12 个可收录文件，已开始后台收录；进度可在「运维管理 → 任务」查看。" }
```

- 目录必须存在且是文件夹；配置 `NPU_SCAN_ROOTS`（多个用 `os.pathsep` 分隔）时只允许扫描这些根目录下的文件夹；
- 单次文件数上限 `NPU_SCAN_MAX_FILES`（默认 200），目录深度上限 `NPU_SCAN_MAX_DEPTH`（默认 4），跳过隐藏文件/临时文件与不支持的类型；
- 任务固定使用提交时已解析的绝对目录，排队期间默认配置变化不会改变任务目标。
- 任务结果：`{files, imported_count, failed_count, imported[], failed[]}`，单个文件失败不影响整批。

## 6. 对话（双层引用）

```powershell
$body = @{
  message = "国家奖学金怎么申请？需要哪些材料？"
  channel = "web"
  session_key = "web:demo"
  conversation_id = $null
} | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/chat `
  -ContentType "application/json; charset=utf-8" -Body $body
```

```jsonc
// POST /api/chat（真实 LLM 成功时 fallback=false；mock/失败时 true 并返回词条摘录）
{
  "conversation_id": "…",
  "reply": "…… [1][2]",
  "citations": [
    {
      "index": 1,
      "page_id": "…",
      "page_title": "国家奖学金申请",
      "summary": "……",
      "snippet": "词条正文摘录 ≤200 字",
      "sources": [
        { "document_id": "…", "document_title": "国家奖学金与奖助学金评审办法（示例）",
          "source_file": "国家奖学金与奖助学金评审办法.md",
          "section": "五、申请材料清单", "quote": "……" }
      ]
    }
  ],
  "model": "DeepSeek Chat", "provider_type": "openai",
  "latency_ms": 3200, "fallback": false, "sources_used": 2,
  "navigation": { "method": "keyword", "pages": [{ "id": "…", "title": "国家奖学金申请" }] }
}
```

- 无命中：`reply` 为「校园 Wiki 暂未收录」+ 咨询渠道，`citations=[]`，`navigation.method="none"`；
- 多轮对话：把上一轮 `conversation_id` 传回即可；历史消息中的 `citations` 反序列化为同一结构；
- 匿名会话：未传 `session_key` / `conversation_id` 时，服务端生成随机 `session_key`（`web:anonymous-<随机>`），两次提问不会串到同一会话；
- **历史会话接口**（含学生隐私）：`GET /chat/conversations`、`GET /chat/conversations/{id}/messages` 在配置 `NPU_ADMIN_TOKEN` 后需 `X-Admin-Token`（缺失/错误 → 401）；未配置时公开；`POST /chat` 始终公开；
- 机器人渠道（QQ 官方 / 微信 / console）复用同一回答，仅取 `reply` 发送。

## 7. 模型管理（不变）

```powershell
# 新增 OpenAI 兼容 Provider（DeepSeek）
$provider = @{
  name = "DeepSeek"; type = "openai"
  base_url = "https://api.deepseek.com/v1"; api_key = "sk-你的Key"
} | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/models/providers `
  -ContentType "application/json; charset=utf-8" -Body $provider

# 新增模型并设为默认
$model = @{ provider_id = "<provider_id>"; model_name = "deepseek-chat"; is_default = $true } | ConvertTo-Json
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/models `
  -ContentType "application/json; charset=utf-8" -Body $model

# 连通性测试（失败也返回 200 + ok=false）
Invoke-RestMethod -Method Post http://127.0.0.1:8000/api/models/providers/<provider_id>/test
```

`api_key` 只在服务端保存，任何响应只返回 `api_key_masked`（长度 ≤8 显示 `****`，否则 `前4****后4`）。

## 8. 机器人调试（不变）

```powershell
# 控制台通道模拟学生消息（走完整 Wiki 问答链路）
$channels = Invoke-RestMethod http://127.0.0.1:8000/api/bots/channels
$console = $channels.items | Where-Object { $_.type -eq "console" } | Select-Object -First 1
$body = @{ message = "心理中心怎么预约？"; user_name = "演示同学" } | ConvertTo-Json
Invoke-RestMethod -Method Post ("http://127.0.0.1:8000/api/bots/channels/" + $console.id + "/test") `
  -ContentType "application/json; charset=utf-8" -Body $body
```

公众号的回调地址、签名与鉴权规则见 [BOT-INTEGRATION.md](BOT-INTEGRATION.md)。

> **通道安全**：`/bots/channels` 返回的 `config` 中凭据（QQ 官方 `app_secret` / 微信 `token`）脱敏为 `****`+后 4 位，`admin_user_ids` 只显示 `***（N 个管理员）`，并以布尔 `has_access_token` 表示是否已配置；PUT 传空串或脱敏占位表示「不修改」。微信 token 不得为空或 `npu-assistant`，回调校验 ±300 秒时间窗 + nonce 防重放（重复 403，进程内缓存），webhook 请求体上限 2MB（413）。配置 `NPU_ADMIN_TOKEN` 后 `GET /bots/logs` 需 `X-Admin-Token`。

## 9. 手机扫码访问与一键公网（v0.1.1 新增）

| 接口 | 鉴权 | 说明 |
|---|---|---|
| `GET /api/mobile/access` | 公开 | 返回 `preferred_url`、`urls[]`（`kind=public/tunnel/lan/current`）、`qr`（PNG data URL）、`token_required`、`tunnel` 状态与 `hint` |
| `GET /api/mobile/qr.png?url=<http(s)>` | 公开 | 生成指定地址的二维码 PNG；非 http/https 返回 400 |
| `POST /api/mobile/tunnel/start` | 管理令牌；未配置令牌时仅允许本机 | 启动 `cloudflared` 临时隧道，返回最新 access 信息；未安装时 400 + 安装提示 |
| `POST /api/mobile/tunnel/stop` | 同上 | 关闭隧道 |

**首次启用 / 轮换服务端令牌** `POST /system/admin-token/init`

```jsonc
// 未启用：仅本机可初始化；已启用：本机或携带当前 X-Admin-Token 的请求可轮换
{"token": "至少16位随机字符串"}
// 200（首次启用 rotated=false；替换旧令牌 rotated=true）
{"ok": true, "admin_token_required": true, "rotated": true, "persisted": "admin_token.txt"}
```

启用后立即对所有写接口生效，并持久化到 `backend/data/admin_token.txt`（已 gitignore；显式环境变量 `NPU_ADMIN_TOKEN` 优先）。已启用时可在设置页「替换令牌」，服务端会校验当前令牌后原子替换，旧令牌立即失效；携带错误令牌返回 401，非本机且未带当前令牌返回 401，令牌过短返回 400。若通过环境变量配置令牌，轮换请求返回 409，请在部署配置中修改并重启。设置页在服务端未启用令牌时自动显示「启用服务端令牌」按钮。

```jsonc
// GET /api/mobile/access（节选）
{
  "app_version": "0.2.1",
  "token_required": true,
  "preferred_url": "https://xxx.trycloudflare.com",
  "urls": [
    {"url": "https://xxx.trycloudflare.com", "kind": "tunnel", "label": "公网 HTTPS（临时隧道）", "secure": true, "pwa": true},
    {"url": "http://192.168.1.8:8000", "kind": "lan", "label": "局域网", "secure": false, "pwa": false}
  ],
  "qr": "data:image/png;base64,...",
  "tunnel": {"available": true, "running": true, "public_url": "https://xxx.trycloudflare.com", "started_at": 1760000000, "error": ""}
}
```

- 二维码只编码 URL，不含管理令牌；手机扫码后仍需在「设置 → 移动访问与安全」登录（若服务端启用了令牌）。
- 临时隧道地址每次启动都会变化，仅用于演示/临时访问；生产请使用命名 Cloudflare Tunnel / Nginx 反代，并设置 `NPU_PUBLIC_URL` 固定地址。
- 可用环境变量：`NPU_PUBLIC_URL`、`NPU_CLOUDFLARED`、`NPU_TUNNEL_TIMEOUT`（默认 30s）。

## 10. 管理 Agent（右侧常驻面板）

面向管理端的全站对话助手：把知识库收录/重建、服务台缺口与订阅、任务告警、运维 Agent 等页面接口封装为 tools，由 LLM 决定调用（提示词 + JSON 协议，兼容明确的单工具 DSML 输出，非原生 function calling）。

| 接口 | 鉴权 | 说明 |
|---|---|---|
| `POST /api/agent/chat` | 任意登录账号（open 模式放行） | SSE 流式对话。请求 `{"message": "...", "conversation_id": "..."}`（conversation_id 空=自动新建；message ≤4000 字，超出或为空 400）；事件包含 `conversation`（尽早返回会话ID）、`status`（`{phase,text,elapsed_ms}`，仅处理状态）、`tool`、`tool_result`（`{id,name,ok,status,summary,args,result,elapsed_ms}`）、`delta`、`done`（`{reply,steps,stop_reason,elapsed_ms,conversation_id,conversation_title}`）；所有正常/失败/超限路径都有最终正文与done，不含内部错误堆栈；15s `: ping` 保活；限流 20 次/分钟/IP（429）。消息落库到会话，历史由服务端组装（客户端回传 history 一律忽略） |
| `GET /api/agent/tools` | 同上 | 当前账号可用的工具清单（外层 `{items: [{name, description, permission, write, dangerous, required, parameters}], total}`），按角色权限过滤 |
| `GET /api/agent/conversations?limit=` | 同上 | 会话列表（`{id, title, message_count, last_message, updated_at}`，按更新时间倒序） |
| `GET /api/agent/conversations/{id}` | 同上 | 会话详情 + 全部消息（含工具步骤 steps） |
| `PATCH /api/agent/conversations/{id}` | 同上 | 改名 `{"title"}`；首条用户消息自动作为默认标题 |
| `DELETE /api/agent/conversations/{id}` | 同上 | 删除会话及消息 |
| `POST /api/agent/conversations/{id}/rewind` | 同上 | 回滚上下文 `{"message_id"}`：删除该消息及其之后；**仅回退对话内容，不撤销已执行的工具操作** |
| `GET /api/agent/schedules` | 同上 | 定时任务列表 + 可用类型 `kinds` |
| `POST /api/agent/schedules` | `content:write` | 新建：`{"name, kind, config, interval_minutes(15–10080)}`；kind 白名单 `subscription_check_all` / `gap_suggest_all`（config.limit 缺省 10）/ `agent_prompt`（config.prompt 必填） |
| `PATCH /api/agent/schedules/{id}` | `content:write` | 改名/改配置/改间隔（重算下轮）/启停 |
| `POST /api/agent/schedules/{id}/run` | `content:write` | 立即触发一次（不重置周期） |
| `DELETE /api/agent/schedules/{id}` | `content:write` | 删除 |

**工具协议适配**：Agent请求使用JSON对象输出约束（OpenAI兼容服务response_format=json_object、Ollama format=json），其他模型调用默认不变；服务需支持对应选项，不支持时返回模型服务失败说明。标准 JSON 为内部工具协议；完整、唯一的 DSML `calls/function_calls → invoke → parameter` 先转换为内部 JSON，仍通过现有工具注册表、权限、重复保护和确认门执行。支持无参调用、JSON对象参数和显式字符串/JSON类型参数。残缺、混杂、重复参数、多个调用或实体声明返回 `stop_reason=invalid_protocol`，不执行也不当作成功回答；不识别的DSML不会透传正文。模型连续输出单个工具对象+预先回复对象时仅执行工具，丢弃未经执行的回复，待真实结果返回后生成正文。历史消息中的协议标记只给可读说明，不触发重放执行。

**回复展示**：服务端将明确的 `reply` / `replay` 包装、中文结构引号、代码围栏和嵌套回复归一为正文，再发送 `delta` / `done.reply` 并保存会话；无法识别的内部协议返回格式提示。普通文本中的 JSON 示例保持原样，工具权限与确认机制不变。

**本轮预算**：上下文总窗口为 **200,000 tokens**，预计总量达到 **180,000 tokens** 时压缩最旧历史，尽量保留完整近期消息，压缩后目标约 120,000 tokens。预算包含系统提示和工具目录、历史纪要/消息、本轮输入、工具回灌、4,096 tokens 输出预留及 2,048 tokens 模板余量。使用 `tiktoken/cl100k_base` 估算；分词资源不可用时按 UTF-8 字节数保守估算。不同厂商分词和模板不同，所选模型本身必须支持所需窗口。

历史不再按最近 12 条/单条 4000 字符截断，也不再受 500 条展示分页限制。每次用户请求严格最多 200 次工具调用，另留一次最终回答机会（最多 201 次主循环模型调用，不含摘要调用）；单次输出上限 4,096 tokens，普通工具结果回填 2,400 字符，`read_file` / `search_repo` / `read_logs` 分别放宽到 16,000 / 10,000 / 10,000 字符，单轮输入校验仍为 4000 字符。

**执行保护**：同一工具与参数首次重复时只提示模型改用已有结果，第二次重复才停止；连续3次工具失败停止，成功步骤重置失败计数；不再设置180秒累计执行时限，用户停止、单次网络请求超时与模型/工具错误仍生效。`read_file` / `read_logs` 单轮各最多 8 / 6 次，到量后要求模型基于已读内容作答。结构化工具结果保持合法JSON，优先保留错误、目录和任务号并标记裁剪。模型不可用时返回已取得信息及明确说明。确认门结果标记为confirmation，尚未执行。

**模型异常恢复**：Provider 返回全空白正文（HTTP 200、finish_reason=stop）时自动重试，并降级为不带 JSON 输出约束的普通模式再请求一次；空正文不计入熔断，避免一次抖动锁死后续所有对话。模型输出残缺协议、参数别名（arguments/parameters/name/function）或工具与回复混杂时，先进行一次协议纠偏并重新生成；工具目录中的必填项与参数名在服务端校验，缺失或未知参数返回可纠正的错误。模型混入 `ds_safety` 等内部安全分类文本时拒绝展示并纠偏，历史中同类内容不回灌模型。

**过程界面**：处理过程与工具项两级折叠，运行展开、完成收起，保留用户手动开合；只展示真实阶段、参数与结果摘要，不暴露内部推理。凭据字段脱敏，最终正文始终独立。前端兼容旧服务仅done.reply的响应，异常断流有可读反馈。

**扫描工具**：`get_scan_directory`（查询/预览，`content:write`）、`set_scan_directory`（保存默认目录，写审计）、`scan_dir`（后台扫描）共享同一目录校验与解析逻辑。助手扫描前先查询目录，不猜用户设备路径。明确的默认目录问句直接读取运行配置，通常仅一次目录查询且无需模型；文件预览需显式preview=true或指定path，预览失败不抹掉目录信息。

**会话与上下文**：`agent_conversations` / `agent_messages` 服务端持久化，压缩摘要（`summary` + rowid 水位）落会话行，原始消息不删除，回滚语义不变。普通对话与定时指令共享预算；每次工具后继续调用模型前重新检查预算，必要时压缩旧会话及本次请求内较旧的工具轨迹，保留原始任务与最新结果。长消息按约 32K tokens 分片摘要再合并，最终纪要最多 2048 tokens；失败降级为带标记的截断纪要。压缩耗费额外模型调用，未压缩消息保持完整；无法压缩的本轮输入若已超窗，返回可读提示，不发送超预算请求。

**定时任务**：60s tick 调度线程；到期原子抢占（`UPDATE ... WHERE next_run_at=?` 的 rowcount），错过多个周期只补跑一次；tick 只提交 jobs 队列（`subscription_check` / `gap_suggest` / `agent_prompt`），重活在 jobs worker；`agent_prompt` 以系统身份（super_admin/scheduler）执行预设指令一轮，结果落绑定会话（自动创建「定时任务·名称」）并生成 `category=agent` 的 info 告警。

- **权限模型**：对话接口要求 `insights:read`（所有角色满足；open 演示模式下等同超级管理员，全部工具可用）；每个工具声明自己的权限键，执行时按调用者角色校验（`viewer` 只见查询类，`ops:*` 仅超级管理员），Agent 不越权代理。写工具全部记审计（`agent.tool.<name>`，含失败尝试）。
- **高危确认**：删除文档 / 全量重建 / 批准运维修复标记 `dangerous`，服务端设确认门——首次调用返回 `{"need_confirm": true}`，模型复述参数并取得用户同意后带 `"confirm": true` 重调才真正执行。
- **长任务**：扫描目录、重编、找备选、订阅检查、运维修复等返回 `job_id`，模型用 `get_job` 工具轮询。
- **降级**：LLM 不可用（熔断/超时）时返回固定话术，不暴露内部错误。

## 11. 办事卡与结构化事务预审（Batch A）

| 接口 | 鉴权 | 说明 |
|---|---|---|
| `GET /api/wiki/pages?kind=` | 公开 | 新增 `kind` 过滤参数（`policy\|guide\|template\|contact`）；词条对象新增 `page_kind` 与 `action_card` |
| `PUT /api/wiki/pages/{id}` | 需管理权限 | 支持更新 `page_kind` 与 `action_card`（校验 URL 安全协议与字段长度） |
| `POST /api/chat` / `/api/chat/stream` | 公开 | 返回新增 `cards` 数组（包含 `action_card` 办事步骤/材料清单/物料下载链接与 `intake_trigger` 预审触发卡） |
| `GET /api/handoff/templates` | 公开 | 返回事务预审表单模板（一般咨询/请假审批/证明盖章/缓考申请/报销资助/其他） |
| `POST /api/handoff` | 公开 | 新增可选 `request_type` 与 `structured_payload`，服务端自动生成 `precheck_note` 与 `oa_summary` |
| `GET /api/handoff/export` | 需管理权限 | 导出结构化工单 CSV 台账（UTF-8 BOM，支持 `status`/`request_type`/`days` 过滤） |

## 12. 日常自进化闭环（Batch B）

| 接口 | 鉴权 | 说明 |
|---|---|---|
| `POST /api/handoff/{id}/distill` | 需管理权限 | 将已回复/解决工单脱敏提炼为 Wiki 草稿词条（`needs_review`，幂等记录 `distilled_page_id`） |
| `POST /api/insights/gaps/{id}/verify` | 需管理权限 | 用缺口原问题重跑导航并更新 `verified_hit` / `verified_at` |
| `POST /api/insights/gaps/{id}/alias` | 需管理权限 | 一键将缺口关键词补充为目标词条 `aliases` 并关联验证 |
| 机器人 `#记住` / `#勘误` | 通道管理员 | 一句话秒级生成/更新带 `expires_at` 有效期的微知识词条；管理助手新增 `upsert_micro_note` / `add_page_aliases` 工具 |

## 13. Campus Pack 通用化与外部事务连接器预留（Batch C & D）

| 接口 | 鉴权 | 说明 |
|---|---|---|
| `GET/PUT /api/settings` | 公开白名单 / `settings:write` | 新增 `school_name`、`school_short_name`、`ticket_prefix`、`school_campuses`、`official_email_domains`、`official_phone_prefixes` |
| `POST /api/chat` / `/api/chat/stream` | 公开 | 新增可选 `student_profile`（`degree`/`campus`/`grade`/`college`），用于导航加权与回答定制 |
| `GET/POST/DELETE /api/agent/connectors` | `settings:write` | 注册/查看/删除 `mcp_http` / `openapi` / `webhook` 连接器（密钥脱敏，支持 `student`/`admin` 范围、`read`/`draft`/`commit` 风险分级与 `ephemeral` 标记） |
