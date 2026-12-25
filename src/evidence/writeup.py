"""复盘 Writeup 初稿生成：会话日志（session_*.jsonl）+ 截图证据 → Markdown/docx。

定位：赛前/赛后的复盘初稿与知识沉淀，不是比赛评分项（评分项是信创 POC docx、录屏、
审计快照）。规程要求使用 AI 工具时如实披露，因此文首自动带 AI 工具披露行，正文由
人工校核后再用。格式与 `evidence.poc` 保持一致（中文报告风格）。

核心入口：
    generate(task_name="", session=None, log_dir=None, out_dir=None,
             title=None, model="", notes="", formats=("md", "docx")) -> dict

CLI（在 src/ 下）：
    ..\\.venv\\Scripts\\python.exe -X utf8 -m evidence.cli writeup --task "题目名"
    ..\\.venv\\Scripts\\python.exe -X utf8 -m evidence.cli writeup --session logs\\...\\session_x.jsonl --format md
"""
from __future__ import annotations

import json
import os
import re
import time

TOOL_NAME = "RRC CTF Agent"
TOOL_VERSION = os.environ.get("RRC_AGENT_VERSION", "0.3.0-haihe")

MAX_NARRATIVE = 600      # 每轮 thought 最大字符
MAX_OBS = 600            # 每条工具输出最大字符
MAX_CMD = 300            # 回放命令最大字符
MAX_TIMELINE_ROUNDS = 40
MAX_CMD_LINES = 80
MAX_SHOTS = 8
MAX_MD_CHARS = 200000

_SPACE_RE = re.compile(r"[\\/:*?\"<>|\s]+")


def _safe(name: str, limit: int = 40) -> str:
    """文件名/目录安全化（与 agent.session._sanitize_name 同一替换规则）。"""
    s = _SPACE_RE.sub("_", str(name or "")).strip("._")[:limit]
    return s or "writeup"


def _squash(text, limit: int = 0) -> str:
    t = str(text if text is not None else "")
    t = t.replace("\r\n", "\n").replace("\r", "\n")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    if limit and len(t) > limit:
        t = t[:limit].rstrip() + "\n…（已截断，原文 %d 字符）" % len(str(text))
    return t


def _one_line(text, limit: int = 240) -> str:
    t = re.sub(r"\s+", " ", str(text if text is not None else "")).strip()
    return t if len(t) <= limit else t[:limit].rstrip() + "…"


def _fence(text, limit: int = 0) -> str:
    t = _squash(text, limit).replace("```", "ˋˋˋ")
    return "```text\n" + t + "\n```"


