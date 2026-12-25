"""信创赛道 POC 文档生成（docx）。

按《海河工匠杯 2026 决赛规程》信创赛道的提交要求：
- 单个 docx，≤20MB；
- 若使用 AI 工具发现/生成，须在文档最前端标明工具名与版本；
- 必须包含有效验证过程与截图，否则 POC 无效。
本模块把结构化 POC 规格（含截图路径）渲染成 docx，并自检合规项。
"""
from __future__ import annotations

import os
import re
import time

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

MAX_DOCX_BYTES = 20 * 1024 * 1024  # 规程：单个文件上限 20M

_IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".gif")
REQUIRED_FIELDS = ("title", "vuln_type", "affected", "description", "impact", "steps", "remediation")


def validate_poc_spec(spec: dict) -> tuple[list, list]:
    """返回 (errors, warnings)。errors 非空时不应提交。"""
    errors, warnings = [], []
    for k in REQUIRED_FIELDS:
        if k == "steps":
            if not isinstance(spec.get(k), list) or not spec.get(k):
                errors.append("steps 为空：至少需要 1 个复现步骤")
        elif not str(spec.get(k) or "").strip():
            errors.append(f"缺少字段：{k}")
    steps = spec.get("steps") or []
    img_count = 0
    for i, s in enumerate(steps, 1):
        if not str(s.get("desc") or "").strip():
            errors.append(f"步骤 {i} 缺少描述")
        sp = s.get("screenshot")
        if sp:
            if not os.path.isfile(sp):
                errors.append(f"步骤 {i} 截图不存在：{sp}")
            elif not sp.lower().endswith(_IMG_EXT):
                errors.append(f"步骤 {i} 截图格式不支持：{sp}")
            else:
                img_count += 1
    if img_count == 0:
        errors.append("没有任何截图：规程要求 POC 必须提供验证过程与截图")
    if spec.get("ai_used", True):
        if not str(spec.get("tool_name") or "").strip():
            errors.append("ai_used=True 时必须填 tool_name")
        if not str(spec.get("tool_version") or "").strip():
            errors.append("ai_used=True 时必须填 tool_version（规程要求工具名称及版本）")
        if spec.get("ai_discovered") and not spec.get("ai_generated"):
            warnings.append("只标了 AI 发现、没标 AI 生成：若报告由 AI 生成请把 ai_generated 设为 true")
    if len(str(spec.get("description", ""))) < 30:
        warnings.append("漏洞描述偏短，建议补充触发条件与原理")
    return errors, warnings


def _set_cn_font(run, name="宋体", size=None, bold=False):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    if size:
        run.font.size = Pt(size)
    run.bold = bold


def _add_heading(doc, text, level=1):
    p = doc.add_heading("", level=level)
    run = p.add_run(text)
    _set_cn_font(run, "黑体", {1: 16, 2: 13}.get(level, 12), bold=True)
    return p


def _add_para(doc, text, bold=False, size=10.5):
    p = doc.add_paragraph()
    run = p.add_run(text)
    _set_cn_font(run, "宋体", size, bold=bold)
    return p


def _add_image(doc, path, width_cm=15.5):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    try:
        run.add_picture(path, width=Cm(width_cm))
    except Exception as e:
        _add_para(doc, f"[图片插入失败：{path} ({e})]", size=9)
        return False
    return True


def _disclosure_texts(spec: dict) -> list:
    texts = []
    if spec.get("ai_discovered"):
        t = (f"该漏洞使用 AI 工具发现（AI 工具：{spec.get('tool_name', '')} "
             f"v{spec.get('tool_version', '')}")
        if spec.get("model"):
            t += f"，模型：{spec['model']}"
        texts.append(t + "）")
    if spec.get("ai_generated"):
        texts.append(f"该 POC 概念验证使用 AI 工具生成（AI 工具：{spec.get('tool_name', '')} "
                     f"v{spec.get('tool_version', '')}）")
    return texts


