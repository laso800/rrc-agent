# -*- coding: utf-8 -*-
"""题型卡（人工专项提示）：操作者判定题型后手动选择的「通用解题链」。

定位（与 skills / knowledge 的区别）：
- skills / knowledge 是 Agent 自己 search_skill / search_knowledge 的库；
- 题型卡是**人工**看题后从 WebUI「专项提示」下拉框里选的一张卡，只在显式选择时
  注入题面（build_challenge_text(type_hint=...)），不选 = 完全走原通用流程；
- 卡是「题型级」通用链（识别信号 → 先读参数 → 解题链条 → 复用边界 → 常见坑 →
  检索关键词），**不含**具体题的 flag / 文件名 / 端口 / 地址；凡需从本题源码/题面
  读取的参数一律写成「先读再定」，由 Agent 用 read_file / list_dir 现读。

卡文件：src/assets/type_hints/<id>.md（front matter: id / title / kind / triggers）。
用法：
    from agent import type_hints
    type_hints.list_hints()                 # WebUI 下拉框 / 知识台
    type_hints.get_hint("ai-...")           # 读一张卡的全文
    type_hints.hint_block("ai-...")         # 拼进题面的提示块（未知/空 id → ""）
    type_hints.search("对抗样本", top_k=8)   # 知识台检索（关键词，纯本地）
"""
import os
import re

_HERE = os.path.dirname(os.path.abspath(__file__))
_HINTS_DIR = os.path.join(os.path.dirname(_HERE), "assets", "type_hints")

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")
_KIND_ORDER = {"ai": 0, "xinchuang": 1}
_KIND_LABEL = {"ai": "AI 安全", "xinchuang": "信创安全"}
_QUERY_RE = re.compile(r"[a-z0-9][a-z0-9_.+-]*|[\u4e00-\u9fff]{2,}")

_CACHE = {"fp": None, "hints": []}


def hints_dir():
    """题型卡目录（绝对路径）。"""
    return _HINTS_DIR


def kind_label(kind):
    return _KIND_LABEL.get(kind, kind or "")


def _parse_card(path):
    """解析一张卡：front matter + 正文；不合法返回 None。"""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            raw = f.read()
    except OSError:
        return None
    if not raw.startswith("---"):
        return None
    parts = raw.split("---", 2)
    if len(parts) < 3:
        return None
    meta, body = parts[1], parts[2].strip()
    m = {}
    for line in meta.splitlines():
        if ":" not in line or line.strip().startswith("#"):
            continue
        k, v = line.split(":", 1)
        m[k.strip().lower()] = v.strip()
    hid = m.get("id", "").strip()
    kind = m.get("kind", "").strip().lower()
    if not _ID_RE.match(hid) or kind not in _KIND_ORDER:
        return None
    title = m.get("title", "").strip() or hid
    triggers = m.get("triggers", "").strip()
    return {
        "id": hid,
        "title": title,
        "kind": kind,
        "kind_label": _KIND_LABEL.get(kind, kind),
        "triggers": triggers,
        "body": body,
        "path": path,
        "lines": (body.count("\n") + 1) if body else 0,
    }


def _fingerprint():
    try:
        names = sorted(n for n in os.listdir(_HINTS_DIR)
                       if n.lower().endswith(".md") and n.lower() != "readme.md")
    except OSError:
        return (), []
    fp = []
    for n in names:
        try:
            st = os.stat(os.path.join(_HINTS_DIR, n))
            fp.append((n, st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return tuple(fp), names


def load_hints(force=False):
    """加载全部题型卡（带 mtime 缓存；按 kind、id 排序）。"""
    fp, names = _fingerprint()
    if not force and _CACHE["fp"] == fp:
        return list(_CACHE["hints"])
    hints, seen = [], set()
    for n in names:
        h = _parse_card(os.path.join(_HINTS_DIR, n))
        if h and h["id"] not in seen:
            seen.add(h["id"])
            hints.append(h)
    hints.sort(key=lambda h: (_KIND_ORDER.get(h["kind"], 9), h["id"]))
    _CACHE["fp"] = fp
    _CACHE["hints"] = hints
    return list(hints)


def list_hints():
    """给 WebUI 下拉框/列表用的元数据（不含正文，减小 payload）。"""
    out = []
    for h in load_hints():
        out.append({
            "id": h["id"],
            "title": h["title"],
            "kind": h["kind"],
            "kind_label": h["kind_label"],
            "triggers": h["triggers"],
            "lines": h["lines"],
            "path": os.path.join("assets", "type_hints", os.path.basename(h["path"])),
        })
    return out


def get_hint(hid):
    """按 id 取一张卡的全文；未知/空 → None。"""
    hid = str(hid or "").strip()
    if not hid:
        return None
    for h in load_hints():
        if h["id"] == hid:
            return dict(h)
    return None


def search(query, top_k=8):
    """关键词检索题型卡（标题/触发词权重高，正文次之）。返回带 score/snippet。"""
    q = str(query or "").strip().lower()
    if not q:
        return []
    toks = _QUERY_RE.findall(q)
    if not toks:
        toks = [q]
    top_k = max(1, min(30, int(top_k or 8)))
    hits = []
    for h in load_hints():
        title = (h["title"] + " " + h["id"] + " " + h["triggers"]).lower()
        body = h["body"].lower()
        score, why = 0, []
        if q in title:
            score += 8
            why.append("题型/触发词命中")
        for t in toks:
            if t in title:
                score += 4
            elif t in body:
                score += 1
        if score <= 0:
            continue
        snippet = re.sub(r"\s+", " ", h["body"])[:260]
        hits.append({
            "id": h["id"],
            "title": h["title"],
            "kind": h["kind"],
            "triggers": h["triggers"],
            "path": os.path.join("assets", "type_hints", os.path.basename(h["path"])),
            "score": score,
            "why": why or ["关键词匹配"],
            "snippet": snippet,
        })
    hits.sort(key=lambda x: (-x["score"], x["id"]))
    return hits[:top_k]


def hint_block(hid):
    """把一张题型卡拼成注入题面的「专项提示」块；未选/未知 id → 空串（不注入）。"""
    h = get_hint(hid)
    if not h:
        return ""
    head = (
        "【人工选择的专项提示 · 题型卡（操作者按题型选定，不是本题答案）】\n"
        "使用方法：先按卡的「先读源码/题面」一节，用 read_file / list_dir 把本题真正用到的参数读出来；"
        "再按「解题链条」逐步做，每一步都要有观察与验证，别照抄卡里的示例值。"
        "卡里没有写死的本题参数——需要从本题源码/题面读到的，必须现读；卡与本题源码/题面不一致时以本题为准。\n"
        "⚠ 流程要求：人工已按题型选定本卡 —— 读完源码/题面后请**直接按本卡第 3 节「解题链条」开始执行**"
        "（先做最小验证，再沿链条推进），不要先 search_skill 去试别的题型；本卡第 6 节的检索词只在需要补充细节/确认关键词时用。\n"
        "题型：%s（%s）\n\n"
    ) % (h["title"], h["kind_label"])
    return head + h["body"].strip()
