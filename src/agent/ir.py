"""应急响应 / 取证工具库：封装取证高频动作。

设计参照「萤火 yinghuo」的取证闭环（采集→异常识别→处置→报告）+ zero-lab skills
的「结论绑定证据」纪律。纯 Python、可单元测试。

IR 闭环：采集 → 识别异常 → 还原攻击链 → 溯源 → 报告（每步结论绑定证据）。

架构说明：与 awd.py 一样，本库是「可 import 的工具库」，供 Agent 通过
run_python 调用（如 `from agent.ir import extract_iocs`），保持「三工具少即是多」。
"""
import os
import re
import time


# ---------------------------------------------------------------------------
# 溯源：IOC 提取
# ---------------------------------------------------------------------------
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
DOMAIN_RE = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.IGNORECASE)
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
HASH_RE = re.compile(r"\b(?:[a-f0-9]{32}|[a-f0-9]{40}|[a-f0-9]{64})\b", re.IGNORECASE)


def extract_iocs(text: str) -> dict:
    """从文本提取 IOC 候选：IP / URL / 域名 / 邮箱 / hash。返回分类字典。

    注意：结果是「候选」而非「定论」，需结合上下文进一步确认（避免误报）。
    """
    text = text or ""
    return {
        "ip": sorted(set(IPV4_RE.findall(text))),
        "url": sorted(set(URL_RE.findall(text))),
        "domain": sorted(set(DOMAIN_RE.findall(text))),
        "email": sorted(set(EMAIL_RE.findall(text))),
        "hash": sorted(set(HASH_RE.findall(text))),
    }


# ---------------------------------------------------------------------------
# 识别异常：日志特征检测
# ---------------------------------------------------------------------------
_ANOMALY_PATTERNS = {
    "SQL注入": r"(?:union\s+select|or\s+1=1|--\+?|;\s*drop\s|sleep\s*\()",
    "XSS": r"<script|javascript:|onerror\s*=",
    "路径遍历": r"\.\./|\.\.\\|%2e%2e|%2f\.\.%2f",
    "命令注入": r"[;&|`]\s*(?:id|whoami|cat\s+/etc|curl|wget|nc\s)",
    "webshell访问": r"(?:eval|assert|shell_exec|system)\s*\(|cmd\.php|shell\.php|webshell",
    "暴力破解": r"(?:failed\s+password|authentication\s+failure|invalid\s+user)",
}
_ANOMALY_RE = {k: re.compile(v, re.IGNORECASE) for k, v in _ANOMALY_PATTERNS.items()}


def detect_log_anomalies(text: str) -> dict:
    """检测日志/流量文本中的可疑特征，返回 {类型: 命中次数}。"""
    hits = {}
    for name, rx in _ANOMALY_RE.items():
        found = rx.findall(text or "")
        if found:
            hits[name] = len(found)
    return hits


# ---------------------------------------------------------------------------
# 采集：文件时间线
# ---------------------------------------------------------------------------
def file_timeline(directory: str, top_n: int = 20, ext: str = None):
    """列出目录下最近修改的文件（mtime 降序）。

    用途：定位可疑新写入文件（webshell/后门常见特征：比赛期间刚被改/新建）。
    """
    entries = []
    for root, _, files in os.walk(directory):
        for fn in files:
            if ext and not fn.lower().endswith(ext):
                continue
            path = os.path.join(root, fn)
            try:
                mtime = os.path.getmtime(path)
            except OSError:
                continue
            entries.append((mtime, path))
    entries.sort(reverse=True)
    return [
        {"mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(m)), "path": p}
        for m, p in entries[:top_n]
    ]
