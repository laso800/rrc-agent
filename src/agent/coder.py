# -*- coding: utf-8 -*-
"""WebUI「代码助手窗口」后端（12-20）。

定位：给人类选手（队长）开一个**独立的本地模型对话窗口**——把队长需要的
代码任务/提示词交给本地模型；模型生成/修改代码；网页上一键在本机运行看输出，
再把结果发回给模型让它修。

与解题 Agent 完全隔离：
  * 不写 session / 不读题目 / 不进上下文压缩 / 不消耗题目的记忆文件；
  * 自己的 system prompt（不是 CTF_PROMPT，也不使用题型卡）；
  * 对话历史由前端携带（开窗口=独立记忆；「新会话」= 清空）。
"""
import os
import re
import subprocess
import sys
import time
import uuid

# 代码助手专用系统提示词（本地小模型适配：短、直接、要求给完整可运行代码）
CODER_SYSTEM_PROMPT = """你是本地部署的「代码助手」，为一名 CTF 选手（人类队长）写代码。

你的工作：根据用户的要求，写出可直接运行的 Python 代码；用户会把运行报错/输出贴回来，你再修正。
用户可能是转述另一位「队长 Agent」的代码任务（会写清文件路径、目标、输入输出要求）。

输出要求：
1. 先用 1–2 句话说明思路，然后给出**一个完整的 ```python 代码块**。代码必须完整可运行，不要省略、不要写「# 同上」。
2. 只用标准库（除非用户说明已安装某库）；路径用用户给的绝对路径。Windows 路径建议原样写成 r'D:\\...' 或正斜杠。
3. 需要从命令行参数/标准输入取值时写清楚用法；能直接跑通的优先，不要留占位符。
4. 读完用户贴的报错后：先指出错在哪一行/为什么，再给**完整**修正版代码块（不是片段）。
5. 用户要求「改」时，给改后的完整代码块；只改必要处。
6. 回答简洁（≤600 字 + 代码）；不要重复贴题面，不要写与代码无关的长篇解释。
7. 如果需求有歧义：直接给出最合理的实现，并在末尾用一两句说明假设；不要反问后再等。
"""

_FENCE_RE = re.compile(r"```[ \t]*([\w+#.-]*)[ \t]*\r?\n(.*?)```", re.S)
_MAX_HISTORY = 24        # 最多带最近 24 条历史消息（12 轮）
_MAX_HISTORY_CHARS = 24000  # 历史文本总长上限（超出从最旧的开始丢）
_RUN_OUTPUT_LIMIT = 20000


def extract_code_blocks(text):
    """从回复文本中抽取 ``` 代码块 -> [{"lang": "python", "code": "..."}]。"""
    out = []
    for m in _FENCE_RE.finditer(text or ""):
        lang = (m.group(1) or "").strip().lower()
        code = m.group(2).rstrip("\n")
        out.append({"lang": lang, "code": code})
    return out


def build_messages(history, message):
    """组装 OpenAI messages：system + 最近 history + 本次 user message。

    history: [{"role": "user"|"assistant", "content": str}, ...]（前端自带，内存只在前端/本次请求）。
    """
    msgs = [{"role": "system", "content": CODER_SYSTEM_PROMPT}]
    hist = []
    for m in (history or []):
        if not isinstance(m, dict):
            continue
        role = m.get("role")
        content = m.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            continue
        hist.append({"role": role, "content": content})
    hist = hist[-_MAX_HISTORY:]
    # 从最旧开始丢，直到历史总长不超上限
    total = sum(len(x["content"]) for x in hist)
    while hist and total > _MAX_HISTORY_CHARS:
        total -= len(hist[0]["content"])
        hist.pop(0)
    msgs.extend(hist)
    text = (message or "").strip()
    if text:
        msgs.append({"role": "user", "content": text})
    return msgs


def chat(history, message, config=None):
    """用本地（或当前配置的）模型做一次普通文本对话，返回回复文本。"""
    from .config import Config

    cfg = config or Config.from_env()
    from openai import OpenAI

    client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url)
    msgs = build_messages(history, message)
    kw = {}
    local = any(h in (cfg.base_url or "") for h in ("127.0.0.1", "localhost", "11434"))
    if local and os.getenv("LLM_NO_THINK", "").strip().lower() in ("1", "true", "yes", "on"):
        kw["extra_body"] = {"reasoning_effort": "none"}
    resp = client.chat.completions.create(
        model=cfg.model,
        messages=msgs,
        temperature=0.2,
        timeout=max(60, int(cfg.llm_timeout or 120)),
        max_tokens=max(1200, int(getattr(cfg, "max_tokens", 0) or 0)),
        **kw,
    )
    reply = (resp.choices[0].message.content or "").strip()
    if not reply:
        raise RuntimeError("模型返回空回复")
    return reply


def run_code(code, timeout=60, work_dir=None):
    """在本机子进程里运行一段 Python 代码，返回输出（不抛异常，结果放 dict）。"""
    code = code if isinstance(code, str) else ""
    if not code.strip():
        return {"ok": False, "error": "code 不能为空", "rc": None, "stdout": "", "stderr": "", "elapsed_ms": 0}
    try:
        timeout = float(timeout or 60)
    except (TypeError, ValueError):
        timeout = 60.0
    timeout = max(1.0, min(300.0, timeout))
    wd = work_dir or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "temp_work", "coder_work")
    os.makedirs(wd, exist_ok=True)
    fname = "run_%s_%s.py" % (time.strftime("%Y%m%d_%H%M%S"), uuid.uuid4().hex[:6])
    fpath = os.path.join(wd, fname)
    with open(fpath, "w", encoding="utf-8", newline="\n") as f:
        f.write(code.replace("\r\n", "\n"))
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    t0 = time.time()
    res = {"ok": False, "rc": None, "stdout": "", "stderr": "", "elapsed_ms": 0, "file": fpath, "timed_out": False}
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", fpath], cwd=wd, env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout)
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        res.update({"rc": p.returncode, "stdout": out[-_RUN_OUTPUT_LIMIT:], "stderr": err[-_RUN_OUTPUT_LIMIT:],
                    "ok": p.returncode == 0})
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or b"").decode("utf-8", "replace") if isinstance(e.stdout, (bytes, bytearray)) else (e.stdout or "")
        err = (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, (bytes, bytearray)) else (e.stderr or "")
        res.update({"timed_out": True, "stdout": out[-_RUN_OUTPUT_LIMIT:], "stderr": err[-_RUN_OUTPUT_LIMIT:],
                    "error": "运行超时（%ds）" % int(timeout)})
    except Exception as e:  # noqa: BLE001
        res.update({"error": "运行失败：%s" % e})
    res["elapsed_ms"] = int((time.time() - t0) * 1000)
    return res
