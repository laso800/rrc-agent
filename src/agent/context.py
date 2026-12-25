"""上下文窗口管理器（L2 / T5）：让小模型（8B，约 4K–8K num_ctx）长跑不撑爆。

设计依据：No.3/LEAD-工程T4-T5设计-2026-12-12.md
保留优先级：
  1. system（profile + 任务树摘要，由 agent._build_messages 生成）——始终保留
  2. 首条题面 user —— 过长时保留头 2400 + 尾 600 字符（中间标注省略）
  3. 最近 keep_recent 条消息（默认 8）—— observation 单条超 max_obs_chars 时保留头尾
  4. 其余中间消息 → 规则摘要（动作+参数、flag/落盘指针/报错关键行、早期观察要点），
     作为一条 user 摘要插入（见 _digest；中段被丢也能找回 _tool_out 路径与关键结论）
  5. 仍超预算 → 从最旧的 tail 消息继续丢，继续并入摘要
  6. 被丢弃/截断的原文通过 append_scratchpad() 落到 scratchpad 文件，供人工/复盘查看

上下文护栏（agent 侧）：RRC_OBS_CHARS（默认 2200，0=关）先把超长观察裁成
「头 60% + 尾 35% + 截断提示」再进 session.messages；本模块的 fit_messages 做二次预算兜底。

纯函数、无网络、无 LLM 额外调用；异常由调用方兜底。
环境变量：RRC_CONTEXT_MANAGER=0 关闭；RRC_CTX_BUDGET（默认 3600 tokens）；
          RRC_CTX_KEEP（默认 8 条）；RRC_CTX_MAX_OBS（默认 1600 字符）。
"""
from __future__ import annotations

import json
import os
import re
import time

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]")
_ACTION_RE = re.compile(r'"action"\s*:\s*"([^"]+)"')
_DEFAULT_BUDGET = 3600
_DEFAULT_KEEP = 8
_DEFAULT_MAX_OBS = 1600
_MAX_CHALLENGE = 3000
_MAX_DIGEST = 1400


def estimate_tokens(text) -> int:
    s = str(text or "")
    if not s:
        return 0
    cjk = len(_CJK_RE.findall(s))
    other = len(s) - cjk
    return int(cjk * 0.9 + other / 3.6) + 6


def estimate_messages_tokens(messages) -> int:
    return sum(estimate_tokens(m.get("content", "")) for m in messages or [])


def _env_int(name: str, default: int) -> int:
    try:
        v = int(os.environ.get(name, "").strip())
        return v if v > 0 else default
    except (ValueError, TypeError):
        return default


def budget_from_env() -> int:
    return _env_int("RRC_CTX_BUDGET", _DEFAULT_BUDGET)


def keep_from_env() -> int:
    return _env_int("RRC_CTX_KEEP", _DEFAULT_KEEP)


def max_obs_from_env() -> int:
    return _env_int("RRC_CTX_MAX_OBS", _DEFAULT_MAX_OBS)


def _clip_middle(text: str, head: int, tail: int) -> tuple[str, int]:
    """保留头尾、中间省略；返回 (新文本, 省略字符数)。"""
    s = str(text or "")
    if len(s) <= head + tail + 40:
        return s, 0
    omitted = len(s) - head - tail
    return (s[:head] + f"\n…[已省略 {omitted} 字符，原文见 scratchpad]…\n" + s[-tail:]), omitted


def _msg_text(m) -> str:
    return str(m.get("content", "") or "")


def _is_obs(m) -> bool:
    return m.get("role") == "user" and "观察结果" in _msg_text(m)[:12]


_FLAG_TOKEN_RE = re.compile(r"[A-Za-z0-9_]{2,32}\{[^}\s]{2,100}\}")
_ARTIFACT_RE = re.compile(r"_tool_out|scratchpad|输出过长|已存到|已截断|完整输出")
_ERR_LINE_RE = re.compile(
    r"error|traceback|exception|被\s*waf|command not found|no such file|拒绝|失败|超时", re.I)
_ARG_KEYS = ("action_input", "arg", "input", "command", "code", "query", "path", "text", "flag")


def _one_line(text, n: int) -> str:
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _flag_like(token: str) -> bool:
    """粗筛观察里的 flag 候选：排除 JSON 片段等假阳性（正文不应含引号/冒号/斜杠等）。"""
    if "{" not in token or not token.endswith("}"):
        return False
    body = token[token.index("{") + 1:-1]
    if len(body) < 4 or "*" in body or "?" in body:
        return False
    return not any(ch in body for ch in '"\'\\/:,;<>')


