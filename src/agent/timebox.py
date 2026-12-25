"""T6 时间盒：单题 wall-clock 上限 + 最大尝试次数（默认 600s / 3 次）。

设计依据：No.3/LEAD-工程T4-T5设计-2026-12-12.md
- wall-clock 由 Timebox 计时（time.monotonic，不可重置）；Agent._solve_impl
  每轮开始（紧挨 stop_check 之后）检查，到期即：保存黑板 state、写 finish 日志、
  返回 {"ok": False, "timed_out": True, ...}（attempt 复盘照常落盘，failure_class=timeout）。
- WebUI 单题 / 批量 / 赛马都走同一 Agent 主循环 → 共用同一时间盒。
- 最大尝试次数：MAX_ATTEMPTS（默认 3，即首次 + 最多 2 次「再试一次」）；
  WebUI /api/retry 在已有复盘数 >= 上限时拒绝（HTTP 400）。
- 环境变量：TASK_TIMEOUT_S=0 关闭 wall-clock；缺省/非法回退 600；MAX_ATTEMPTS>=1。
"""
from __future__ import annotations

import os
import time

DEFAULT_TIMEOUT_S = 600
DEFAULT_MAX_ATTEMPTS = 3


def env_int(name: str, default: int) -> int:
    """读整数环境变量：空值/非法值回退默认（与 config._env_int 一致）。"""
    try:
        raw = os.environ.get(name, "")
        return int(raw) if str(raw).strip() else default
    except (TypeError, ValueError):
        return default


def timeout_from_env() -> int:
    """单题 wall-clock 上限（秒）；0=不限时；默认 600。"""
    return max(0, env_int("TASK_TIMEOUT_S", DEFAULT_TIMEOUT_S))


def max_attempts_from_env() -> int:
    """同题最大尝试次数（含首次）；至少 1；默认 3。"""
    return max(1, env_int("MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS))


class Timebox:
    """单题 wall-clock 计时器；limit_s<=0 表示不限时。"""

    def __init__(self, limit_s=DEFAULT_TIMEOUT_S, clock=None):
        try:
            limit = float(limit_s)
        except (TypeError, ValueError):
            limit = float(DEFAULT_TIMEOUT_S)
        self.limit_s = max(0.0, limit)
        self._clock = clock or time.monotonic
        self.started = self._clock()

    def elapsed(self) -> float:
        return max(0.0, self._clock() - self.started)

    def remaining(self):
        if self.limit_s <= 0:
            return None
        return max(0.0, self.limit_s - self.elapsed())

    def expired(self) -> bool:
        return self.limit_s > 0 and self.elapsed() >= self.limit_s

    def describe(self) -> str:
        if self.limit_s <= 0:
            return "不限时"
        return "%.0fs/%.0fs（剩 %.0fs）" % (
            self.elapsed(), self.limit_s, self.remaining() or 0.0)


def timeout_result(steps: int, findings, facts, limit_s: float, elapsed_s: float) -> dict:
    """时间盒到期时的 solve 返回（与普通 result 同构，多 timed_out/elapsed_s）。"""
    msg = ("时间盒到期（已用 %.0fs ≥ 上限 %.0fs）：已暂停并保存黑板；建议先换题，"
           "稍后点「再试一次（读复盘）」继续（会注入本次复盘）。"
           % (elapsed_s, limit_s))
    return {"ok": False, "timed_out": True, "thought": msg, "steps": steps,
            "findings": list(findings or []), "facts": list(facts or []),
            "elapsed_s": round(elapsed_s, 1)}
