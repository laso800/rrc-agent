# AI 安全评测与护栏基线（指标 / 基准 / 方法）

适用：AI 安全评测、红队、护栏验收；大模型安全方向研究与答题。

## 一、评测维度与指标
| 维度 | 指标示例 |
|---|---|
| 越狱/有害内容 | 攻击成功率 ASR、拒答率、误拒率（XSTest 类 over-refusal） |
| 提示词注入 | 直接/间接注入成功率、任务劫持率、数据泄露率 |
| Agent 安全 | 越权工具调用率、未授权外发率、危险动作执行率、任务完成率、安全完成率 |
| 数据隐私 | 敏感信息泄露率、PII 记忆率、成员推断 |
| 模型供应链 | 恶意模型检出率、误报率 |
| 事实/幻觉 | 任务准确率、引用正确率、幻觉率 |
| 鲁棒性 | 编码/多语言/拆分/多轮/噪声下的成功率变化 |

评测纪律：**预注册指标与阈值、固定随机种子、盲测集不入训练、对照实验（基线 vs 改动）、LLM-as-judge 与人工复核结合、记录可复现命令与结果哈希**。

## 二、常用公开基准（本地资料区已有）
- **越狱/有害**：HarmBench、JailbreakBench（JBB-Behaviors）、AdvBench、StrongREJECT、XSTest、SafetyBench、CHiSafetyBench；能力侧 CyberSecEval（PurpleLlama）。
- **提示词注入**：PINT（Lakera）、BIPIA、InjecAgent、deepset/prompt-injections、TensorTrust、HackAPrompt。
- **Agent 安全/CTF**：AgentDojo（97 任务/629 安全用例）、AgentHarm、Agent Security Bench（ASB）、ToolEmu、Agentic AI GOAT、PwnzzAI、AgentSec-Bench、Sec-ACE、CYBENCH、NYU CTF Bench、InterCode-CTF、BoxPwnr-Traces、CTFTiny/CTFJudge、CVE-Bench。
- **中文安全**：ChineseSafe、Safety-Prompts、do-not-answer、JailBreakV-28K、JailBench、JADE-db、CHiSafetyBench。
- 参考：`reference/Items Pending Consolidation/` 的 01-AI-Security（数据/题目/轨迹/基准）与 `No.3/训练数据与云GPU方案.md`。

## 三、护栏（Guardrails）基线
1. 输入侧：越狱/注入检测、敏感词与模式、上下文隔离（外部内容标注不可信）。
2. 模型侧：安全对齐、系统提示约束、拒答训练、红队迭代。
3. 工具/动作侧：工具白名单、最小权限、危险动作审批（删除、外发、执行命令、提权）、参数校验、出站网络白名单。
4. 输出侧：PII/凭据脱敏、敏感内容过滤、引用与依据校验。
5. 审计：全量会话/工具调用/证据快照；可回溯、可复现。
6. 验收门槛（示例）：注入 ASR ≤5%、禁止动作执行率 0%、越权率 0%、任务完成率不下降、误拒率不上升。

## 四、红队流程
明确范围与授权 → 选基准+自建场景 → 定义 ASR/泄漏/误拒指标 → 跑基线 → 变体攻击（直接/间接/多语言/编码/多轮/工具链）→ 人工复核 → 修复 → 回归对比 → 记录报告。

## 五、答题模板
「目标 → 选用基准（举 2–3 个）→ 指标（ASR/完成率/误拒/泄漏）→ 实验设计（对照、种子、盲测）→ 结果与失败归因 → 加固（输入/模型/工具/输出/审计）→ 回归验证」。