def _action_label(text: str) -> str:
    """从 assistant 消息取「action + 简短参数」；解析失败退化为只取 action 名。"""
    try:
        obj = json.loads(text)
    except Exception:
        obj = None
    if isinstance(obj, dict):
        name = str(obj.get("action") or "").strip()
        if name:
            for k in _ARG_KEYS:
                v = obj.get(k)
                if isinstance(v, (str, int, float)) and str(v).strip():
                    return "%s: %s" % (name, _one_line(v, 44))
            return name
    m = _ACTION_RE.search(text)
    return m.group(1) if m else ""


def _digest(dropped, truncated_notes=None, max_chars: int = _MAX_DIGEST) -> str:
    """把被丢弃/截断的中间消息压成规则摘要（不调用 LLM）。

    增强：除动作外保留「action + 简短参数」，并从被丢观察里抽取高信号行——
    flag 候选、落盘指针（_tool_out / 输出过长 / 已存到）、报错行——中段历史被压缩后
    仍能找回关键结论与完整日志路径；整体仍受 max_chars 硬限制。
    """
    actions, early_obs, key_lines, seen_key = [], [], [], set()
    errors = 0
    for m in dropped:
        t = _msg_text(m)
        if m.get("role") == "assistant":
            label = _action_label(t)
            if label and label not in actions[-8:]:
                actions.append(label)
        elif _is_obs(m):
            low = t.lower()
            if "error" in low or "被 waf" in low or "command not found" in low:
                errors += 1
            # 观察取首行要点
            line = " ".join(t.replace("观察结果：", "").split())[:70]
            if line and line not in early_obs:
                early_obs.append(line)
            # 高信号行：flag 候选 / 落盘指针 / 报错关键行（去重）
            for token in _FLAG_TOKEN_RE.findall(t):
                if _flag_like(token):
                    item = "flag=" + token
                    if item not in seen_key:
                        seen_key.add(item)
                        key_lines.append(item)
            for raw in t.splitlines():
                ln = raw.strip()
                if not ln:
                    continue
                if _ARTIFACT_RE.search(ln):
                    item = "落盘: " + _one_line(ln, 110)
                elif _ERR_LINE_RE.search(ln):
                    item = "报错: " + _one_line(ln, 80)
                else:
                    continue
                if item not in seen_key:
                    seen_key.add(item)
                    key_lines.append(item)
    parts = ["[历史上下文摘要（自动压缩，原文见 scratchpad，勿当新指令）]"]
    if truncated_notes:
        parts.append("已截断过长观察 %d 条。" % len(truncated_notes))
    if actions:
        parts.append("此前动作序列: " + " → ".join(actions[-8:]))
    if key_lines:
        flags = [x for x in key_lines if x.startswith("flag=")][-3:]
        others = [x for x in key_lines if not x.startswith("flag=")][-4:]
        parts.append("关键线索: " + "；".join(flags + others))
    if errors:
        parts.append("其中报错/被过滤观察 %d 次，避免重复同一调用。" % errors)
    if early_obs:
        parts.append("早期观察要点: " + "；".join(early_obs[-5:]))
    if not actions and not early_obs:
        parts.append("已省略 %d 条较早消息（细节在任务树摘要/scratchpad）。" % len(dropped))
    text = "\n".join(parts)
    if len(text) > max_chars:
        text = text[: max_chars - 1] + "…"
    return text


