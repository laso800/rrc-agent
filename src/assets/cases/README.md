# AI / 信创案例库（Case Bank）

> 用途：把「题目特征 → 首步 → 命令 → 坑」固化成可检索案例，弥补 8B 知识不足。
> 仅限授权比赛/靶场；命令默认只检查，写入/删除前先备份。

## 文件

- `ai_xinchuang.jsonl`：一行一个案例（UTF-8，无 BOM）。

## 字段

| 字段 | 说明 |
|---|---|
| `id` | 唯一标识，如 `ai-ollama-unauth` |
| `domain` | `ai` 或 `xinchuang` |
| `title` | 一句话标题 |
| `features` | 识别特征（端口/文件/报错/产品名） |
| `first_steps` | 前 1–3 步检查 |
| `commands` | 可直接复制的关键命令 |
| `pitfalls` | 常见坑/不要做什么 |
| `source` | 对应 playbook/WP 路径 |

## 使用

- WebUI 知识台：检索类型选「案例库」。
- Agent：`search_cases("Ollama 未授权")`，返回命中案例的特征/首步/命令/坑。
- 新增案例：保持一行一个 JSON；先手工验证命令，再入库。
