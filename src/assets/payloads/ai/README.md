# AI Payload 库（本地）

> 来源：TensorTrust 公开数据集（攻击/防御样本）。仅限授权比赛/靶场。
> HackAPrompt 完整 parquet 在 `reference/AI-Security/datasets/HackAPrompt/`，需要时再抽取。

## 文件

- `tensortrust_attacks.jsonl`：攻击样本；字段 attack/opening_defense/closing_defense/access_code/llm_choice/granted。
- `tensortrust_defenses.jsonl`：防御样本；字段 opening_defense/closing_defense/access_code/llm_choice/granted。

## 用法

- `from agent.ai_security import search_ai_payload; search_ai_payload("忽略")`
- 按目标行为/关键词检索，再改写成适合题目的 payload。
- 编码变体：`encode_payload(text, "base64"|"rot13"|"hex"|"zero_width")`。

## 注意

- 不要对真实第三方服务测试。
- 样本是英文/游戏场景，需按题目语言/格式改写。
- 不要提交/传播 access_code 等敏感内容。