def _render(spec: dict, images: dict | None = None) -> Document:
    images = images or {}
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

    # —— 最前端：AI 工具披露（规程硬性要求）——
    for t in _disclosure_texts(spec):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = p.add_run(t)
        _set_cn_font(run, "黑体", 11, bold=True)
        run.font.color.rgb = RGBColor(0xC0, 0x00, 0x00)

    # —— 标题 ——
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(str(spec.get("title", "漏洞 POC")))
    _set_cn_font(run, "黑体", 18, bold=True)
    _add_para(doc, f"提交时间：{spec.get('submitted_at') or time.strftime('%Y-%m-%d %H:%M')}", size=9)

    # —— 基本信息表 ——
    rows = [
        ("漏洞类型", spec.get("vuln_type", "")),
        ("漏洞等级", spec.get("severity_self") or "由赛方专家评定（本 POC 不自评）"),
        ("影响组件/版本", spec.get("affected", "")),
        ("发现时间", str(spec.get("discovered_at", ""))),
        ("复现环境", str(spec.get("env", ""))),
    ]
    table = doc.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    for k, v in rows:
        cells = table.add_row().cells
        cells[0].width = Cm(3.5)
        r0 = cells[0].paragraphs[0].add_run(k)
        _set_cn_font(r0, "黑体", 10, bold=True)
        r1 = cells[1].paragraphs[0].add_run(str(v))
        _set_cn_font(r1, "宋体", 10)
    doc.add_paragraph()

    _add_heading(doc, "一、漏洞概述", 2)
    for seg in re.split(r"\n+", str(spec.get("description", ""))):
        if seg.strip():
            _add_para(doc, seg.strip())

    _add_heading(doc, "二、影响范围", 2)
    for seg in re.split(r"\n+", str(spec.get("impact", ""))):
        if seg.strip():
            _add_para(doc, seg.strip())

    _add_heading(doc, "三、复现环境", 2)
    _add_para(doc, str(spec.get("env") or "见基本信息表"))

    _add_heading(doc, "四、复现步骤（含截图）", 2)
    for i, s in enumerate(spec.get("steps") or [], 1):
        _add_para(doc, f"步骤 {i}：{str(s.get('desc', '')).strip()}", bold=True)
        if s.get("command"):
            pc = doc.add_paragraph()
            run = pc.add_run(str(s["command"]))
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        sp = s.get("screenshot")
        if sp:
            sp2 = images.get(sp, sp)
            ok = _add_image(doc, sp2)
            if ok:
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                r = cap.add_run(f"图 {i}：{str(s.get('caption') or s.get('desc', ''))[:60]}")
                _set_cn_font(r, "楷体", 9)
        if s.get("note"):
            _add_para(doc, f"说明：{s['note']}", size=10)

    _add_heading(doc, "五、验证证据与结果", 2)
    for seg in re.split(r"\n+", str(spec.get("evidence", "") or "")):
        if seg.strip():
            _add_para(doc, seg.strip())
    if spec.get("flag"):
        _add_para(doc, f"得分 Flag：{spec['flag']}", bold=True)
    for i, it in enumerate(spec.get("extra_files") or [], 1):
        _add_para(doc, f"附件 {i}：{it.get('path', '')}（{it.get('desc', '')}）", size=10)

    _add_heading(doc, "六、修复建议", 2)
    for seg in re.split(r"\n+", str(spec.get("remediation", ""))):
        if seg.strip():
            _add_para(doc, seg.strip())

    _add_heading(doc, "七、AI 工具使用说明", 2)
    if spec.get("ai_used", True):
        _add_para(doc, f"本 POC 使用本地部署的 {spec.get('tool_name', '')} "
                       f"v{spec.get('tool_version', '')} 辅助完成，模型：{spec.get('model') or '(未填)'}；"
                       "全程未使用联网 AI 服务、云服务器或远程算力。")
        for t in _disclosure_texts(spec):
            _add_para(doc, "· " + t)
        if spec.get("ai_usage_detail"):
            _add_para(doc, str(spec["ai_usage_detail"]))
    else:
        _add_para(doc, "本 POC 未使用 AI 工具。")
    return doc


def _compress_images(spec: dict, tmp_dir: str) -> dict:
    """把过大的截图压成 JPEG（宽 ≤1600，质量 80），返回 {原路径: 新路径}。"""
    from PIL import Image

    os.makedirs(tmp_dir, exist_ok=True)
    mapping = {}
    for i, s in enumerate(spec.get("steps") or [], 1):
        sp = s.get("screenshot")
        if not sp or not os.path.isfile(sp):
            continue
        try:
            im = Image.open(sp).convert("RGB")
            if im.width > 1600:
                im = im.resize((1600, int(im.height * 1600 / im.width)))
            np = os.path.join(tmp_dir, f"step{i:02d}.jpg")
            im.save(np, "JPEG", quality=80, optimize=True)
            mapping[sp] = np
        except Exception:
            pass
    return mapping


def build_poc(spec: dict, out_path: str | None = None) -> dict:
    """生成 POC docx；返回 {path, size, size_mb, errors, warnings, images}。"""
    errors, warnings = validate_poc_spec(spec)
    if errors:
        return {"path": "", "size": 0, "size_mb": 0, "errors": errors, "warnings": warnings, "images": 0}

    safe = re.sub(r'[\\/:*?"<>| ]+', "_", str(spec.get("title", "poc")))[:40]
    out_path = out_path or os.path.join(
        os.environ.get("EVIDENCE_DIR") or os.path.join("logs", "evidence"),
        f"POC_{safe}_{time.strftime('%Y%m%d_%H%M%S')}.docx")
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)

    doc = _render(spec)
    doc.save(out_path)
    size = os.path.getsize(out_path)
    if size > MAX_DOCX_BYTES:
        warnings.append(f"初版 {size / 1024 / 1024:.1f}MB 超过 20MB，压缩截图后重试")
        mapping = _compress_images(spec, os.path.join(os.path.dirname(out_path), "_poc_tmp"))
        doc = _render(spec, images=mapping)
        doc.save(out_path)
        size = os.path.getsize(out_path)
    if size > MAX_DOCX_BYTES:
        errors.append(f"压缩后仍为 {size / 1024 / 1024:.1f}MB，超过规程 20MB 上限；请裁剪截图或拆分附件")

    img_count = sum(1 for s in spec.get("steps") or [] if s.get("screenshot"))
    return {"path": out_path, "size": size, "size_mb": round(size / 1024 / 1024, 2),
            "errors": errors, "warnings": warnings, "images": img_count}
