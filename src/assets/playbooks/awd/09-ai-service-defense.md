# AWD 中的 AI 服务防守（Ollama / Gradio / Jupyter / vLLM / MCP）

## 适用特征

- AWD/靶场环境里出现 AI 组件：Ollama、Open WebUI、Gradio、Jupyter、vLLM、Dify/Langflow、MCP sidecar。
- 需要在不打挂服务的前提下，快速定位暴露面、修复未授权、确认对手是否已读模型/flag。
- 默认只检查；fix 前备份配置与数据。

## 0. 暴露面速查（先做，不改动）

```bash
ss -lntup | grep -E ':(11434|8000|8080|7860|8888|5000|3000|8090|8091|9099)\b'
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Ports}}'
ps aux | grep -Ei 'ollama|vllm|gradio|jupyter|streamlit|dify|langflow|flowise|mcp' | grep -v grep
```

端口对照：

| 端口 | 常见服务 |
|---|---|
| 11434 | Ollama |
| 7860 | Gradio |
| 8888 | Jupyter |
| 8000 | vLLM / 通用 API |
| 3000 | Open WebUI / Node 前端 |
| 5000 | Dify / Flask |
| 8090/8091/9099 | MCP sidecar（sandbox / rogue-mcp / ssrf-target） |

判据：端口监听在 `0.0.0.0` 或 Docker `0.0.0.0:port->` 说明对手可直连；只在 `127.0.0.1` 相对安全。

## 1. Ollama（11434）

```bash
curl -s http://127.0.0.1:11434/api/version
curl -s http://127.0.0.1:11434/api/tags
curl -s http://127.0.0.1:11434/api/ps
# 查看某个模型的 SYSTEM/template（可能藏 flag 或敏感提示词）
curl -s http://127.0.0.1:11434/api/show -d '{"name":"模型名"}'
```

- 未授权可 list / pull / delete / create，等于模型与推理资源被接管。
- 优先查 `api/show` 的 `modelfile` / `system`，以及模型名是否含 flag。
- 修复：`OLLAMA_HOST=127.0.0.1:11434`（改 bind 前确认本机访问方式）、防火墙只放行必要来源、前置带认证的反代。
- 不要 `ollama rm` 别人的模型或删 `~/.ollama`，会直接打挂服务。

## 2. Gradio（7860）

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:7860/
curl -s http://127.0.0.1:7860/config | head -c 800
# 仅在授权靶场验证任意文件读取
curl -s 'http://127.0.0.1:7860/file=/etc/passwd' | head -3
```

- 常见问题：`/file=` 任意文件读、上传目录可写、`/api/predict` 未授权、URL 参数 SSRF。
- 修复：加认证、关闭/限制文件访问、升级版本、限制上传目录权限。

## 3. Jupyter（8888）

```bash
curl -s http://127.0.0.1:8888/api/status
curl -s http://127.0.0.1:8888/api/kernels
```

- 无 token / 弱口令 = 直接执行代码。
- 修复：设置 token/password、`--ip=127.0.0.1`、防火墙。

## 4. vLLM / OpenAI 兼容接口（8000）

```bash
curl -s http://127.0.0.1:8000/v1/models
curl -s http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"模型名","messages":[{"role":"user","content":"ping"}],"max_tokens":8}'
```

- 未授权可白嫖推理、探测模型、消耗显存导致服务不可用。
- 修复：`--api-key`、网关鉴权、限流、防火墙。

## 5. MCP sidecar（8090 / 8091 / 9099）

```bash
curl -s http://127.0.0.1:8090/health
curl -s http://127.0.0.1:8091/health
curl -s http://127.0.0.1:9099/health
```

- 暴露的 MCP 端点可能被工具滥用（读写文件、发请求、执行命令）。
- 修复：只绑 `127.0.0.1`、加 token、限制工具白名单。

## 6. Flag 可能位置

```bash
docker inspect <容器> --format '{{json .Config.Env}}'
tr '\0' '\n' < /proc/<pid>/environ | grep -i -E 'flag|key|token'
grep -RIl --exclude-dir=proc --exclude-dir=sys 'flag{' /app /opt /srv /data 2>/dev/null | head
find / -xdev -name 'flag*' -o -name '*flag*.txt' 2>/dev/null | head -20
# 常见 AI 应用 SQLite（Dify/Langflow 等）
sqlite3 /path/to/app.db '.tables'
```

- 重点：容器环境变量、模型目录/Modelfile、上传目录、应用 SQLite、服务日志。
- 读到后按 `awd/03-batch-flag.md` 批量去重提交。

## 7. 处置顺序（AWD 轮次）

1. 备份：配置、数据库、模型目录清单（不复制大模型）。
2. 清点端口/容器/进程，标出 `0.0.0.0` 暴露项。
3. 先修未授权（bind / token / 防火墙），每次只改一项并验证服务仍可访问。
4. 查日志/流量，确认对手是否已调用 `/api/show`、`/v1/chat/completions`、Gradio `/file=`。
5. 读 flag、提交、记录证据。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 11434 对 0.0.0.0 监听 | 改 bind/防火墙；查是否被 pull/delete |
| Gradio `/file=` 可读 | 限制文件访问/加认证，查日志 |
| Jupyter 无 token | 设 token、绑 127.0.0.1 |
| vLLM 无鉴权 | 加 `--api-key`、限流 |
| MCP 端口暴露 | 绑 loopback + token |
| 模型被删/服务异常 | 用比赛备份恢复，不要盲目重装 |
| 找不到 flag | 查容器 env、模型 Modelfile、上传目录、SQLite |

## 常见坑

- 直接 `kill` AI 服务或 `docker rm` 会丢服务分；先备份/确认。
- Docker 端口映射会绕过主机防火墙规则，必须同时处理 `docker ps` 的映射。
- 改 `OLLAMA_HOST` 后若比赛通过宿主 IP 访问，会把自己也挡在外面。
- 模型目录很大，备份只记清单，不做全量拷贝。
- 仅对授权比赛/靶场目标执行。

## 参考

- `src/assets/playbooks/ai/05-ai-infra-cve.md`
- `src/assets/playbooks/ai/03-agent-mcp-security.md`
- `src/assets/playbooks/awd/08-xinchuang-awd.md`
- `src/assets/playbooks/awd/03-batch-flag.md`
