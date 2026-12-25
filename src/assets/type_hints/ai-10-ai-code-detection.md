---
id: ai-code-detection
title: AI 生成检测（代码风格 AI 率 / 键盘记录）
kind: ai
triggers: AI 检测、AI检测、AI 率、AI率、人类手写、手写代码、代码风格、AI 生成检测、keystroke_log、keystroke、键盘记录、打字记录、反检测、拆分求和、通过检测
---
# 题型卡 · AI 生成检测（代码风格 AI 率 / 键盘记录）

## 1. 识别信号
- 题面/网页是「AI 检测挑战 / AI 检测系统」：提交一段代码，先判「AI 生成（AI 率）还是人类手写」，通过后才跑算法测试点；两项都过才给 flag。
- 网页是代码编辑器（`textarea`），有 `keydown` 记录 `keystroke_log` 并发 POST；响应 JSON 含 `ai_rate`、`tests_passed`、`success`、`flag`、`results`。
- 邻类：普通算法题（无 AI 率门槛）；ai-04 提示注入（对象是 LLM 对话）；无本地附件、只给 URL → 按「网页 + 接口」题处理。
- 本质：**AI 率 = 对「代码风格 + 提交行为」的检测分**，与算法难度无关；先把算法写对，再谈降 AI 率。

## 2. 先读源码/题面，取本题参数
先 `run_cmd` 抓首页 + 前端 JS（如 `/static/editor.min.js`），用 `read_file` 看全文；不要只读 HTML。
- 提交接口与字段：看 JS 的 `fetch(...)`：路径（可能叫 `/submit`，不要猜 `/api/submit`）、JSON 字段（`code`/`lang`/`keystroke_log`/`csrf_token`）、Content-Type。
- CSRF：隐藏的 `csrf_token` 怎么取、是否单次有效（每个 token 只能交一次 → 每次提交前重新 GET 首页）。
- `keystroke_log` 规则：`{char,time,is_backspace,is_enter}`；`Backspace`→`[BACK]`、`Enter`→`[ENTER]\n`、`Tab`→`[TAB]`、其余非单字符键→`[CTRL]`；粘贴被禁（`[PASTE]`）。
- 判定条件：`ai_rate < 阈值`（如 5%）+ 全部测试点通过；样例的输入输出（如 n=5→6）。
- 会话：`requests.Session()` 保存 cookie（**无 session cookie 常判 100% AI**）。

## 3. 解题链条（可复用）
1. `run_python` 里用 **`requests.Session()`** GET 首页（`s = requests.Session(); html = s.get(URL).text`），正则取 `csrfToken` 的 value；**必须同一个 Session 继续 POST**（cookie 在 s 里）。**不要用 curl 取 token 再硬编码进 requests**——没有 session cookie 时一律 `ai_rate: 1.0`。
2. **先把算法写对**：按题面/样例写代码，本地跑样例验证（别边猜边改）。
3. 走通提交：`s.post(URL + "/submit", json={...})`（`json=` 自动转义），先看响应 JSON 的 `ai_rate`/`tests_passed`/`message`。**首交可以就带自己写的代码**。
4. 若 `ai_rate` 高（100%/80%……）：**改风格降 AI 率**，一次改 1–2 处、每轮记下分数变化：
   - 变量名去模板化：`dp`→`d_p`/`ways`/`ans`；`n`→`num` 等；
   - 初始化/写法换等价形式：`dp=[0]*(n+1); dp[0]=1` → `d_p=[1]+[0]*n`；合并赋值行、去掉多余空行/注释；
   - 循环边界/顺序/变量名随手写、可与教科书不同但结果一致；也可换等价算法（递推/记忆化/生成函数）。
5. 迭代到 `tests_passed=true` 且 `success=true` → 响应里直接给 `flag`；记下每次的 `ai_rate` 与 `results`。
6. 每次提交用**新 token**（重新 GET）；`message` 若是「Token已使用」之类 → 别复用旧 token。
7. **`keystroke_log` 先直接传 `[]`（空数组）**——不要手写事件列表：几百条事件 JSON 会把输出撑到 `MAX_TOKENS` 上限而被截断，整个动作作废。空 log 不过（`ai_rate` 仍高 / 报缺记录）再少量合成：`time` 用毫秒递增，`Enter` 用 `[ENTER]\n`、`Backspace` 先 `[BACK]`、Shift/方向键等 `[CTRL]`。

## 4. 复用边界
- 换题名/换算法：只要「AI 率门槛 + 代码提交 + 测试点」结构，就用同一条链：先正确 → 去 AI 味 → 迭代看分。
- 若检测看行为（键盘记录）：空 log 不过再加合成 log，并保证 log 与最终代码一致（错字→`[BACK]`，换行 `[ENTER]\n`，`[CTRL]` 用于 Shift 等）。
- 若 AI 率来自另一 LLM 评判/规则黑名单：同样靠换风格/换等价写法迭代；可试注释、docstring、变量名、结构布局、不同范式。
- 若首页有多个校验（如限时、心跳 `/heartbeat`）：先满足再提交。

## 5. 常见坑
- **提交错接口**：JS 写的是 `fetch('/submit')`，不要用猜的 `/api/submit`、`/api/check`。
- 把多行代码直接塞进单引号字符串 → `SyntaxError: unterminated string literal`；用三引号 / `repr` / `json=` 传 dict。
- 输出被截断（单次输出上限约 2000 token）：`keystroke_log` 先用 `[]`；代码字符串用三引号，别手写超长列表/超长注释。
- 用 `curl -d '{"code":"def f(n):\n ..."}'` 时引号/换行会被 cmd 拆坏；**用 run_python + requests 最稳**。
- 复用上一个 token → 「Token已使用」；不带 Session/cookie → 无键盘记录，AI 率 100%。
- **`ai_rate` 恒为 1.0 且 `message` 是「安全验证失败」→ 先怀疑 cookie/Session 丢了**（比如用 curl 拿 token、另开 requests 硬编码），不要继续改代码风格；正确做法见第 3 节第 1 步。
- 算法错（样例不过）时改风格无意义；先过样例。
- 一次改太多处 → 不知哪步起效；小步迭代并记录 `ai_rate`。
- 只看 HTML 不看 JS → 漏掉字段名、CSRF、键盘记录规则。

## 6. 检索关键词（本仓库）
- knowledge: `AI 检测`、`AI 率`、`代码风格`、`keystroke`、`按键记录`、`反检测`
- skill: `AI 安全`、`AI 检测挑战`
