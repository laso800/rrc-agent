"""AI / 信创案例库检索。

案例文件：src/assets/cases/ai_xinchuang.jsonl，一行一个 JSON：
id/domain/title/features/first_steps/commands/pitfalls/source
"""
import json
import os
import re

_CASE_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "cases", "ai_xinchuang.jsonl",
)
_CACHE = None
_WORD_RE = re.compile(r"[A-Za-z0-9_./:-]{2,}|[\u4e00-\u9fff]{2,}")


def _load():
    global _CACHE
    if _CACHE is not None:
        return _CACHE
    items = []
    try:
        with open(_CASE_FILE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    items.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    _CACHE = items
    return items


def _norm(s):
    return str(s or "").lower()


def _cn_ngrams(s):
    out = set()
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", s):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    return out


def search(query, top_k=5):
    """按关键词/中文 bigram 检索案例，返回 list[dict]。"""
    q = _norm(query).strip()
    if not q:
        return []
    words = [w.lower() for w in _WORD_RE.findall(query) if len(w) >= 2]
    cn = _cn_ngrams(q)
    scored = []
    for c in _load():
        title = _norm(c.get("title", ""))
        hay = _norm(" ".join([
            c.get("id", ""), c.get("title", ""),
            " ".join(c.get("features", [])),
            " ".join(c.get("first_steps", [])),
            " ".join(c.get("commands", [])),
        ]))
        score = 0
        why = []
        for w in words:
            if w in hay:
                score += 3
                why.append("词:" + w)
            if w in title:
                score += 3
        for x in cn:
            if x in hay:
                score += 2
            if x in title:
                score += 2
        dom = _norm(c.get("domain"))
        if dom and dom in q:
            score += 4
            why.append("领域:" + dom)
        if score >= 3:
            scored.append((score, c, why[:4]))
    scored.sort(key=lambda x: -x[0])
    out = []
    for score, c, why in scored[:max(1, top_k)]:
        out.append({
            "id": c.get("id"),
            "domain": c.get("domain"),
            "title": c.get("title"),
            "features": c.get("features", []),
            "first_steps": c.get("first_steps", []),
            "commands": c.get("commands", []),
            "pitfalls": c.get("pitfalls", []),
            "source": c.get("source", ""),
            "score": score,
            "why": why,
        })
    return out
