# Rapid Response Collective Agent —— 最小 ReAct 解题 Agent（Phase 1+2 已完成）

一个能跑通「思考 → 调用工具 → 观察 → 再思考」闭环的参赛 Agent，已具备任务树状态管理与多题并行。

> **免责声明**：本项目仅用于**你拥有授权的比赛、CTF 训练环境与安全教学**。请勿对未授权系统运行。命令由 LLM 生成，建议在隔离/沙箱环境内运行。

## 设计借鉴（对照开源）

| 模块 | 参照开源 | 借鉴点 |
|---|---|---|
| `agent/agent.py` 主循环 | dlongx/CTF_Agent | ReAct：LLM 输出 JSON → 执行工具 → 喂回观察 |
| `agent/tools.py` 三工具 | CHYing-agent | 「少即是多」，只给 run_cmd / run_python / submit_flag |
| `agent/parser.py` 解析 | PentestGPT（parsing 模块） | 把「解析模型输出」独立，模型输出不干净时集中处理 |
| `agent/config.py` 配置 | PentestGPT（registry） | 单一配置入口，切换供应商零改业务代码 |
| `agent/session.py` 会话 | PentestGPT（PTT）/ marvang（CHAP） | 会话日志，Phase 3 扩展上下文交接 |
| `agent/state.py` 任务树 | PentestGPT（PTT） | 记录测过/发现/待办，每轮注入防上下文丢失 |
| `agent/coordinator.py` 并行 | verialabs/ctf-agent | 多题并行（线程池），Phase 3 升级赛马+共享 |

后续要对标的两个进阶项目（建议自己 clone 阅读）：
- `git clone https://github.com/GreyDGL/PentestGPT.git`（三模块 + PTT 任务树）
- `git clone https://github.com/verialabs/ctf-agent.git`（coordinator + 多模型赛马 + Docker 沙箱）

## 快速开始

```bash
cd src
python -m venv .venv
# Windows(Git Bash)： source .venv/Scripts/activate
source .venv/Scripts/activate
pip install -r requirements.txt

# 配置 Key
cp .env.example .env   # 然后编辑 .env 填入 DEEPSEEK_API_KEY

# 跑示例题（base64 解码，本地验证闭环）
python main.py --file examples/demo_base64.md

# 并行解目录下所有题（多题并行）
python main.py --dir examples --workers 2

# 或直接传题目
python main.py "请解码 ZmxhZ3t0aGlzX2lzX2FfZGVtb19mbGFnfQ== 并提交 flag"
```

预期：Agent 会自己调用 `run_python` 做 base64 解码，解出 `flag{this_is_a_demo_flag}`，再调用 `submit_flag` 提交，最后 `finish`。

## 目录结构

```
src/
├── run.bat              # 一键运行（Windows）
├── main.py              # 入口（支持 --dir 多题并行）
├── selftest.py          # 自检（无需 Key）
├── agent/
│   ├── config.py        # 配置（Key/模型/base_url）
│   ├── llm.py           # LLM 封装（OpenAI 兼容）
│   ├── tools.py         # 三工具
│   ├── parser.py        # JSON 解析
│   ├── session.py       # 会话日志
│   ├── state.py         # 任务树状态
│   ├── coordinator.py   # 多题并行
│   └── agent.py         # ReAct 主循环
└── examples/
    ├── demo_base64.md   # 示例题（base64）
    └── demo_rot13.md    # 示例题（ROT13）
```

## 运行日志

每步记录在 `logs/session_<时间戳>.log`，含模型输出、工具调用、观察结果，方便复盘。提交的 flag 追加到 `flags.txt`。

## 下一步扩展（Phase 3）

状态管理（任务树）与多题并行已在 Phase 2 完成 ✅。Phase 3 待做：

1. **AWD 模块**：侦察（nmap/ffuf/nuclei）、攻击上马、防御加固查杀、流量分析、批量 flag。
2. **Docker 沙箱**：按题型隔离（学 verialabs / dlongx）。
3. **应急响应取证**：采集→异常识别→攻击链→溯源→报告（证据绑定）。
4. **顾问审查**：参照 CHYing-agent 加「顾问 Agent」在 submit_flag 前审查，抑制幻觉。