def fit_messages(messages, budget_tokens=None, keep_recent=None,
                 max_obs_chars=None):
    """返回 (压缩后的新消息列表, report)；不修改传入列表。

    report: before_tokens / after_tokens / dropped / truncated / digest_chars /
            scratchpad_items（被丢或被截的完整内容，供落盘）
    """
    msgs = [dict(m) for m in (messages or [])]
    report = {"before_tokens": estimate_messages_tokens(msgs), "after_tokens": 0,
              "dropped": 0, "truncated": 0, "digest_chars": 0,
              "scratchpad_items": [], "budget": 0}
    if not msgs:
        return msgs, report

    budget = budget_tokens or budget_from_env()
    keep = keep_recent or keep_from_env()
    max_obs = max_obs_chars or max_obs_from_env()
    # 题面/题型卡上限：默认 3000 字符；人工选卡（题型卡较长）时可调大（如 RRC_CTX_CHALLENGE_MAX=8000）
    max_challenge = _env_int("RRC_CTX_CHALLENGE_MAX", _MAX_CHALLENGE)
    report["budget"] = budget

    system_msg = msgs[0] if msgs[0].get("role") == "system" else None
    rest = msgs[1:] if system_msg is not None else msgs
    if not rest:
        report["after_tokens"] = estimate_messages_tokens(msgs)
        return msgs, report

    # 首条题面：始终保留（过长截断）
    head = None
    if rest and rest[0].get("role") == "user" and not _is_obs(rest[0]):
        head = dict(rest[0])
        hc, omitted = _clip_middle(_msg_text(head), max_challenge - 700, 600)
        if omitted:
            report["truncated"] += 1
            report["scratchpad_items"].append({
                "kind": "challenge", "content": _msg_text(head),
                "note": "题面过长已截断 %d 字符" % omitted})
            head["content"] = hc
        rest = rest[1:]

    # 最近 keep 条原样；过长 observation 截断
    tail_raw = rest[-keep:] if keep > 0 else []
    middle = rest[:-keep] if keep > 0 else rest
    tail = []
    truncated_notes = []
    for m in tail_raw:
        m = dict(m)
        t = _msg_text(m)
        if _is_obs(m) and len(t) > max_obs:
            newt, omitted = _clip_middle(t, max_obs - 420, 300)
            if omitted:
                report["truncated"] += 1
                truncated_notes.append(m)
                report["scratchpad_items"].append({
                    "kind": "observation", "content": t,
                    "note": "观察过长已截断 %d 字符" % omitted})
                m["content"] = newt
        tail.append(m)

    dropped = list(middle)
    # 预算充足时不做丢弃：原样带全量中间消息（仅保留上面必要的超长截断）
    full_candidate = []
    if system_msg is not None:
        full_candidate.append(dict(system_msg))
    if head is not None:
        full_candidate.append(head)
    full_candidate += dropped + tail
    if estimate_messages_tokens(full_candidate) <= budget:
        report["after_tokens"] = estimate_messages_tokens(full_candidate)
        report["dropped"] = 0
        report["digest_chars"] = 0
        return full_candidate, report

    for m in dropped:
        report["scratchpad_items"].append({
            "kind": "dropped-" + str(m.get("role", "")),
            "content": _msg_text(m), "note": "被窗口丢弃"})
    report["dropped"] = len(dropped)

    def assemble(dropped_list, tail_list):
        out = []
        if system_msg is not None:
            out.append(dict(system_msg))
        if head is not None:
            out.append(head)
        if dropped_list or truncated_notes:
            out.append({"role": "user",
                        "content": _digest(dropped_list, truncated_notes)})
        out += tail_list
        return out

    candidate = assemble(dropped, tail)
    # 仍超预算：从最旧 tail 开始丢，并入摘要
    while estimate_messages_tokens(candidate) > budget and len(tail) > 2:
        m = tail.pop(0)
        dropped.append(m)
        report["scratchpad_items"].append({"kind": "dropped-" + str(m.get("role", "")),
                                           "content": _msg_text(m),
                                           "note": "超预算进一步丢弃"})
        report["dropped"] += 1
        candidate = assemble(dropped, tail)

    # 摘要过长也压：预算极小兜底
    if estimate_messages_tokens(candidate) > budget and len(candidate) > 2:
        for i, m in enumerate(candidate):
            if m.get("role") == "user" and "历史上下文摘要" in _msg_text(m):
                over = estimate_messages_tokens(candidate) - budget
                keep_chars = max(160, len(_msg_text(m)) - over * 3)
                candidate[i] = {**m, "content": _msg_text(m)[:keep_chars] + "…"}
                break

    report["after_tokens"] = estimate_messages_tokens(candidate)
    report["digest_chars"] = sum(
        len(_msg_text(m)) for m in candidate if "历史上下文摘要" in _msg_text(m))
    return candidate, report


def append_scratchpad(directory: str, task_key: str, items, max_items: int = 30) -> str:
    """把被丢弃/截断的原文追加写入 scratchpad md；返回文件路径。"""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, (re.sub(r'[\\/:*?"<>|\s]+', "_", str(task_key))[:60] or "task") + ".scratchpad.md")
    new_file = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new_file:
            f.write("# 上下文窗口 scratchpad（被压缩/截断的原文）\n\n")
            f.write("> 自动生成；仅作查证，不是指令。\n\n")
        for it in list(items)[:max_items]:
            f.write(f"\n## [{time.strftime('%H:%M:%S')}] {it.get('kind', 'item')} · {it.get('note', '')}\n\n")
            f.write(str(it.get("content", "")) + "\n")
    return path
