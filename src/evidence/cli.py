"""evidence CLI：比赛现场/本地调试用。

用法（在项目 `src/` 目录下，用项目 venv 解释器）：
  ..\\.venv\\Scripts\\python.exe -m evidence.cli capture --label "登录靶机"
  ..\\.venv\\Scripts\\python.exe -m evidence.cli list
  ..\\.venv\\Scripts\\python.exe -m evidence.cli snapshot --label "第1题" --model ling-mini-2.0
  ..\\.venv\\Scripts\\python.exe -m evidence.cli poc --spec poc_spec.json --out POC.docx
  ..\\.venv\\Scripts\\python.exe -m evidence.cli writeup --task "第1题"
  ..\\.venv\\Scripts\\python.exe -m evidence.cli selftest
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import capture, poc, snapshot, writeup


def _cmd_capture(a):
    entry = capture.capture(label=a.label, region=a.region, out_dir=a.out_dir)
    print(json.dumps(entry, ensure_ascii=False, indent=1))


def _cmd_list(a):
    items = capture.list_evidence(a.out_dir)
    print(f"证据 {len(items)} 张：")
    print(capture.index_markdown(a.out_dir))


def _cmd_snapshot(a):
    res = snapshot.build_snapshot(
        log_dirs=a.log_dir or None,
        tree_roots=a.tree_root or None,
        out_dir=a.out_dir,
        label=a.label,
        model=a.model,
        notes=a.notes,
        include_evidence=not a.no_evidence,
    )
    print(json.dumps({k: res.get(k) for k in ("zip", "manifest_path", "size", "session_count", "tree_count", "warnings")},
                     ensure_ascii=False, indent=1))


def _cmd_poc(a):
    spec = json.load(open(a.spec, encoding="utf-8"))
    if a.severity:
        spec.setdefault("severity_self", a.severity)
    res = poc.build_poc(spec, a.out)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if res["errors"]:
        sys.exit(2)


def _cmd_writeup(a):
    fmts = {"md": ("md",), "docx": ("docx",), "both": ("md", "docx")}[a.format]
    res = writeup.generate(task_name=a.task or "", session=a.session, log_dir=a.log_dir,
                           out_dir=a.out_dir, title=a.title, model=a.model or "",
                           notes=a.notes or "", formats=fmts)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if not res.get("ok"):
        sys.exit(2)


def _cmd_selftest(a):
    from .selftest import run
    ok = run()
    sys.exit(0 if ok else 1)


def main(argv=None):
    p = argparse.ArgumentParser(prog="evidence", description="证据/审计快照/POC 工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("capture", help="截全屏并记录")
    c.add_argument("--label", default="")
    c.add_argument("--out-dir", default=None)
    c.add_argument("--region", type=int, nargs=4, default=None, metavar=("L", "T", "W", "H"))
    c.set_defaults(func=_cmd_capture)

    ls = sub.add_parser("list", help="列出今日证据")
    ls.add_argument("--out-dir", default=None)
    ls.set_defaults(func=_cmd_list)

    s = sub.add_parser("snapshot", help="导出审计快照 zip")
    s.add_argument("--label", default="")
    s.add_argument("--model", default="")
    s.add_argument("--notes", default="")
    s.add_argument("--out-dir", default=None)
    s.add_argument("--log-dir", action="append", default=None)
    s.add_argument("--tree-root", action="append", default=None)
    s.add_argument("--no-evidence", action="store_true")
    s.set_defaults(func=_cmd_snapshot)

    pc = sub.add_parser("poc", help="生成信创 POC docx")
    pc.add_argument("--spec", required=True, help="POC 规格 JSON 路径")
    pc.add_argument("--out", default=None)
    pc.add_argument("--severity", default=None)
    pc.set_defaults(func=_cmd_poc)

    wr = sub.add_parser("writeup", help="生成复盘 Writeup 初稿（md/docx）")
    wr.add_argument("--task", default="", help="题名（按题名目录找最新 session）")
    wr.add_argument("--session", default=None, help="直接指定 session_*.jsonl")
    wr.add_argument("--log-dir", default=None, help="题目 logs 目录（webui 同款）")
    wr.add_argument("--out-dir", default=None, help="输出目录（默认 EVIDENCE_DIR/writeups）")
    wr.add_argument("--title", default=None)
    wr.add_argument("--model", default="")
    wr.add_argument("--notes", default="")
    wr.add_argument("--format", choices=["md", "docx", "both"], default="both")
    wr.set_defaults(func=_cmd_writeup)

    st = sub.add_parser("selftest", help="自检（生成样例并校验）")
    st.set_defaults(func=_cmd_selftest)

    a = p.parse_args(argv)
    a.func(a)


if __name__ == "__main__":
    main()
