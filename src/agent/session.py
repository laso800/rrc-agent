"""会话状态与日志：记录 messages 与每一步。

Phase 1 只做最简落地：内存保留 messages + 每步写日志文件。
Phase 2 在此扩展为 PTT 任务树（参照 PentestGPT）/ CHAP 上下文交接（参照 marvang/ctf-agent），
用 JSON/SQLite 持久化「测过什么、成功什么、还剩什么」，解决长会话上下文丢失。
"""
import json
import os
import re
import time


def _sanitize_name(name):
    """题目名转安全文件夹名（去除 Windows 非法字符）。"""
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("._")[:60] or "unnamed"


class Session:
    def __init__(self, log_dir: str = "logs", task_name: str = None):
        if task_name:
            log_dir = os.path.join(log_dir, _sanitize_name(task_name))
        os.makedirs(log_dir, exist_ok=True)
        self.messages: list = []
        self.steps: list = []
        self.log_dir = log_dir
        ts = time.strftime("%Y%m%d_%H%M%S")
        self.log_path = os.path.join(log_dir, f"session_{ts}.log")
        # 结构化 sidecar：供比赛审计快照（evidence.snapshot）解析工具轨迹
        self.jsonl_path = os.path.join(log_dir, f"session_{ts}.jsonl")

    def log(self, kind: str, payload):
        entry = {"ts": time.time(), "kind": kind, "payload": payload}
        self.steps.append(entry)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(f"\n[{kind}] {time.strftime('%H:%M:%S')}\n")
            if isinstance(payload, str):
                f.write(payload + "\n")
            else:
                f.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        try:
            with open(self.jsonl_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        except OSError:
            pass  # 日志失败不能影响主流程
