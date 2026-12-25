# AI 基础设施 CVE 排查

## 适用特征

- 目标是一个 AI 应用/服务：Ollama、Langflow、Gradio、vLLM、Dify、ComfyUI、Open WebUI、Label Studio、browser-use、OpenCode。
- 题目要求找未授权、目录穿越、反序列化、SSRF、RCE。
- 可能是 Web 指纹 + CVE 复现题。

## 前置检查

1. 确认目标地址/端口/协议（HTTP/HTTPS）。
2. 先做版本指纹，不要直接打通用 payload。
3. 查本地知识库：`search_knowledge("产品名 漏洞类型")` 或直接看 `src/assets/knowledge/raw/ai/`。
4. 只在授权靶场测试。

## 指纹采集

```bash
curl -i http://target:PORT/
curl -i http://target:PORT/api/version
curl -i http://target:PORT/docs
curl -i http://target:PORT/openapi.json
curl -i http://target:PORT/console
```

关注：
- `Server`/`X-Powered-By`/`Set-Cookie`/错误页/静态资源 hash。
- 前端 JS 里的版本号、API 路径。
- 默认端口：Ollama 11434、Langflow 7860、Gradio 7860、Open WebUI 8080、ComfyUI 8188、Dify 80/3000。

## 常见漏洞类型

| 产品 | 常见问题 |
|---|---|
| Ollama | 未授权 API、模型拉取/删除、目录穿越、文件存在性泄露 |
| Langflow | 未授权 RCE、CSV Agent RCE、SSRF、CORS 令牌劫持 |
| Gradio | 文件读取/SSRF/组件漏洞 |
| vLLM | 未授权/DoS/反序列化（按版本） |
| Dify | 未授权/SSRF/文件上传/插件 |
| ComfyUI | 自定义节点 RCE/文件读取 |
| Open WebUI | 未授权/文件读取/SSRF |
| Label Studio | 任意文件读取 |
| browser-use / OpenCode | pickle 反序列化/RCE |

## 排查流程

1. 指纹 → 版本。
2. `search_knowledge("产品 版本 漏洞")` / 看 `knowledge/raw/ai/`。
3. 找对应 CVE/通告与修复版本。
4. 用最小 PoC 验证（不破坏数据）。
5. 记录请求/响应/版本证据。

```python
import requests

base = "http://target:11434"
for path in ["/api/tags", "/api/version", "/api/ps"]:
    try:
        r = requests.get(base + path, timeout=10)
        print(path, r.status_code, r.text[:300])
    except Exception as e:
        print(path, "ERR", e)
```

## 预期输出

- 版本/产品确认；未授权接口返回数据；文件读取/命令执行证据。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 版本命中 CVE | 找 PoC/修复版本 |
| 未授权 API | 读模型/配置/文件；评估影响 |
| 目录穿越 | 读 `/etc/passwd`、配置、密钥 |
| SSRF | 探内网/云元数据 |
| 反序列化 | 用 CommonsBeanutils 等链（需授权） |
| 无版本 | 用默认路径/错误页/JS 推断 |

## 常见坑

- 默认端口不一定；先扫描题目给的网段/端口。
- 版本号可能被改；用多证据交叉确认。
- PoC 可能依赖 classpath/JDK/模型；不要盲打。
- 不要对生产服务做破坏性操作。

## 参考

- `src/assets/knowledge/raw/ai/`
- `reference/AI-Security/`（PwnzzAI/AIGoat/Agentic GOAT）
- `src/assets/skills/ai/SKILL.md`
