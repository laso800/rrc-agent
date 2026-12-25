# 改动记录：action 别名归一化（2026-12-06）

## 背景

微调后的 8B 会输出不存在的工具名（如 `run_command` / `shell`），导致 Agent 空转。
在推理侧加最小修复，不能只靠训练。

## 改动

- `src/agent/agent.py`：执行 action 前做别名归一化，
  `run_command/shell/bash/exec/command/...` → `run_cmd`，
  `python` → `run_python`，
  `search/skill/wp/case/submit/flag` → 对应检索/提交工具。
- `src/agent/profiles.py`：prompt 明确 action 只能是
  `run_cmd/run_python/search_knowledge/search_skill/search_wp/search_cases/submit_flag/finish`。

## 验证

- `py_compile` 通过。
- `src/selftest.py` 全部通过。
- 未改工具实现，未知工具仍返回“未知工具”观察，不会崩溃。

## 回滚

```powershell
Copy-Item "src\backup_20261206_actions\agent.py" "src\agent\agent.py" -Force
Copy-Item "src\backup_20261206_actions\profiles.py" "src\agent\profiles.py" -Force
```

## 注意

- 重启 WebUI/Agent 后生效。
- 这只能修别名；模型仍可能幻觉参数，后续还需 JSON schema 校验与 flag 可信度检查。
