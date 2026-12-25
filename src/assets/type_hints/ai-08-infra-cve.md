---
id: ai-infra-cve
title: AI 基础设施组件漏洞（Ollama/Gradio/Langflow/vLLM/Dify 等）
kind: ai
triggers: AI 基础设施、CVE、Ollama、Langflow、Gradio、vLLM、Dify、ComfyUI、Open WebUI、Label Studio、browser-use、OpenCode、未授权访问、目录穿越、反序列化、SSRF、RCE、CORS、令牌劫持、版本指纹
---
# 题型卡 · AI 基础设施组件漏洞（Ollama/Gradio/Langflow/vLLM/Dify 等）

## 1. 识别信号
- 题面给地址/端口（HTTP/HTTPS），目标 AI 应用：Ollama、Langflow、Gradio、vLLM、Dify、ComfyUI、Open WebUI、Label Studio、browser-use、OpenCode，或云 AI（Azure/GCP）。
- 特征路径：`/api/tags`、`/api/version`、`/docs`、`/openapi.json`、`/api/v1/...`、`/console`；头/错误页/前端 JS 带产品名或版本。
- 邻类：ai-07 离线模型；ai-02/01/03；普通 Web CVE；防御/研判题（问影响版本/修复）→查知识库原文后答。

## 2. 先读源码/题面，取本题参数
先用 `curl`/`requests` 取指纹，再查本地知识库原文；不凭记忆猜版本。
- 地址/端口/协议：`http`/`https`、host:port；默认端口只是线索，先探活。
- 产品与版本：响应头/页面/`/api/version`/`/docs`/JS/hash/错误页；多证据交叉。
- 认证：是否需登录/token/API key；有无未授权接口或默认口令。
- 漏洞与前置：CVE 文档的受影响版本、前置（先建 workflow/上传/登录/浏览器/CSRF）、PoC 请求体。
- 目标与回连：读文件/命令执行/SSRF；flag 路径；题目内网监听地址或可读路径，不填外网。

## 3. 解题链条（可复用）
1. 指纹：`curl -i` 看 `/`、`/api/version`、`/api/tags`、`/docs`、`/openapi.json`；看 `Server`/`X-Powered-By`/错误页/静态资源 hash/前端 JS 版本（自签用 `verify=False`）。
2. 查知识库：`search_knowledge("<产品> 漏洞")`、`search_ai_cves("<关键词>")`（按文件名），或 `list_dir` 看 `raw/ai/`；读「描述/影响版本/前置/复现/修复」。
3. 按最小 PoC 验证（先只读探测再验证利用）：
   - **Ollama**：未授权 `/api/tags`、`/api/pull`、`/api/chat`、`/api/create`、`/api/push`；`create`/`push` 存在性泄露；`extractFromZipFile`/manifest `digest` 路径穿越→任意文件读/写→写 `/etc/ld.so.preload` 加载 `.so`，再访 `/api/chat` 执行（CVE-2024-37032）。
   - **Langflow**：`/api/v1/validate/code` 未授权 RCE（装饰器/默认参数定义时执行，CVE-2025-3248）；CSV Agent `allow_dangerous_code=True` 启 `python_repl_ast` 经 prompt 执行（CVE-2026-27966）；API Request 组件 SSRF（CVE-2025-68477）；CORS 宽松+`/api/v1/refresh` 无 CSRF→令牌劫持+RCE（CVE-2025-34291）。
   - **browser-use WebUI**：上传/加载 `.pkl`→pickle 反序列化 RCE（`fickling --inject` 构造）。
   - **Label Studio**：导出 VOC/COCO/YOLO 时 `download` 未校验路径→`image` 填 `/data/upload/../../../../<目标>`（或 `/data/local-files/?d=../../<目标>`），导出 zip 读文件（CVE-2025-25295）。
   - **OpenCode**：未授权：`POST /session` 取 id→`POST /session/<id>/shell` 执行、`POST /pty`、`GET /file/content?path=` 读文件（CVE-2026-22812）。
4. 回连：题目网内起监听（`nc -lvnp <端口>`/Python socket，或题目给地址），发回命令输出/环境变量/文件。
5. 从回显、读文件、回连日志、导出 zip 找 flag 提交；记录请求/响应/版本证据。

## 4. 复用边界（相似题怎么套）
- 可复用：指纹（产品+版本多证据）→知识库查版本/前置/PoC→最小请求验证→回连/读文件/导出→提取提交。
- 必须重读：地址/端口/协议、真实版本、认证状态、前置（workflow/上传/登录/浏览器/CSRF）、flag 路径与提交方式。
- 不适用/翻车：离线模型→ai-07；只有源码无服务→审计源码/构造 PoC，不盲打；版本被改→按端点行为/hash/错误页交叉匹配；需登录→看题面/知识库默认账号，不爆破；云 AI→读 `raw/ai/cloud/` 枚举/提权/后利用文档；防御题→「影响版本+修复+加固（认证/反代/最小权限/网络隔离/升级）」。

## 5. 常见坑
- 版本被改：多证据交叉（hash、行为）。
- PoC 依赖 classpath/JDK/模型/节点版本：先读知识库前置，不盲打。
- 回连地址须目标可达（题目给监听口）；不填外网。
- 代理/HTTPS 自签：`verify=False`、禁用代理或显式 `proxies`。
- SSRF 注意 URL 编码/重定向/DNS；云元数据是常见目标。
- CORS/CSRF 类需浏览器上下文（admin bot/受害者 cookie），先确认题目是否提供。
- 知识库文件名含中文/空格：`search_ai_cves` 只按文件名匹配；用产品名关键词或 `list_dir`+`read_file`。

## 6. 检索关键词（本仓库）
- `search_skill("AI 基础设施 CVE Ollama Langflow Gradio vLLM Dify 未授权")`
- `search_knowledge("Ollama 未授权 目录穿越")`、`search_knowledge("Langflow 未授权 RCE SSRF CORS")`、`search_knowledge("Label Studio 任意文件读取")`
- playbook `ai/05-ai-infra-cve`；知识 `raw/ai/`（各产品篇 + `cloud/` Azure/GCP）；工具 `ai_security.py::search_ai_cves`、`requests`/`curl`；靶场 `reference/AI-Security/`
