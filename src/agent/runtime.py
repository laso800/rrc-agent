"""运行目录（RUNTIME_DIR）：把日志/临时/flag/附件/归档移出 src。

设计：
- `RUNTIME_DIR` 为空：完全保持旧行为（src/logs、src/temp_work、src/flags.txt、src/uploads、src/archive）。
- `RUNTIME_DIR=D:\\RRC-runtime`：按 `RUNTIME_DIR/<比赛>/` 隔离。
- 题目目录：`<比赛>/challenges/<id>_<名称>/`，内含 logs/temp_work/state.json。
"""
import os

from .session import _sanitize_name


def runtime_root(config) -> str:
    """返回 RUNTIME_DIR 绝对路径；未设置返回空串（旧模式）。"""
    root = (getattr(config, "runtime_dir", "") or "").strip()
    if not root:
        return ""
    return os.path.abspath(root)


def contest_key(config) -> str:
    """当前比赛目录名（安全化）；未设置时用 default。"""
    return _sanitize_name(getattr(config, "runtime_contest", "") or "default")


def contest_dir(config) -> str:
    """当前比赛根目录；旧模式返回空串。"""
    root = runtime_root(config)
    if not root:
        return ""
    d = os.path.join(root, contest_key(config))
    os.makedirs(d, exist_ok=True)
    return d


def challenges_file(config) -> str:
    d = contest_dir(config)
    return os.path.join(d, "challenges.json") if d else ""


def uploads_dir(config) -> str:
    d = contest_dir(config)
    return os.path.join(d, "uploads") if d else ""


def archive_dir(config) -> str:
    d = contest_dir(config)
    return os.path.join(d, "archive") if d else ""


def flags_file(config) -> str:
    d = contest_dir(config)
    return os.path.join(d, "flags.txt") if d else ""


def challenge_dir(config, cid=None, name=None) -> str:
    """题目目录：<比赛>/challenges/<id>_<名称>/；旧模式返回空串。

    cid 为空（CLI/目录批量）时只用安全化名称。
    """
    d = contest_dir(config)
    if not d:
        return ""
    if cid:
        folder = "%s_%s" % (cid, _sanitize_name(name or cid))
    else:
        folder = _sanitize_name(name or "task")
    p = os.path.join(d, "challenges", folder)
    os.makedirs(p, exist_ok=True)
    return p


def challenge_paths(config, cid=None, name=None) -> dict:
    """返回单题的 work_dir/log_dir/state_path/challenge_dir；旧模式返回空 dict。"""
    cd = challenge_dir(config, cid=cid, name=name)
    if not cd:
        return {}
    logs = os.path.join(cd, "logs")
    temp = os.path.join(cd, "temp_work")
    os.makedirs(logs, exist_ok=True)
    os.makedirs(temp, exist_ok=True)
    return {
        "challenge_dir": cd,
        "log_dir": logs,
        "work_dir": temp,
        "state_path": os.path.join(cd, "state.json"),
    }


def job_log_dir(config) -> str:
    d = contest_dir(config)
    if not d:
        return ""
    p = os.path.join(d, "logs", "jobs")
    os.makedirs(p, exist_ok=True)
    return p