def load_session(path: str) -> list:
    """读取 session_*.jsonl；坏行跳过（日志失败不影响主流程）。"""
    entries = []
    with open(path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except Exception:
                continue
            if isinstance(e, dict):
                entries.append(e)
    return entries


def find_session_jsonl(task_name: str = "", log_dir: str | None = None,
                       session: str | None = None) -> str:
    """定位会话 JSONL：显式 session > log_dir 下最新 > 默认 logs / RUNTIME_DIR 下最新。

    log_dir 通常是「某道题」的 logs 目录（webui 传入），此时不再按题名过滤；
    只给 task_name 时按题名目录过滤，找不到则回退为全目录最新。
    """
    if session and os.path.isfile(session):
        return os.path.abspath(session)
    roots = []
    if log_dir:
        roots.append(log_dir)
    else:
        env_log = (os.environ.get("LOG_DIR") or "").strip()
        roots.append(env_log or "logs")
        rt = (os.environ.get("RUNTIME_DIR") or "").strip()
        if rt and os.path.isdir(rt):
            roots.append(os.path.join(rt, "challenges"))
    key = _safe(task_name, 60) if task_name else ""

    def _collect(filter_key: bool) -> list:
        out = []
        for root in roots:
            if not os.path.isdir(root):
                continue
            for dp, dn, fn in os.walk(root):
                dn[:] = [d for d in dn if d not in ("temp_work", "evidence", "audit_snapshots", "__pycache__")]
                if filter_key and key:
                    norm = dp.replace("\\", "/")
                    if key not in norm and (not task_name or task_name not in norm):
                        continue
                for f in fn:
                    if f.startswith("session_") and f.endswith(".jsonl"):
                        out.append(os.path.join(dp, f))
        return out

    cands = _collect(True)
    if not cands and not log_dir:
        cands = _collect(False)
    if not cands:
        return ""
    cands.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return os.path.abspath(cands[0])


def _parse_model(text: str) -> dict:
    """解析 model 原始输出（正常为 JSON 对象：thought/action/action_input/note）。"""
    t = str(text or "").strip()
    if not t:
        return {}
    try:
        v = json.loads(t)
        if isinstance(v, dict):
            return v
    except Exception:
        pass
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        try:
            v = json.loads(m.group(0))
            if isinstance(v, dict):
                return v
        except Exception:
            pass
    return {"thought": t}


def build_steps(entries: list) -> dict:
    """把 session 日志整理为题目/轮次/观察/收尾。"""
    out = {"challenge": "", "legacy": "", "steps": [], "finishes": [],
           "attempt_history": 0, "kinds": {}}
    for e in entries:
        k = str(e.get("kind") or "")
        p = e.get("payload")
        out["kinds"][k] = out["kinds"].get(k, 0) + 1
        if k == "challenge" and not out["challenge"]:
            out["challenge"] = str(p or "")
        elif k == "legacy" and not out["legacy"]:
            out["legacy"] = str(p or "")
        elif k == "attempt_history":
            out["attempt_history"] += len(p) if isinstance(p, (list, tuple)) else 1
        elif k == "step":
            payload = p if isinstance(p, dict) else {}
            info = _parse_model(payload.get("model", ""))
            out["steps"].append({
                "round": payload.get("round") or (len(out["steps"]) + 1),
                "thought": str(info.get("thought") or "").strip(),
                "action": str(info.get("action") or "").strip(),
                "input": info.get("action_input", info.get("input", "")),
                "note": str(info.get("note") or "").strip(),
                "raw": str(payload.get("model") or ""),
                "observations": [],
            })
        elif k == "observation":
            item = p if isinstance(p, dict) else {"output": str(p)}
            if out["steps"]:
                out["steps"][-1]["observations"].append(item)
            else:
                out["steps"].append({"round": 0, "thought": "", "action": "", "input": "",
                                     "note": "", "raw": "", "observations": [item]})
        elif k == "finish":
            out["finishes"].append(str(p or ""))
    return out


def collect_screenshots(evidence_dir: str | None = None, task_id: str = "") -> list:
    """汇总所有日期目录 index.json 里的截图（按时间排序）。

    task_id 给定时只取本题（task 匹配）+ 未标注 task 的旧截图，避免别的题混进来。
    """
    from . import capture
    root = capture.evidence_root(evidence_dir)
    items = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in ("writeups", "poc", "_poc_tmp")]
        if "index.json" not in fn:
            continue
        try:
            arr = json.load(open(os.path.join(dp, "index.json"), encoding="utf-8"))
        except Exception:
            continue
        if isinstance(arr, list):
            items.extend([x for x in arr if isinstance(x, dict) and x.get("path")])
    items.sort(key=lambda x: x.get("ts") or 0)
    return capture.filter_by_task(items, task_id)


def analyze(parsed: dict) -> dict:
    steps = parsed["steps"]
    obs = [o for s in steps for o in s["observations"]]
    counts = {}
    for o in obs:
        a = str(o.get("action") or "")
        counts[a] = counts.get(a, 0) + 1
    cmds = [str(o.get("input") or "") for o in obs
            if str(o.get("action") or "") in ("run_cmd", "run_python") and str(o.get("input") or "").strip()]
    submits = [o for o in obs if str(o.get("action") or "") == "submit_flag"]
    return {"rounds": len(steps), "actions": len(obs), "action_counts": counts,
            "commands": cmds, "submits": submits, "finishes": parsed["finishes"]}


