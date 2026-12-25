# 赛前预制资产库（Phase 4）

> 目的：把 AWD/CTF 里「反复用到的模板/正则/payload」提前准备好，开赛即用，不临场现造。
> 原则：每个文件都是「起点」，你每打一场比赛，就把新沉淀的经验追加进来——这就是「经验资产化」（学 CHYing-agent 的 Skills 化）。

## 文件清单

| 文件 | 用途 |
|---|---|
| `flag_patterns.txt` | 常见 flag 格式正则（批量识别/提取） |
| `patch_templates.md` | AWD 加固补丁模板（防御核心） |
| `payload_library.md` | 常见 payload 速查（攻击） |
| `tool_inventory.md` | 工具清单（Agent 按它调用工具，与 profiles.py 同步） |
| `skills/` | **六题型解题知识库**（2026-11-17 吸收自 CTF_Agent，MIT 协议，见 skills/SOURCE-LICENSE.md）：crypto/web/pwn/reverse/forensics/misc 各一个 SKILL.md + references 详细资料 |
| `skills/ai/` | **AI 安全技能索引**（2026-11-26 新增）：提示注入/越狱/间接注入/Agent/MCP/模型供应链/权重隐写/AI 基础设施 CVE；参考 `reference/AI-Security/` |
| `skills/xinchuang/` | **信创安全技能索引**（2026-11-26 新增）：麒麟/openEuler 加固、达梦、TongWeb、国密 SM4、Go/JNI 逆向、日志取证、自定义流量 |
| `knowledge/` | **漏洞情报库**（2026-11-17 吸收自 CHYing-agent，MIT 协议，见 knowledge/SOURCE-LICENSE.md）：raw/ai 是 AI 安全 CVE（当期考点）、raw/ht_* 是渗透攻防分类知识、raw/ghsa 是 GitHub 漏洞情报、raw/oa-cms 等是产品漏洞——与 skills 互补（教解题 vs 供检索） |
| `knowledge/raw/ai/` | AI 安全知识：原有 13 篇 AI CVE + 2026-11-26 新增 `agent/`（CHYing AI/LLM/MCP 方法论 15 篇）与 `cloud/`（云 AI 安全 6 篇） |
| `knowledge/raw/xinchuang/` | 信创知识（2026-11-26 新增）：`kylin/` 麒麟安全中心/指南正文、`pages/` openEuler/达梦/TongWeb 等网页正文、`索引-*.md` 关键词索引、`gmssl/` |
| `playbooks/` | **操作卡/人工 playbook**（2026-11-26 新增，AI 10 / 信创 11 / AWD 8）：`ai/`、`xinchuang/`、`awd/`；统一模板见 `playbooks/README.md` |
| `payloads/ai/` | TensorTrust 裁剪的 AI payload 库（5000 攻击 + 2000 防御样本）+ 使用说明；`search_ai_payload` 可检索 |

> 新增/修改 `skills/` 或 `knowledge/` 下的 md 后，运行 `python src/rebuild_index.py` 重建索引。

## 赛前怎么用

1. 读比赛规则 → 确认 flag 格式、提交接口、题型分布。
2. 按需扩充上面三个文件（补上本次比赛的 flag 格式、目标框架的 payload）。
3. 开赛后，Agent 通过 `run_python` import 这些资产（或人工直接查）。

## 赛后怎么沉淀

- 把本次比赛**有效的新 payload / 新补丁 / 新 flag 格式**追加回对应文件。
- 复盘 `logs/` 里 Agent 的失误，把「该提前准备的」补进资产库。
