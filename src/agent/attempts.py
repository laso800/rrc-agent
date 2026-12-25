"""Attempt 级复盘（L1 / T4）：每次 solve 结束落盘结构化复盘，重跑同题时注入。

设计依据：No.3/LEAD-工程T4-T5设计-2026-12-12.md
- 数据源：Session.steps（与 session_*.jsonl 同源）+ TaskState + solve() 结果
- 存储：<state_dir>/attempts/<题目 key>.attempts.jsonl（一行一次尝试，追加写）
- 注入：render_history() 渲染最近 1–2 条为 ≤600 字符短文本，
        由 Agent._inject_attempt_history() 在 solve 开始时追加为 user 消息
- 兜底：解析/写盘异常不阻断主流程（调用方 try/except；本模块内部也尽量自容错）
"""
from __future__ import annotations

import json
import os
import re
import time

from .session import _sanitize_name
from .state import challenge_fingerprint

SCHEMA = 1
_FLAG_RE = re.compile(r"[A-Za-z][A-Za-z0-9_\-]{1,30}\{[^{}\s]{2,120}\}")
_INVALID_JSON_HINTS = ("不是合法 JSON", "无法解析", "JSON 对象", "合法 JSON")
_ERROR_HINTS = ("error", "错误", "被 WAF 过滤", "command not found", "No such file")


def attempt_key(task_name, challenge: str) -> str:
    """题目稳定 key：优先 task_name（跨会话不丢），否则题面指纹。"""
    return _sanitize_name(task_name) if task_name else challenge_fingerprint(challenge)


def attempts_file(state_dir: str, key: str) -> str:
    """复盘文件路径：<state_dir>/attempts/<key>.attempts.jsonl。"""
    d = os.path.join(state_dir, "attempts")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, _sanitize_name(key) + ".attempts.jsonl")


def _entries(steps):
    out = []
    for e in steps or []:
        if isinstance(e, dict) and e.get("kind"):
            out.append(e)
    return out


def _truncate(s, n: int = 80) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _action_of(payload):
    if isinstance(payload, dict):
        return (str(payload.get("action", "") or ""),
                str(payload.get("input", "") or ""),
                str(payload.get("output", "") or ""))
    return "", "", str(payload or "")


def _lst(state, name):
    v = getattr(state, name, None) if state is not None else None
    return [str(x) for x in v] if isinstance(v, (list, tuple)) else []


def _classify(result, actions, error_count, invalid_json_count, thought):
    t = str(thought or "")
    if result.get("ok"):
        return "solved"
    if result.get("finished"):
        return "finished_no_flag"
    if result.get("timed_out"):
        return "timeout"
    if "停止" in t or "用户" in t:
        return "stopped"
    if any(x in t for x in ("LLM", "余额", "401", "402", "Key", "API")):
        return "llm_error"
    if invalid_json_count or any(h in t for h in _INVALID_JSON_HINTS):
        return "invalid_json"
    if actions:
        counts = {}
        for a in actions:
            counts[a] = counts.get(a, 0) + 1
        if counts and max(counts.values()) >= 3:
            return "stall_loop"
    return "no_flag"


def _next_actions(failure_class, error_count, invalid_json_count, flags_found,
                  facts, excluded):
    acts = []
    if failure_class == "invalid_json" or invalid_json_count:
        acts.append("下一轮只输出一个 JSON 对象（action/action_input/thought），不要代码块外文字或注释")
    if failure_class == "stall_loop":
        acts.append("同一动作已重复≥3 次：换工具或换参数（编码/路径/关键词），不要原样重试")
    if error_count:
        acts.append("遇 error 先用 search_cases/search_wp 查同类 WAF/权限过滤套路，再换编码或分块")
    if flags_found:
        acts.append("观察中已出现疑似 flag：先核对格式与题面否定提示，再 submit_flag")
    if facts:
        acts.append("沿已验证结论推进：" + _truncate(facts[-1], 60))
    if not acts:
        acts.append("先读题面拿线索，按「信息收集→验证→利用→提取」推进，15 分钟无进展换方向")
    return acts[:4]


def _avoid(excluded, actions):
    avoid = list(excluded[:5])
    if actions:
        counts = {}
        for a in actions:
            counts[a] = counts.get(a, 0) + 1
        for a, c in sorted(counts.items(), key=lambda kv: -kv[1])[:3]:
            if c >= 2:
                avoid.append("重复动作: " + _truncate(a, 60))
    return avoid[:6]