def _timeline_md(steps: list) -> list:
    lines = []
    for s in steps:
        lines.append("### 第 %s 轮" % s.get("round"))
        th = _squash(s.get("thought"), MAX_NARRATIVE)
        if th:
            lines.append("**思路**：%s" % th.replace("\n", " "))
        elif not s.get("observations"):
            lines.append("**思路**：（日志未记录）")
        act = s.get("action")
        if not s.get("observations"):
            lines.append("- 动作：`%s`（无返回记录）" % (act or "（未解析到动作）"))
        for o in s["observations"]:
            a = str(o.get("action") or act or "?")
            inp = o.get("input")
            out = str(o.get("output") or "")
            if a == "submit_flag":
                lines.append("- **提交 flag**：`%s` → 返回：%s" % (_one_line(inp, 120), _one_line(out, 160)))
            elif a in ("run_cmd", "run_python"):
                lines.append("- 动作：`%s`" % a)
                lines.append("")
                lines.append(_fence(inp, MAX_CMD))
                lines.append("")
                lines.append("  输出：")
                lines.append("")
                lines.append(_fence(out, MAX_OBS))
                lines.append("")
            elif a in ("search_knowledge", "search_skill", "search_wp", "search_cases"):
                lines.append("- 检索 `%s`：%s → %s" % (a, _one_line(inp, 120), _one_line(out, 160)))
            else:
                lines.append("- 动作 `%s`：%s → %s" % (a, _one_line(inp, 120), _one_line(out, 160)))
        lines.append("")
    return lines


def render_markdown(parsed: dict, stats: dict, screenshots: list, *,
                    title: str, session_path: str, model: str = "", notes: str = "") -> str:
    steps = parsed["steps"]
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    lines = ["# %s · 解题复盘（初稿）" % (title or "未命名题目"), ""]
    lines.append("> **AI 工具披露**：本复盘初稿由 AI 工具 **%s**（版本 %s；模型：%s）"
                 "根据会话日志自动整理，须经人工核对事实、表述与合规标注后使用。"
                 % (TOOL_NAME, TOOL_VERSION, model or "未记录"))
    lines.append(">")
    lines.append("> 生成时间：%s ｜ 会话日志：`%s` ｜ 轮次 %d ｜ 动作 %d ｜ 截图 %d"
                 % (now, session_path, stats["rounds"], stats["actions"], len(screenshots)))
    if notes:
        lines.append(">")
        lines.append("> 备注：%s" % _one_line(notes, 300))
    lines += ["", "---", "", "## 一、题目与目标", ""]
    ch = _squash(parsed.get("challenge"), 1800) or "（会话日志未记录题目文本）"
    lines.append(ch)
    lines.append("")
    if parsed.get("legacy"):
        lines.append("> 旧版提示：%s" % _one_line(parsed["legacy"], 300))
        lines.append("")

    lines += ["## 二、结果摘要", ""]
    fin = stats["finishes"][-1] if stats["finishes"] else ""
    lines.append("- **收尾信息**：%s" % (_one_line(fin, 400) if fin else "（未记录 finish，可能被手动停止或异常中断）"))
    if stats["submits"]:
        for i, o in enumerate(stats["submits"], 1):
            lines.append("- **提交 %d**：`%s` → %s" % (i, _one_line(o.get("input"), 120), _one_line(o.get("output"), 160)))
    else:
        lines.append("- **提交记录**：未记录 submit_flag 动作")
    dist = "、".join("%s×%d" % (k or "?", v) for k, v in sorted(stats["action_counts"].items(), key=lambda x: -x[1]))
    lines.append("- **统计**：轮次 %d；工具动作 %d 次（%s）；命令 %d 条；截图 %d 张"
                 % (stats["rounds"], stats["actions"], dist or "无", len(stats["commands"]), len(screenshots)))
    if parsed.get("attempt_history"):
        lines.append("- **重试历史**：本轮求解向模型注入了 %d 条历史复盘" % parsed["attempt_history"])
    if any("自动提取并提交 flag" in f for f in stats["finishes"]):
        lines.append("- **flag 来源**：会话结束时由系统从输出中自动提取并提交（请人工核对提取是否正确）")
    lines.append("")

    lines += ["## 三、解题时间线（自动整理）", ""]
    shown = steps[:MAX_TIMELINE_ROUNDS]
    lines += _timeline_md(shown)
    if len(steps) > MAX_TIMELINE_ROUNDS:
        lines.append("> 仅展示前 %d 轮（共 %d 轮）；其余见原始会话日志 `%s`。"
                     % (MAX_TIMELINE_ROUNDS, len(steps), session_path))
        lines.append("")

    lines += ["## 四、关键命令回放", ""]
    cmds = stats["commands"][:MAX_CMD_LINES]
    if cmds:
        for i, c in enumerate(cmds, 1):
            lines.append("%d. `%s`" % (i, _one_line(c, MAX_CMD).replace("`", "ˋ")))
        if len(stats["commands"]) > MAX_CMD_LINES:
            lines.append("")
            lines.append("> 仅列前 %d 条命令（共 %d 条）。" % (MAX_CMD_LINES, len(stats["commands"])))
    else:
        lines.append("（未记录 run_cmd / run_python 命令）")
    lines.append("")

    lines += ["## 五、证据截图", ""]
    if screenshots:
        lines.append("| # | 时间 | 标签 | 文件 |")
        lines.append("|---|---|---|---|")
        for i, it in enumerate(screenshots, 1):
            lines.append("| %d | %s | %s | %s |" % (i, it.get("time", ""), _one_line(it.get("label", ""), 60),
                                                    _one_line(it.get("file", ""), 80)))
        lines.append("")
        for it in screenshots[:MAX_SHOTS]:
            lines.append("![%s](%s)" % (_one_line(it.get("label") or it.get("file") or "截图", 60),
                                        str(it.get("path", "")).replace("\\", "/")))
            lines.append("")
        if len(screenshots) > MAX_SHOTS:
            lines.append("> 仅嵌入前 %d 张（共 %d 张），其余见上表路径。" % (MAX_SHOTS, len(screenshots)))
            lines.append("")
    else:
        lines.append("（未找到截图证据：可在「证据 / 审计 / POC」区先「截图取证」，或在本文手工补图。）")
        lines.append("")

    lines += ["## 六、经验与待人工补充（初稿）", ""]
    auto = []
    if fin:
        auto.append("- 自动观察：收尾为「%s」。" % _one_line(fin, 160))
    if stats["submits"]:
        auto.append("- 自动观察：共 submit_flag %d 次；请核对提交值是否为最终 flag、是否收到成功回显。" % len(stats["submits"]))
    else:
        auto.append("- 自动观察：未走 submit_flag 路径；若为自动提取提交，请核对日志里提取到的值。")
    if screenshots:
        auto.append("- 自动观察：证据区共 %d 张截图；请确认关键步骤均已覆盖。" % len(screenshots))
    lines += auto
    lines += ["- [ ] **知识点 / 套路**（人工补：这题考了什么）",
              "- [ ] **弯路复盘**（人工补：哪几轮白跑、为什么）",
              "- [ ] **修复 / 加固建议**（信创题 POC 需要）",
              "- [ ] **提交前核对**：AI 工具披露、截图完整、flag 正确、POC ≤20MB、录屏覆盖全程"]
    lines.append("")
    txt = "\n".join(lines)
    if len(txt) > MAX_MD_CHARS:
        txt = txt[:MAX_MD_CHARS] + "\n\n> （内容超过 %d 字符，已截断；完整信息见会话日志）\n" % MAX_MD_CHARS
    return txt


