"""证据采集：截图（全屏/区域）+ 索引。

比赛规则「全程录屏 + POC 需验证截图」的辅助工具。截图默认存到
`EVIDENCE_DIR`（未设置时用 `RUNTIME_DIR/evidence`，再退回 `logs/evidence`），
按日期分目录，文件名带序号，索引写 `index.json`（含 sha256，便于快照清单引用）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time

_BAD = re.compile(r'[\\/:*?"<>|\r\n\t]+')


def _safe(name: str, limit: int = 40) -> str:
    s = _BAD.sub("_", (name or "").strip())
    return s[:limit] or "shot"


def evidence_root(base: str | None = None) -> str:
    base = (base or os.environ.get("EVIDENCE_DIR") or "").strip()
    if not base:
        rt = (os.environ.get("RUNTIME_DIR") or "").strip()
        base = os.path.join(rt, "evidence") if rt else os.path.join("logs", "evidence")
    os.makedirs(base, exist_ok=True)
    return os.path.abspath(base)


def session_dir(base: str | None = None) -> str:
    d = os.path.join(evidence_root(base), time.strftime("%Y%m%d"))
    os.makedirs(d, exist_ok=True)
    return d


def _index_path(d: str) -> str:
    return os.path.join(d, "index.json")


def _load_index(d: str) -> list:
    p = _index_path(d)
    if os.path.isfile(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                v = json.load(f)
            return v if isinstance(v, list) else []
        except Exception:
            return []
    return []


def _append_index(d: str, entry: dict) -> None:
    items = _load_index(d)
    items.append(entry)
    tmp = _index_path(d) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _index_path(d))


def capture(label: str = "", region: tuple | None = None, out_dir: str | None = None,
            task: str = "") -> dict:
    """截一张图并写入索引；region=(left,top,width,height) 时截区域。

    task：所属题号（如 c26）；写入索引 `task` 字段，供 POC / Writeup / 打包按题过滤。
    返回 entry：{file, path, ts, time, label, task, size, sha256, width, height}
    """
    from mss import mss
    from PIL import Image

    d = out_dir or session_dir()
    os.makedirs(d, exist_ok=True)
    with mss() as sct:
        if region:
            box = {"left": int(region[0]), "top": int(region[1]),
                   "width": int(region[2]), "height": int(region[3])}
        else:
            box = dict(sct.monitors[1])
        shot = sct.grab(box)
        img = Image.frombytes("RGB", shot.size, shot.rgb)

    n = len(_load_index(d)) + 1
    fname = f"{n:03d}_{_safe(label)}.png"
    path = os.path.join(d, fname)
    img.save(path, "PNG", optimize=False)
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    entry = {
        "file": fname,
        "path": os.path.abspath(path),
        "ts": time.time(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "label": label or "",
        "task": (task or "").strip(),
        "size": os.path.getsize(path),
        "width": img.width,
        "height": img.height,
        "sha256": sha,
    }
    _append_index(d, entry)
    return entry


def list_evidence(out_dir: str | None = None) -> list:
    d = out_dir or session_dir()
    return _load_index(d)


def filter_by_task(items: list, task: str = "") -> list:
    """按题目归属过滤证据条目。

    - task 为空：原样返回（不过滤，向后兼容）。
    - task 非空：保留 task 相同 + 未标注 task 的旧条目；其它题的条目不纳入，
      避免 A 题截图混进 B 题的 POC / Writeup / 打包。
    """
    t = (task or "").strip()
    if not t:
        return list(items)
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        et = str(it.get("task") or "").strip()
        if et == "" or et == t:
            out.append(it)
    return out


def index_markdown(out_dir: str | None = None) -> str:
    items = list_evidence(out_dir)
    lines = ["| # | 时间 | 标签 | 文件 | 大小 |", "|---|---|---|---|---|"]
    for i, it in enumerate(items, 1):
        lines.append("| {i} | {t} | {l} | {f} | {s} KB |".format(
            i=i, t=it.get("time", ""), l=it.get("label", ""),
            f=it.get("file", ""), s=round(it.get("size", 0) / 1024, 1)))
    return "\n".join(lines)