def build_review(task_name: str, challenge: str, result: dict, steps,
                 state=None, model: str = ""):
    """把一次 solve 的会话步骤 + 状态 + 结果汇总成结构化复盘 dict。"""
    entries = _entries(steps)
    actions, errors, flags = [], [], []
    invalid_json_count = 0
    model_steps = 0
    t0 = t1 = None
    finish_text = ""
    for e in entries:
        ts = e.get("ts")
        if isinstance(ts, (int, float)):
            t0 = ts if t0 is None else min(t0, ts)
            t1 = ts if t1 is None else max(t1, ts)
        kind = e.get("kind")
        payload = e.get("payload")
        if kind == "step":
            model_steps += 1
        elif kind == "observation":
            a, i, o = _action_of(payload)
            if a:
                actions.append(f"{a}:{_truncate(i, 100)}")
            text = (o or "").strip()
            low = text.lower()
            if low.startswith("error") or "返回 error" in low:
                errors.append(f"{a}:{_truncate(i, 60)}")
            if any(h in text for h in _INVALID_JSON_HINTS):
                invalid_json_count += 1
            for f in _FLAG_RE.findall(o or ""):
                if f not in flags:
                    flags.append(f)
        elif kind == "finish":
            finish_text = str(payload or "")

    thought = str(result.get("thought", "") or finish_text)
    failure_class = _classify(result, actions, len(errors),
                              invalid_json_count, thought)
    facts = _lst(state, "facts")
    tried = _lst(state, "tried")
    excluded = _lst(state, "excluded")
    duration = round((t1 - t0), 1) if (t0 is not None and t1 is not None) else None
    review = {
        "schema": SCHEMA,
        "ts": time.time(),
        "time_str": time.strftime("%Y-%m-%d %H:%M:%S"),
        "task": task_name,
        "model": model,
        "ok": bool(result.get("ok")),
        "steps": int(result.get("steps") or model_steps or 0),
        "model_steps": model_steps,
        "obs_count": int(len(actions)),
        "duration_s": duration,
        "failure_class": failure_class,
        "thought": _truncate(thought, 200),
        "actions": actions[-20:],
        "error_count": len(errors),
        "errors": errors[-5:],
        "invalid_json_count": invalid_json_count,
        "flags_found": flags[:5],
        "findings": facts[-5:] or [str(x) for x in _lst(state, "findings")][-5:],
        "tried": tried[-10:],
        "excluded": excluded[:6],
        "next_actions": _next_actions(failure_class, len(errors),
                                      invalid_json_count, flags, facts, excluded),
        "avoid": _avoid(excluded, actions),
    }
    return review


def _count_lines(path: str) -> int:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


def count_reviews(path: str) -> int:
    """该题已落盘的复盘条数（webui「再试一次」按钮/接口用；文件不存在返回 0）。"""
    return _count_lines(path)


def save_review(path: str, review: dict) -> dict:
    """追加写一次复盘；自动补 attempt 序号。返回写入的 review。"""
    review = dict(review)
    review.setdefault("attempt", _count_lines(path) + 1)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(review, ensure_ascii=False, default=str) + "\n")
    return review


def load_reviews(path: str, limit: int = 2):
    """读最近 limit 条复盘（从尾部读，坏行跳过）。"""
    if not os.path.exists(path):
        return []
    lines = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            lines = [ln for ln in f if ln.strip()]
    except OSError:
        return []
    out = []
    for ln in lines[-max(1, limit):]:
        try:
            out.append(json.loads(ln))
        except (ValueError, TypeError):
            continue
    return out


def render_history(reviews, max_chars: int = 600) -> str:
    """把最近 1–2 条复盘渲染成注入用短文本（≤max_chars）。"""
    if not reviews:
        return ""
    lines = ["[历史尝试复盘] 同一道题之前跑过，参考结论避免重复，不要照抄旧命令："]
    for r in reviews[-2:]:
        cls = r.get("failure_class", "?")
        cls_cn = {"solved": "已解出", "finished_no_flag": "结束未解出",
                  "stopped": "被停止", "llm_error": "LLM 故障",
                  "invalid_json": "JSON 解析失败", "stall_loop": "原地打转",
                  "no_flag": "未拿 flag", "timeout": "超时暂停",
                  "wrong_flag": "提交错flag"}.get(cls, cls)
        dur = r.get("duration_s")
        head = (f"· 尝试#{r.get('attempt', '?')} {str(r.get('time_str', ''))[5:16]} "
                f"{cls_cn} {r.get('steps', 0)}步"
                + (f" {dur:.0f}s" if isinstance(dur, (int, float)) else ""))
        lines.append(head)
        if r.get("actions"):
            lines.append("  已试: " + "；".join(_truncate(a, 60) for a in r["actions"][-4:]))
        if r.get("error_count"):
            lines.append("  报错: " + "；".join(_truncate(e, 60) for e in r.get("errors", [])[:2]))
        if r.get("next_actions"):
            lines.append("  下次优先: " + "；".join(_truncate(x, 80) for x in r["next_actions"][:2]))
        if r.get("avoid"):
            lines.append("  禁止重复: " + "；".join(_truncate(x, 60) for x in r["avoid"][:2]))
    text = "\n".join(lines)
    if len(text) > max_chars:
        text = text[: max_chars - 1] + "…"
    return text


if __name__ == "__main__":  # 手动调试入口
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else ""
    for rv in load_reviews(path, limit=5):
        print(render_history([rv]))
        print("---")
