# 改动记录：RUNTIME_DIR 运行目录 + WebUI 比赛隔离

日期：2026-11-26
改动人：AI Agent（用户确认后执行）
备份：`src/backup_20261126_runtime/`（webui.py、agent.py、config.py、session.py、tools.py、coordinator.py、selftest.py 原样备份）

---

## 一、改动目标

1. 把日志、临时文件、flag、附件、归档从 `src/` 移到 `D:\RRC-runtime\<比赛>\`，项目目录保持干净。
2. WebUI 可选择/新建比赛；同一题多轮仍进同一题目录；归档仍复制 challenge/writeup/flag/logs/attachments。
3. `RUNTIME_DIR` 为空时完全保持旧行为，避免现有 16 道题/日志突然消失。
4. 所有路径以题目 id + 名称命名：`challenges/<id>_<name>/`，改名不移动目录（记录 `runtime_dir`）。
5. 标记已解、跨会话记忆、创建、上传、批量、赛马、归档、删除全部适配。

---

## 二、改动文件

| 文件 | 改动 |
|---|---|
| `src/agent/runtime.py` | **新增**：比赛目录/题目目录/logs/temp/state/flags/archive 路径计算；旧模式返回空 |
| `src/agent/config.py` | 新增 `runtime_dir`、`runtime_contest`，读 `RUNTIME_DIR`/`RUNTIME_CONTEST` |
| `src/agent/agent.py` | `Agent` 新增 `work_dir/log_dir/state_path` 参数；未显式传时按 `RUNTIME_DIR` 自动派生；`Session` 直接用 challenge logs 目录（不再多套一层题目名）；`_legacy_path` 支持显式 state 文件；`config.flag_file` 指向比赛 flags |
| `src/agent/coordinator.py` | `solve_many` 透传每题 `work_dir/log_dir/state_path`；`solve_one_racing` 新增 `agent_paths` |
| `src/webui.py` | 运行目录 helper、比赛 API/UI、题目目录、上传/删除/标记已解/批量/赛马/归档/flags/job 日志/启动自检全部适配；`RUNTIME_DIR` 为空时旧行为 |
| `src/selftest.py` | 修正停损测试：用 `_action_signature` 生成历史，不再手写旧签名（原测试期望过期） |

---

## 三、运行目录布局

```text
D:\RRC-runtime\<比赛>\
├── challenges.json
├── flags.txt
├── current_contest.txt          # 当前比赛（WebUI 选择持久化）
├── uploads\<题目id>\
├── challenges\<题目id>_<题目名>\
│   ├── logs\session_*.log
│   ├── temp_work\
│   ├── state.json
│   └── ...
├── archive\<题目id>_<题目名>\
│   ├── challenge.json
│   ├── writeup.md
│   ├── flag.txt
│   ├── state.json
│   ├── logs\
│   ├── temp_work\
│   └── attachments\
└── logs\jobs\<jobid>.log        # 批量/赛马的控制台日志
```

旧模式（`RUNTIME_DIR` 为空）完全不变：
`src/logs/`、`src/temp_work/`、`src/flags.txt`、`src/uploads/`、`src/archive/`。

---

## 四、WebUI 行为

- 左侧顶部新增「比赛」下拉 + 「新建」：
  - 列出 `RUNTIME_DIR` 下所有目录；
  - 切换比赛后重新加载题目/归档；
  - 有任务运行时禁止切换（409）。
- 新建题目：
  - `id = next_id()`（扫当前比赛 archive，防 ID 重用）；
  - 创建 `challenges/<id>_<name>/logs`、`temp_work`；
  - 记录 `runtime_dir`（相对比赛目录），改名不移动目录。
- 求解：
  - 日志/临时/state 都进该题目目录；
  - flag 写当前比赛 `flags.txt`；
  - 跨会话记忆读该题 `state.json`；
  - 批量/赛马透传同一组路径。
- 标记已解：仍写题目的 `status/solved_at`，不自动改 flag。
- 归档：
  - 目录 `archive/<id>_<name>/`；
  - 复制 challenge.json/writeup.md/flag.txt/state.json/logs/temp_work/attachments；
  - 从题目列表移除；删除 runtime 题目目录；
  - 正在求解的题拒绝归档。
- 删除题目：同时删除 uploads 和 runtime 题目目录。
- 旧模式：`/api/contests` 返回 `enabled=false`，前端显示「旧模式（src/）」。

---

## 五、如何启用

在 `src/.env` 加：

```ini
RUNTIME_DIR=D:\RRC-runtime
RUNTIME_CONTEST=2026复赛
```

重启 `python webui.py`。

- 首次启用不会自动搬 `src/challenges.json`/`uploads`/`logs`/`archive`；旧数据仍在旧模式。
- 需要迁移时，再单独做「导入旧数据」功能（未实现）。
- 不想用时把 `RUNTIME_DIR` 清空，立即回到旧行为。

---

## 六、审计结果

- ✅ `py_compile` 全部通过。
- ✅ `selftest.py` **全部通过**（含 webui JS node --check、求解流程 mock、AI/信创检索）。
- ✅ RUNTIME E2E：
  - 比赛列表/新建/切换；
  - 新建题目生成 `challenges/c1_题A/logs|temp_work`；
  - 上传附件到 runtime `uploads/c1/`；
  - 改名不移动目录；
  - 标记已解；
  - 切换 testB 不显示 testA 数据；
  - 切回 testA 数据仍在；
  - 归档生成 `archive/c1_题A改/`（challenge/writeup/flag/attachments），题目目录清理；
  - `src/challenges.json` 哈希未变。
- ✅ 旧模式 WebUI：`/api/contests enabled=false`，仍能读取 16 道旧题。
- ✅ Agent runtime 默认路径：日志/临时/state/flags 均在 `RUNTIME_DIR/<contest>/challenges/<name>/`。

---

## 七、回滚

1. 把 `src/backup_20261126_runtime/` 里的文件复制回 `src/` 对应位置：
   - `webui.py` → `src/webui.py`
   - `agent.py`、`config.py`、`session.py`、`tools.py`、`coordinator.py` → `src/agent/`
   - `selftest.py` → `src/selftest.py`
2. 删除 `src/agent/runtime.py`（可选，旧代码不引用）。
3. 清空 `.env` 的 `RUNTIME_DIR`/`RUNTIME_CONTEST`（如有）。
4. 重启 webui。

---

## 八、已知限制

- 旧数据不自动迁移；需要时做导入。
- 比赛切换要求无运行中任务。
- 归档目录名 `<id>_<name>` 与旧归档 `c1`/`name` 命名不同；旧归档仍可读。
- 批量目录模式（`--dir`）在 runtime 下按题目文件名建目录，没有题目 id。
- OpenAI/DeepSeek 真实求解未在本轮跑（省额度）；路径逻辑用 E2E + Agent 路径测试覆盖。