def _prep_image(path: str, tmp_dir: str) -> str:
    """docx 用图：缩到 ≤1280 宽存 JPEG，失败则回退原图。"""
    try:
        from PIL import Image
        os.makedirs(tmp_dir, exist_ok=True)
        im = Image.open(path)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.thumbnail((1280, 1280))
        out = os.path.join(tmp_dir, "%s.jpg" % _safe(os.path.splitext(os.path.basename(path))[0], 40))
        im.save(out, "JPEG", quality=80)
        return out
    except Exception:
        return path


def _build_docx(parsed: dict, stats: dict, screenshots: list, out_path: str, *,
                title: str, session_path: str, model: str = "", notes: str = "") -> dict:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor
    from . import poc as _poc

    doc = Document()
    sec = doc.sections[0]
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.2)
    sec.right_margin = Cm(2.2)
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    # 文首 AI 工具披露（与 POC 口径一致，红色加粗）
    for text in [
        "本复盘初稿由 AI 工具 %s v%s（模型：%s）根据会话日志自动生成，须经人工核对后使用。"
        % (TOOL_NAME, TOOL_VERSION, model or "未记录"),
    ]:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(text)
        _poc._set_cn_font(run, "黑体", 11, bold=True)
        run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("%s · 解题复盘（初稿）" % (title or "未命名题目"))
    _poc._set_cn_font(run, "黑体", 18, bold=True)
    _poc._add_para(doc, "生成时间：%s ｜ 会话日志：%s ｜ 轮次 %d ｜ 动作 %d ｜ 截图 %d"
                   % (time.strftime("%Y-%m-%d %H:%M:%S"), session_path, stats["rounds"],
                      stats["actions"], len(screenshots)), size=9)
    if notes:
        _poc._add_para(doc, "备注：%s" % _one_line(notes, 300), size=9)

    _poc._add_heading(doc, "一、题目与目标", 1)
    _poc._add_para(doc, _squash(parsed.get("challenge"), 1800) or "（会话日志未记录题目文本）")

    _poc._add_heading(doc, "二、结果摘要", 1)
    fin = stats["finishes"][-1] if stats["finishes"] else ""
    _poc._add_para(doc, "· 收尾信息：%s" % (_one_line(fin, 400) if fin else "（未记录 finish）"))
    for i, o in enumerate(stats["submits"], 1):
        _poc._add_para(doc, "· 提交 %d：%s → %s" % (i, _one_line(o.get("input"), 120), _one_line(o.get("output"), 160)))
    dist = "、".join("%s×%d" % (k or "?", v) for k, v in sorted(stats["action_counts"].items(), key=lambda x: -x[1]))
    _poc._add_para(doc, "· 统计：轮次 %d；工具动作 %d 次（%s）；命令 %d 条；截图 %d 张"
                   % (stats["rounds"], stats["actions"], dist or "无", len(stats["commands"]), len(screenshots)))
    if parsed.get("attempt_history"):
        _poc._add_para(doc, "· 重试历史：本轮求解向模型注入了 %d 条历史复盘" % parsed["attempt_history"])

    _poc._add_heading(doc, "三、解题时间线（自动整理）", 1)
    for s in stats["steps"][:MAX_TIMELINE_ROUNDS]:
        _poc._add_heading(doc, "第 %s 轮" % s.get("round"), 2)
        th = _squash(s.get("thought"), MAX_NARRATIVE)
        if th:
            _poc._add_para(doc, "思路：%s" % th)
        for o in s.get("observations") or []:
            a = str(o.get("action") or s.get("action") or "?")
            inp = o.get("input")
            out = str(o.get("output") or "")
            if a == "submit_flag":
                _poc._add_para(doc, "提交 flag：%s → 返回：%s" % (_one_line(inp, 120), _one_line(out, 160)))
            elif a in ("run_cmd", "run_python"):
                _poc._add_para(doc, "动作：%s" % a, bold=True)
                _poc._add_para(doc, _squash(inp, MAX_CMD), size=9)
                _poc._add_para(doc, "输出：", size=9)
                _poc._add_para(doc, _squash(out, MAX_OBS), size=9)
            else:
                _poc._add_para(doc, "动作 %s：%s → %s" % (a, _one_line(inp, 120), _one_line(out, 160)), size=9)
    if len(stats["steps"]) > MAX_TIMELINE_ROUNDS:
        _poc._add_para(doc, "（仅展示前 %d 轮，共 %d 轮；其余见会话日志）" % (MAX_TIMELINE_ROUNDS, len(stats["steps"])), size=9)

    _poc._add_heading(doc, "四、关键命令回放", 1)
    cmds = stats["commands"][:MAX_CMD_LINES]
    if cmds:
        for i, c in enumerate(cmds, 1):
            _poc._add_para(doc, "%d. %s" % (i, _one_line(c, MAX_CMD)), size=9)
    else:
        _poc._add_para(doc, "（未记录 run_cmd / run_python 命令）")
    _poc._add_para(doc, "（以上为自动摘录，完整命令与输出见原始会话日志）", size=9)

    _poc._add_heading(doc, "五、证据截图", 1)
    if screenshots:
        for i, it in enumerate(screenshots[:MAX_SHOTS], 1):
            p = it.get("path") or ""
            _poc._add_para(doc, "[%d] %s ｜ %s ｜ %s" % (i, it.get("time", ""), it.get("label", ""), it.get("file", "")), size=9)
            if p and os.path.isfile(p):
                _poc._add_image(doc, _prep_image(p, os.path.join(os.path.dirname(out_path), "_writeup_tmp")), width_cm=14.5)
        if len(screenshots) > MAX_SHOTS:
            _poc._add_para(doc, "（仅嵌入前 %d 张，共 %d 张；其余见上表路径）" % (MAX_SHOTS, len(screenshots)), size=9)
    else:
        _poc._add_para(doc, "（未找到截图证据：可先「截图取证」，或在本文手工补图）")

    _poc._add_heading(doc, "六、经验与待人工补充（初稿）", 1)
    if fin:
        _poc._add_para(doc, "· 自动观察：收尾为「%s」。" % _one_line(fin, 160))
    _poc._add_para(doc, "· 自动观察：submit_flag 共 %d 次；请核对提交值是否为最终 flag。" % len(stats["submits"]))
    _poc._add_para(doc, "· 自动观察：证据区共 %d 张截图；请确认关键步骤均已覆盖。" % len(screenshots))
    for t in ["[ ] 知识点 / 套路（人工补）", "[ ] 弯路复盘（人工补）", "[ ] 修复 / 加固建议（信创题）",
              "[ ] 提交前核对：AI 披露、截图、flag、POC ≤20MB、录屏全覆盖"]:
        _poc._add_para(doc, t)

    doc.save(out_path)
    return {"size": os.path.getsize(out_path)}


