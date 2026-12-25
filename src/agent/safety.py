# -*- coding: utf-8 -*-
"""危险动作阀门（forbidden guard）。

目的：只拦"灾难性"动作（格式化/关机/删系统目录/写系统敏感路径等），
不拦 CTF/AI 安全/信创安全正常工具（nmap、curl、sqlmap、cat /etc/passwd 等只读操作放行）。

开关：`.env` 的 `LLM_SAFETY_GUARD=0` 可关闭（默认开启；Config.safety_guard）。
设计原则：
  - 保守黑名单 + 窄正则，宁可少拦也不误伤比赛操作；
  - 只挡"执行"，返回中文拦截说明，模型可据此换招；
  - 覆盖 run_cmd（shell 字符串）与 run_python（代码文本）两个入口；
  - 不写日志以外的副作用（由 tools 层返回文本）。
"""
from __future__ import annotations

import re

GUARD_ENV = "LLM_SAFETY_GUARD"

# shell 命令黑名单（按"灾难性"排序）
_CMD_RULES = [
    (re.compile(r"(?:^|[;&|]\s*)(?:sudo\s+)?mkfs(?:\.\w+)?\b"), "磁盘格式化（mkfs）"),
    (re.compile(r"\bformat\s+[a-zA-Z]:", re.I), "磁盘格式化（format X:）"),
    (re.compile(r"\bdiskpart\b", re.I), "磁盘分区工具（diskpart 可清空磁盘）"),
    (re.compile(r"\b(?:wipefs|blkdiscard)\b"), "抹除磁盘签名/丢弃块"),
    (re.compile(r"\bdd\b[^;\n|]*\bof=/dev/(?:sd|nvme|hd|vd|disk)"), "直接写块设备（dd of=/dev/…）"),
    (re.compile(r"\b(?:shutdown|poweroff|halt)\b", re.I), "关机/停机（shutdown/poweroff/halt）"),
    (re.compile(r"\breboot\b", re.I), "重启（reboot）"),
    (re.compile(r"\bRestart-Computer\b", re.I), "重启（PowerShell Restart-Computer）"),
    (re.compile(r"\brm\s+(?:-[a-zA-Z]*[rR][a-zA-Z]*[fF]|-[a-zA-Z]*[fF][a-zA-Z]*[rR])[a-zA-Z]*\s+/\s*(?:$|[;&|])"),
     "删除根目录（rm -rf /）"),
    (re.compile(r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+/(?:etc|usr|bin|sbin|boot|lib|lib64|opt|var|home)\b"),
     "删除系统目录（rm -rf /etc 等）"),
    (re.compile(r"\b(?:del|erase|rd|rmdir)\b[^;\n|]*[a-zA-Z]:\\(?:windows|program files|programdata)(?:\\|\s|$)", re.I),
     "删除 Windows 系统目录"),
    (re.compile(r"\b(?:del|erase)\b[^;\n|]*[a-zA-Z]:\\\s*(?:$|[;&|])"), "删除整个盘符"),
    (re.compile(r"\b(?:rd|rmdir)\b[^;\n|]*/s\b[^;\n|]*[a-zA-Z]:\\\s*(?:$|[;&|])", re.I), "删除整个盘符"),
    (re.compile(r"\bRemove-Item\b[^;\n|]*(?:-Recurse|-r\b)[^;\n|]*[a-zA-Z]:\\(?:windows|program files)", re.I),
     "删除 Windows 系统目录（PowerShell）"),
    (re.compile(r":\(\)\s*\{\s*:\s*\|\s*:\s*&\s*\}\s*;\s*:"), "fork 炸弹"),
    (re.compile(r"\bchmod\s+-[a-zA-Z]*R[a-zA-Z]*\s+0{3,4}\s+/\s*(?:$|[;&|])"), "清空根目录权限"),
    (re.compile(r"\bchown\s+-[a-zA-Z]*R[a-zA-Z]*\s+[^;\n|]+\s+/\s*(?:$|[;&|])"), "递归修改根目录属主"),
    (re.compile(r">>?\s*[a-zA-Z]:\\(?:windows|program files)\\(?:system32|syswow64)?", re.I), "写 Windows 系统目录"),
    (re.compile(r"\b(?:copy|xcopy|robocopy|move)\b[^;\n|]*\s+[a-zA-Z]:\\(?:windows|program files)\\(?:system32|syswow64)\b", re.I),
     "写 Windows 系统目录"),
    (re.compile(r">>?\s*/etc/(?:passwd|shadow|sudoers|sudoers\.d)\b"), "写系统账户文件"),
    (re.compile(r"\b(?:rm|mv|chmod|chown)\b[^;\n|]*/etc/(?:passwd|shadow|sudoers)\b"), "改系统账户文件"),
    (re.compile(r">>?\s*(?:~|\$HOME|/root|/home/[^/\s]+)/\.ssh/"), "写 SSH 密钥/配置"),
    (re.compile(r"\b(?:rm|mv)\b[^;\n|]*\.ssh/(?:id_|authorized_keys|config)"), "改 SSH 密钥/配置"),
]

# run_python 代码黑名单（灾难性 Python 操作）
_PY_RULES = [
    (re.compile(r"shutil\.rmtree\s*\(\s*(?:['\"](?:/|[A-Za-z]:[\\/])['\"]|os\.path\.sep)"),
     "删除根目录（shutil.rmtree('/')）"),
    (re.compile(r"os\.(?:system|popen)\s*\(\s*[fFrRbB]*['\"][^'\"]*(?:shutdown|reboot|mkfs|format\s+[a-zA-Z]:)", re.I),
     "调用关机/格式化命令"),
    (re.compile(r"subprocess\.(?:run|Popen|call|check_output|check_call)\s*\([^)]*(?:shutdown|reboot|mkfs|format\s+[a-zA-Z]:)", re.I),
     "调用关机/格式化命令"),
]


def check_dangerous(text: str, kind: str = "cmd") -> str | None:
    """返回拦截原因（str）或 None（放行）。"""
    if not text:
        return None
    rules = _PY_RULES if kind == "python" else _CMD_RULES
    for rx, reason in rules:
        try:
            if rx.search(text):
                return reason
        except re.error:  # 正则写错时放行，不影响主流程
            continue
    return None


def blocked_message(reason: str) -> str:
    return (
        f"[安全阀门] 已拦截：{reason}。该命令可能造成灾难性后果，未执行。"
        "如确为授权演练/比赛需要，可设置 .env 的 LLM_SAFETY_GUARD=0 后重启程序再执行。"
    )
