"""审计快照导出：会话历史 + 工具调用轨迹 + 文件操作记录，打包 zip。

对应《2026 年天津市“海河工匠杯”……决赛规程》AI 工具使用条款：需提交「项目级执行
上下文快照」，完整还原会话消息历史、工具调用轨迹与文件操作记录；快照本地存储位置
因产品而异。本工具把 RRC CTF Agent 的会话日志（含 JSONL 结构化轨迹）、截图证据、
题目/文件工作区清单与运行环境信息打成 zip，并生成 manifest（工具名/版本/模型/哈希），
提交时附上本 zip 即可。
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import time
import zipfile

TOOL_NAME = "RRC CTF Agent"
TOOL_VERSION = os.environ.get("RRC_AGENT_VERSION", "0.3.0-haihe")

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules", "reference", ".claude", ".idea"}
SKIP_EXT = {".pyc", ".pyo", ".tmp"}


def _sha256(path: str, limit: int = 256 * 1024 * 1024) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            while True:
                b = f.read(1024 * 1024)
                if not b:
                    break
                h.update(b)
        return h.hexdigest()
    except Exception:
        return ""


def _rel(path: str, bases: list[str]) -> str:
    for b in bases:
        try:
            r = os.path.relpath(path, b)
            if not r.startswith(".."):
                return r.replace("\\", "/")
        except Exception:
            pass
    return path.replace("\\", "/")


def collect_log_files(log_dirs: list[str]) -> list[str]:
    out = []
    for d in log_dirs:
        if not os.path.isdir(d):
            continue
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                if f.endswith((".log", ".jsonl", ".json", ".txt", ".md")):
                    out.append(os.path.join(root, f))
    return out


def collect_evidence_files(out_dir: str | None = None) -> list[str]:
    out = []
    try:
        from . import capture as ev
        d = out_dir or ev.session_dir()
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                p = os.path.join(d, f)
                if os.path.isfile(p) and (f.lower().endswith((".png", ".jpg", ".jpeg")) or f == "index.json"):
                    out.append(p)
    except Exception:
        pass
    return out


def file_tree(roots: list[str], hash_limit: int = 8 * 1024 * 1024) -> list:
    """只记录文件树元数据（不复制大文件），作为“文件操作记录”清单。"""
    rows = []
    for base in roots:
        if not os.path.isdir(base):
            continue
        for root, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for f in files:
                p = os.path.join(root, f)
                if os.path.splitext(f)[1].lower() in SKIP_EXT:
                    continue
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                row = {"path": _rel(p, roots), "size": st.st_size,
                       "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))}
                if st.st_size <= hash_limit:
                    row["sha256"] = _sha256(p)
                rows.append(row)
    rows.sort(key=lambda r: r["path"])
    return rows


def default_tree_roots() -> list[str]:
    roots = []
    rt = (os.environ.get("RUNTIME_DIR") or "").strip()
    if rt and os.path.isdir(rt):
        roots.append(rt)
    for cand in ("src/logs", "logs"):
        if os.path.isdir(cand):
            roots.append(cand)
            break
    return roots


def build_snapshot(log_dirs: list[str] | None = None, tree_roots: list[str] | None = None,
                   out_dir: str | None = None, label: str = "", model: str = "",
                   notes: str = "", include_evidence: bool = True) -> dict:
    """生成审计快照 zip；返回 {zip, manifest_path, manifest, warnings}。"""
    log_dirs = log_dirs or default_log_dirs()
    tree_roots = tree_roots or default_tree_roots()
    if out_dir is None:
        rt = (os.environ.get("RUNTIME_DIR") or "").strip()
        out_dir = os.path.join(rt, "audit_snapshots") if rt else os.path.join("logs", "audit_snapshots")
    os.makedirs(out_dir, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    tag = "".join(c if c.isalnum() or c in "-_" else "_" for c in (label or "snapshot"))[:30]
    zip_path = os.path.join(out_dir, f"audit_{ts}_{tag}.zip")
    manifest_path = zip_path[:-4] + ".manifest.json"

    warnings = []
    files: list[tuple[str, str]] = []  # (arcname, source path)
    for p in collect_log_files(log_dirs):
        files.append((_rel(p, log_dirs), p))
    if include_evidence:
        for p in collect_evidence_files():
            files.append(("evidence/" + _rel(p, [os.path.dirname(p)]), p))

    tree = file_tree(tree_roots)
    # 结构化工具轨迹摘要（来自 session.py 的 .jsonl sidecar）
    trace_files = [p for _, p in files if p.endswith(".jsonl")]
    trace_msgs, kinds = 0, {}
    for p in trace_files:
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        e = json.loads(line)
                        trace_msgs += 1
                        k = str(e.get("kind", "?"))
                        kinds[k] = kinds.get(k, 0) + 1
        except Exception as e:
            warnings.append(f"解析轨迹失败 {p}: {e}")
    manifest = {
        "schema": "rrc-audit-snapshot/v1",
        "note": "海河工匠杯2026决赛 AI 工具执行审计快照：会话历史 + 工具调用轨迹 + 文件操作记录",
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tool": {"name": TOOL_NAME, "version": TOOL_VERSION,
                 "entry": "src/webui.py", "model": model or "(未填)", "mode": "本地部署/离线"},
        "host": platform.node(),
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "cwd": os.getcwd(),
        "label": label or "",
        "notes": notes or "",
        "log_dirs": [os.path.abspath(d) for d in log_dirs if os.path.isdir(d)],
        "tree_roots": [os.path.abspath(r) for r in tree_roots if os.path.isdir(r)],
        "sessions": [a for a, _ in files],
        "tool_trace": {"jsonl_files": len(trace_files), "messages": trace_msgs, "kinds": kinds},
        "file_tree": tree,
        "warnings": warnings,
        "session_count": len(files),
        "tree_count": len(tree),
    }

    readme = (
        "RRC CTF Agent 审计快照说明\n"
        "=========================\n"
        "用途：海河工匠杯 2026 决赛规程要求：使用 AI 工具生成内容时，须提交项目级执行上下文快照，\n"
        "完整还原该项目的会话消息历史、工具调用轨迹与文件操作记录，以满足审计 AI 工具完整推理与执行过程。\n\n"
        "本快照内容：\n"
        "1) sessions/  —— 会话日志（*.log 文本 + 同名 *.jsonl 结构化轨迹：kind/payload/ts）\n"
        "2) evidence/  —— 截图证据与 index.json（时间/标签/文件/哈希）\n"
        "3) manifest.json —— 工具名与版本、模型、时间、主机、会话清单、文件树（含 sha256）\n"
        "4) README.txt —— 本说明\n\n"
        f"工具：{TOOL_NAME} {TOOL_VERSION}；模型：{model or '(未填)'}\n"
        f"生成时间：{manifest['created']}\n"
    )

    try:
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
            for arc, src in files:
                try:
                    z.write(src, arc)
                except Exception as e:
                    warnings.append(f"跳过 {arc}: {e}")
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=1))
            z.writestr("file-tree.json", json.dumps(tree, ensure_ascii=False, indent=1))
            z.writestr("README.txt", readme)
    except Exception as e:
        return {"zip": "", "manifest_path": "", "manifest": manifest,
                "warnings": warnings + [f"打包失败: {e}"]}

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    size = os.path.getsize(zip_path)
    return {"zip": os.path.abspath(zip_path), "manifest_path": os.path.abspath(manifest_path),
            "manifest": manifest, "warnings": warnings, "size": size,
            "session_count": len(files), "tree_count": len(tree)}


def default_log_dirs() -> list[str]:
    dirs = []
    rt = (os.environ.get("RUNTIME_DIR") or "").strip()
    if rt and os.path.isdir(rt):
        dirs.append(rt)
    if os.path.isdir("src/logs"):
        dirs.append("src/logs")
    elif os.path.isdir("logs"):
        dirs.append("logs")
    return dirs
