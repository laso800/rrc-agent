"""evidence selftest：不碰生产 src，全部产物落在 _staging/evidence-selftest-<时间>/。

覆盖：
1. Session JSONL sidecar（审计轨迹可解析）
2. snapshot：zip 生成、manifest 必填项、会话/工具轨迹/文件树非空
3. POC：正常 spec 生成 docx（披露行置顶、<20MB）；缺字段/缺截图时校验报错
4. capture：索引文件格式
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STAGING = os.path.join(ROOT, "_staging")
RUN_DIR = os.path.join(STAGING, f"evidence-selftest-{time.strftime('%Y%m%d_%H%M%S')}")

_PASSED = []
_FAILED = []


def check(name, fn):
    try:
        fn()
        _PASSED.append(name)
        print(f"PASS  {name}")
    except Exception as e:
        _FAILED.append((name, repr(e)))
        print(f"FAIL  {name}: {e!r}")


def _make_png(path, color=(30, 120, 200)):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (800, 450), color)
    d = ImageDraw.Draw(im)
    d.rectangle([40, 40, 760, 410], outline=(250, 250, 250), width=3)
    d.text((60, 60), "evidence selftest", fill=(255, 255, 255))
    im.save(path)


def test_session_jsonl():
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from agent.session import Session
    d = os.path.join(RUN_DIR, "session")
    s = Session(log_dir=d)
    s.log("user_task", "测试任务：验证 jsonl 轨迹")
    s.log("tool_call", {"name": "run_cmd", "args": {"command": "whoami"}})
    s.log("tool_result", "zhuanz")
    lines = [json.loads(x) for x in open(s.jsonl_path, encoding="utf-8") if x.strip()]
    assert len(lines) == 3, f"jsonl 行数 {len(lines)}"
    assert lines[1]["kind"] == "tool_call" and lines[1]["payload"]["name"] == "run_cmd"
    assert os.path.isfile(s.log_path)


def test_snapshot():
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from evidence import snapshot
    from agent.session import Session
    fake_logs = os.path.join(RUN_DIR, "fake_logs")
    os.makedirs(fake_logs)
    with open(os.path.join(fake_logs, "session_20261220_133000.log"), "w", encoding="utf-8") as f:
        f.write("\n[tool_call] 13:30:01\nwhoami\n")
    ss = Session(log_dir=fake_logs)
    ss.log("tool_call", {"name": "run_cmd", "args": {"command": "id"}})
    ss.log("tool_result", "uid=0(root)")
    fake_tree = os.path.join(RUN_DIR, "fake_tree")
    os.makedirs(os.path.join(fake_tree, "evidence", "20261220_1330"), exist_ok=True)
    _make_png(os.path.join(fake_tree, "evidence", "20261220_1330", "001_test.png"))
    with open(os.path.join(fake_tree, "agent.py"), "w", encoding="utf-8") as f:
        f.write("print('x')\n")
    with open(os.path.join(fake_tree, "run.bat"), "w", encoding="utf-8") as f:
        f.write("@echo off\n")
    res = snapshot.build_snapshot(log_dirs=[fake_logs], tree_roots=[fake_tree],
                                  out_dir=os.path.join(RUN_DIR, "snap"),
                                  label="selftest", model="ling-mini-2.0",
                                  include_evidence=False)
    assert res["warnings"] == [], res["warnings"]
    assert os.path.isfile(res["zip"]) and os.path.getsize(res["zip"]) > 0
    assert res["session_count"] >= 2 and res["tree_count"] >= 2
    with zipfile.ZipFile(res["zip"]) as z:
        names = z.namelist()
        assert "manifest.json" in names and "file-tree.json" in names, names
        manifest = json.loads(z.read("manifest.json").decode("utf-8"))
        jsonl = [n for n in names if n.endswith(".jsonl")]
        assert jsonl, "zip 内没有 jsonl 轨迹"
        trace = [json.loads(x) for x in z.open(jsonl[0]).read().decode("utf-8").splitlines() if x.strip()]
        tree_in_zip = json.loads(z.read("file-tree.json").decode("utf-8"))
    assert "tool" in manifest and manifest["tool"].get("name") and manifest["tool"].get("version"), manifest.get("tool")
    assert "created" in manifest and "session_count" in manifest and "tree_count" in manifest
    assert manifest["label"] == "selftest"
    assert any(t.get("kind") == "tool_call" for t in trace), trace
    assert "tool_trace" in manifest and manifest["tool_trace"]["messages"] > 0, manifest.get("tool_trace")
    assert len(tree_in_zip) >= 2, tree_in_zip


def test_poc():
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from evidence import poc
    img1 = os.path.join(RUN_DIR, "img1.png")
    img2 = os.path.join(RUN_DIR, "img2.png")
    _make_png(img1)
    _make_png(img2, (200, 60, 60))
    spec = {
        "title": "自检样例：达梦 DM8 弱口令导致未授权访问",
        "vuln_type": "身份认证缺陷",
        "severity_self": "中危",
        "affected": "达梦 DM8（自检样例，非真实目标）",
        "discovered_at": "2026-12-20 14:20",
        "env": "本地离线虚拟机 127.0.0.1:5236",
        "description": "自检样例：说明触发条件、入口与原理。靶机服务在未启用强口令策略时，攻击者可用默认口令登录并读取敏感数据。",
        "impact": "可读取数据库敏感信息并进一步横向。",
        "steps": [
            {"desc": "打开登录接口并输入默认口令", "screenshot": img1, "command": "curl -s http://127.0.0.1:5236/"},
            {"desc": "登录后读取敏感表数据", "screenshot": img2, "evidence": "select * from users;"},
        ],
        "evidence": "成功读取用户表 3 条记录，证明未授权访问成立。",
        "flag": "DASCTF{SELFTEST_ONLY}",
        "remediation": "修改默认口令，启用密码策略与登录审计。",
        "ai_used": True,
        "ai_discovered": True,
        "ai_generated": True,
        "tool_name": "RRC CTF Agent",
        "tool_version": "0.3.0-haihe",
        "model": "ling-mini-2.0",
        "submitted_at": "2026-12-20 15:00",
    }
    out = os.path.join(RUN_DIR, "poc", "POC_selftest.docx")
    res = poc.build_poc(spec, out)
    assert res["errors"] == [], res["errors"]
    assert os.path.getsize(out) > 0 and res["size_mb"] < 20
    from docx import Document
    doc = Document(out)
    head = "\n".join(p.text for p in doc.paragraphs[:4])
    assert "该漏洞使用 AI 工具发现" in head, head
    assert "该 POC 概念验证使用 AI 工具生成" in head, head
    assert "RRC CTF Agent" in head and "0.3.0-haihe" in head, head
    # 反向用例
    bad = dict(spec)
    bad.pop("tool_version")
    errs, _ = poc.validate_poc_spec(bad)
    assert any("tool_version" in e for e in errs), errs
    bad2 = {"title": "x", "vuln_type": "y", "affected": "z", "description": "d" * 40,
            "impact": "i", "steps": [{"desc": "没有截图的步骤"}], "remediation": "r"}
    errs2, _ = poc.validate_poc_spec(bad2)
    assert any("截图" in e for e in errs2), errs2


def test_capture_index():
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from evidence import capture
    entry = capture.capture(label="selftest", out_dir=os.path.join(RUN_DIR, "evidence"))
    assert os.path.isfile(entry["path"]), entry
    items = capture.list_evidence(os.path.join(RUN_DIR, "evidence"))
    assert any(it.get("file") == entry["file"] for it in items), items
    md = capture.index_markdown(os.path.join(RUN_DIR, "evidence"))
    assert "selftest" in md, md


def run():
    os.makedirs(RUN_DIR, exist_ok=True)
    print(f"selftest dir: {RUN_DIR}")
    checks = [
        ("Session JSONL 轨迹", test_session_jsonl),
        ("审计快照 zip/manifest/轨迹", test_snapshot),
        ("POC docx 生成与校验", test_poc),
        ("截图与证据索引", test_capture_index),
    ]
    for name, fn in checks:
        check(name, fn)
    print("-" * 50)
    print(f"PASS {len(_PASSED)}/{len(checks)}")
    if _FAILED:
        print("失败项：")
        for n, e in _FAILED:
            print(f"  - {n}: {e}")
        return False
    return True


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