def generate(task_name: str = "", session: str | None = None, log_dir: str | None = None,
             evidence_dir: str | None = None, out_dir: str | None = None,
             title: str | None = None, model: str = "", notes: str = "",
             formats=("md", "docx"), screenshots: list | None = None,
             task_id: str = "") -> dict:
    """生成复盘初稿。返回 {ok, md, docx, session, rounds, actions, screenshots, warnings, ...}。"""
    from . import capture

    warnings = []
    sp = find_session_jsonl(task_name=task_name, log_dir=log_dir, session=session)
    if not sp:
        return {"ok": False, "error": "未找到会话日志：先对该题执行一次「求解」，再生成复盘初稿。",
                "warnings": warnings, "md": "", "docx": ""}
    entries = load_session(sp)
    if not entries:
        return {"ok": False, "error": "会话日志为空或无法解析：%s" % sp, "warnings": warnings,
                "md": "", "docx": ""}
    parsed = build_steps(entries)
    stats = analyze(parsed)
    stats["steps"] = parsed["steps"]
    shots = (screenshots if screenshots is not None
             else collect_screenshots(evidence_dir, task_id=task_id))
    if not shots:
        warnings.append("未找到截图证据：可在证据区先「截图取证」，或手工补图")
    if not stats["finishes"]:
        warnings.append("会话日志里没有 finish 收尾（可能被手动停止或异常中断）")
    if not parsed.get("challenge"):
        warnings.append("会话日志里没有 challenge 题目文本")

    title = title or task_name or "解题复盘"
    out_dir = out_dir or os.path.join(capture.evidence_root(evidence_dir), "writeups")
    os.makedirs(out_dir, exist_ok=True)
    base = "WP_%s_%s" % (_safe(title, 40), time.strftime("%Y%m%d_%H%M%S"))
    md_path, docx_path, err = "", "", ""
    fmt = tuple(formats or ())
    if "md" in fmt:
        md_path = os.path.join(out_dir, base + ".md")
        try:
            txt = render_markdown(parsed, stats, shots, title=title, session_path=sp, model=model, notes=notes)
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(txt)
        except Exception as e:  # noqa: BLE001
            md_path, err = "", "Markdown 生成失败：%s" % e
    if "docx" in fmt:
        docx_path = os.path.join(out_dir, base + ".docx")
        try:
            _build_docx(parsed, stats, shots, docx_path, title=title, session_path=sp, model=model, notes=notes)
        except Exception as e:  # noqa: BLE001
            docx_path, err = "", (err + "；" if err else "") + "docx 生成失败：%s" % e
    if err:
        warnings.append(err)
    ok = bool(md_path or docx_path)
    if not ok:
        return {"ok": False, "error": err or "生成失败", "warnings": warnings, "md": "", "docx": ""}
    return {"ok": True, "md": md_path, "docx": docx_path, "session": sp,
            "title": title, "rounds": stats["rounds"], "actions": stats["actions"],
            "commands": len(stats["commands"]), "screenshots": len(shots),
            "warnings": warnings,
            "bytes": {"md": os.path.getsize(md_path) if md_path else 0,
                      "docx": os.path.getsize(docx_path) if docx_path else 0}}
