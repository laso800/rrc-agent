"""Web 工作台 v2：题目管理 + 附件绑定 + 一键求解 + flag 提取（纯标准库，零新依赖）。

用法：
    python webui.py
    浏览器打开 http://127.0.0.1:18080  （可用 src/.env 的 WEBUI_PORT 覆盖）

功能：
    1. 题目管理：新建/编辑/删除题目（分类手填可空白、描述、多附件）
    2. 附件绑定：每个题目独立目录 src/uploads/<题目id>/，互不搞混
    3. 一键求解：后台线程跑 Agent（真实调用 DeepSeek，会烧 API 额度）
    4. 实时日志 + flag 自动提取到输出框（一键复制）

安全：默认只绑定 127.0.0.1，仅本机可访问。
"""
import base64
import contextlib
import json
import os
import re
import shutil
import sys
import threading
import time

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent.config import Config  # noqa: E402
from agent.agent import Agent  # noqa: E402
from agent.awd import extract_flags  # noqa: E402
from agent.session import _sanitize_name  # noqa: E402  # 归档目录名与日志目录名保持一致
from agent.tools import work_dir_for  # noqa: E402  # 临时产物目录，归档时并入
from agent import runtime  # noqa: E402
from agent import attempts  # noqa: E402  # T4「再试一次」：读取该题历史复盘

SRC = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(SRC, "assets")
PLAYBOOK_DIR = os.path.join(ASSETS_DIR, "playbooks")
# 启动即加载 .env，使 WEBUI_TOKEN / WEBUI_HOST / WEBUI_PORT 可从 .env 读取
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(SRC, ".env"))
except ImportError:
    pass
# 默认端口 18080：2026-12-19 起从 8080 改为 18080 —— 当时 8080 落在 Windows 动态保留段
# （netsh interface ipv4 show excludedportrange protocol=tcp → 7986–8185），bind 报 WinError 10013。
# 可用 src/.env 的 WEBUI_PORT=xxxxx 覆盖（contest_start/stop/preflight 都读同一个键）。
PORT = int(os.getenv("WEBUI_PORT", "18080"))
HOST = os.getenv("WEBUI_HOST", "127.0.0.1")  # 监听地址：默认仅本机；内网穿透时设 0.0.0.0
TOKEN = os.getenv("WEBUI_TOKEN", "")  # 访问口令：为空则不启用鉴权
RUNTIME_DIR = os.getenv("RUNTIME_DIR", "").strip()
CURRENT_CONTEST = _sanitize_name(os.getenv("RUNTIME_CONTEST", "") or "default") if RUNTIME_DIR else ""
DATA_FILE = os.path.join(SRC, "challenges.json")  # 旧模式
UPLOAD_DIR = os.path.join(SRC, "uploads")  # 旧模式

# 运行目录选择持久化（RUNTIME_DIR 下）
if RUNTIME_DIR:
    _sel_file = os.path.join(RUNTIME_DIR, "current_contest.txt")
    if os.path.exists(_sel_file):
        try:
            with open(_sel_file, encoding="utf-8") as f:
                CURRENT_CONTEST = _sanitize_name(f.read().strip() or CURRENT_CONTEST)
        except OSError:
            pass
    CURRENT_CONTEST = CURRENT_CONTEST or "default"

jobs = {}  # job_id -> {status, log_path, result, thread}
_job_seq = 0
_lock = threading.Lock()
_stdout_lock = threading.Lock()  # 批量/赛马任务串行执行（print 重定向是进程级的）


def _runtime_cfg():
    """只用于路径计算的轻量对象（不读 Key，不调 LLM，也不依赖 Config 构造）。"""
    from types import SimpleNamespace
    return SimpleNamespace(runtime_dir=RUNTIME_DIR, runtime_contest=CURRENT_CONTEST)


def _data_file():
    p = runtime.challenges_file(_runtime_cfg())
    return p or DATA_FILE


def _uploads_root():
    return runtime.uploads_dir(_runtime_cfg()) or UPLOAD_DIR


def _archive_root():
    return runtime.archive_dir(_runtime_cfg()) or os.path.join(SRC, "archive")


def _flags_file():
    return runtime.flags_file(_runtime_cfg()) or os.path.join(SRC, "flags.txt")


def _challenge_dir(c):
    """题目运行目录：优先记录里的相对路径；否则按 id_名称 计算。"""
    cfg = _runtime_cfg()
    if not RUNTIME_DIR:
        return ""
    rel = (c or {}).get("runtime_dir") or ""
    if rel:
        p = os.path.join(runtime.contest_dir(cfg), rel)
        os.makedirs(p, exist_ok=True)
        return p
    return runtime.challenge_dir(cfg, (c or {}).get("id"), (c or {}).get("name"))


def _challenge_paths(c):
    """返回 Agent 需要的 work_dir/log_dir/state_path；旧模式返回空 dict。"""
    cd = _challenge_dir(c)
    if not cd:
        return {}
    logs = os.path.join(cd, "logs")
    temp = os.path.join(cd, "temp_work")
    os.makedirs(logs, exist_ok=True)
    os.makedirs(temp, exist_ok=True)
    return {"challenge_dir": cd, "log_dir": logs, "work_dir": temp,
            "state_path": os.path.join(cd, "state.json")}


def _agent_paths(paths):
    """过滤出 Agent 接受的参数。"""
    return {k: paths.get(k) for k in ("work_dir", "log_dir", "state_path") if paths.get(k)}


def _ensure_runtime_meta(c):
    """给题目记录补 runtime_dir（相对比赛目录），保证改名后路径不漂。"""
    if not RUNTIME_DIR or not c:
        return
    cd = _challenge_dir(c)
    if cd and not c.get("runtime_dir"):
        base = runtime.contest_dir(_runtime_cfg())
        c["runtime_dir"] = os.path.relpath(cd, base).replace("\\", "/")
    if cd:
        # 建题即建 logs/temp_work，路径可见、归档时不用再猜
        os.makedirs(os.path.join(cd, "logs"), exist_ok=True)
        os.makedirs(os.path.join(cd, "temp_work"), exist_ok=True)


# 运行目录里的非「比赛」目录（证据/快照为比赛辅助产物，不能当比赛切换）
_RESERVED_RUNTIME_DIRS = {"evidence", "audit_snapshots", "logs"}


def _attempts_path_for(c):
    """题目历史复盘文件路径（与 Agent._attempts_file 的推导一致；只读、不建目录）。"""
    if not RUNTIME_DIR or not c:
        return ""
    paths = _challenge_paths(c)
    if not paths:
        return ""
    state_dir = os.path.dirname(paths["state_path"])
    key = attempts.attempt_key(c.get("name") or c.get("id") or "", c.get("description") or "")
    return os.path.join(state_dir, "attempts", _sanitize_name(key) + ".attempts.jsonl")


def _attempts_count(c):
    p = _attempts_path_for(c)
    return attempts.count_reviews(p) if p else 0


def _max_attempts():
    """T6：同题最大尝试次数（含首次）；读 .env 的 MAX_ATTEMPTS，默认 3。"""
    try:
        return max(1, int((os.getenv("MAX_ATTEMPTS") or "3").strip()))
    except (TypeError, ValueError):
        return 3


def _list_contests():
    if not RUNTIME_DIR or not os.path.isdir(RUNTIME_DIR):
        return []
    out = []
    for name in sorted(os.listdir(RUNTIME_DIR)):
        p = os.path.join(RUNTIME_DIR, name)
        if os.path.isdir(p) and not name.startswith(".") and name not in _RESERVED_RUNTIME_DIRS:
            out.append(name)
    return out


def _switch_contest(name):
    global CURRENT_CONTEST
    if not RUNTIME_DIR:
        return False
    if name in _RESERVED_RUNTIME_DIRS:
        return False
    name = _sanitize_name(name or "default")
    os.makedirs(os.path.join(RUNTIME_DIR, name), exist_ok=True)
    CURRENT_CONTEST = name
    try:
        with open(os.path.join(RUNTIME_DIR, "current_contest.txt"), "w", encoding="utf-8") as f:
            f.write(name)
    except OSError:
        pass
    return True


def _has_running_jobs():
    return any(j.get("status") == "running" and not j.get("stopped") for j in jobs.values())


# ---------------------------------------------------------------------------
# 题目存储
# ---------------------------------------------------------------------------
def load_challenges():
    p = _data_file()
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            d = json.load(f)
        items = d.get("challenges", [])
        for c in items:
            c.setdefault("status", "new")  # 旧数据兼容
        return items
    return []


def save_challenges(items):
    p = _data_file()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"challenges": items}, f, ensure_ascii=False, indent=2)


def next_id(items):
    seq = 0
    for c in items:
        s = str(c.get("id", "")).replace("c", "")
        if s.isdigit():
            seq = max(seq, int(s))
    # 已归档目录也用掉了 ID：新题不得重用，否则新题归档会覆盖历史留痕。
    # 归档目录名可能是 name（新）或 c<数字>（旧），统一从 challenge.json 读 id 兜底。
    adir = _archive_root()
    if os.path.isdir(adir):
        for name in os.listdir(adir):
            d = os.path.join(adir, name)
            if not os.path.isdir(d):
                continue
            cj = os.path.join(d, "challenge.json")
            old_id = name
            if os.path.exists(cj):
                try:
                    with open(cj, encoding="utf-8") as f:
                        old_id = json.load(f).get("id") or name
                except (OSError, ValueError):
                    pass
            s = str(old_id).replace("c", "")
            if s.isdigit():
                seq = max(seq, int(s))
    return "c%d" % (seq + 1)


def find_challenge(items, cid):
    for c in items:
        if c.get("id") == cid:
            return c
    return None


def upload_dir_of(cid):
    return os.path.join(_uploads_root(), cid)


def _brief_listing(root, max_top=10, max_sub=8):
    """给已预解压目录生成一行紧凑结构（顶层 + 一层子目录），省掉 Agent 的 ls 步数。"""
    def _names(p):
        try:
            return sorted(os.listdir(p))
        except OSError:
            return []

    top = _names(root)
    parts = []
    for n in top[:max_top]:
        p = os.path.join(root, n)
        if os.path.isdir(p):
            sub = _names(p)
            inner = [s + "/" if os.path.isdir(os.path.join(p, s)) else s for s in sub[:max_sub]]
            if len(sub) > max_sub:
                inner.append("…共%d项" % len(sub))
            parts.append("%s/[%s]" % (n, ", ".join(inner)) if inner else n + "/[]")
        else:
            parts.append(n)
    if len(top) > max_top:
        parts.append("…共%d项" % len(top))
    return "; ".join(parts)


def _cloud_runtime_now():
    """当前是否云端运行（决定本地专用内容是否注入 prompt）。"""
    m = (os.environ.get("AGENT_MODE") or "").strip().lower()
    if m == "cloud":
        return True
    if m == "local":
        return False
    return not any(h in (os.environ.get("LLM_BASE_URL") or "") for h in ("127.0.0.1", "localhost", "11434"))


def build_challenge_text(c, type_hint=None):
    """把题目拼成喂给 Agent 的文本（含附件绝对路径）。

    type_hint: 人工在 WebUI「专项提示」里选定的题型卡 id（也可用 challenge["type_hint"]）。
               未选 / 未知 id → 不注入，完全走原通用流程。
    """
    cat = (c.get("category") or "").strip() or "misc"
    lines = ["这是一道%s题。" % cat, "", "题目描述：", (c.get("description") or "").strip() or "（见附件）"]
    files = c.get("files") or []
    if files:
        lines += ["", "附件（本机绝对路径，直接读取分析）："]
        for fn in files:
            lines.append("- " + os.path.join(upload_dir_of(c["id"]), fn))
    # 已预解压目录（WebUI 上传 zip 时自动解压 / 点「解压 zip 附件」）：Agent 直接读，省掉自己解压的步数
    try:
        _udir = upload_dir_of(c["id"])
        _unpacked = sorted(d for d in os.listdir(_udir)
                           if d.startswith("unpacked_") and os.path.isdir(os.path.join(_udir, d))) if os.path.isdir(_udir) else []
    except OSError:
        _unpacked = []
    if _unpacked:
        lines += ["", "已预解压好的目录（可直接读取；无需再解压）："]
        for _d in _unpacked:
            _p = os.path.join(_udir, _d)
            try:
                _cnt = sum(len(fs) for _, _, fs in os.walk(_p))
            except OSError:
                _cnt = 0
            lines.append("- %s（%d 个文件；目录结构：%s）" % (_p, _cnt, _brief_listing(_p)))
    # 通用题型路由：只按附件源码里的通用特征粗分类（不绑定任何具体题目/文件名/flag）。
    # 低配模型读完 run.py 后常把「有 model.pth」直接当权重隐写题，忽略源码里更明确的判定条件。
    _route = _source_route_hint([os.path.join(_udir, _d) for _d in _unpacked])
    if _route:
        lines += _route
    # 无本地附件（如只有靶机地址的题）：明确告诉模型不要找本地目录/附件，直接对靶机实操。
    # 12-19 联网测试：题面已写「无本地目录」，模型仍花 2 轮 list_dir 找本地目录，还因「缺附件」提前 finish。
    if not files and not _unpacked:
        _t0 = (c.get("target") or "").strip()
        if _t0:
            lines += ["", "⚠ 本题没有本地附件（无本地目录）：不要调用 list_dir / read_file 去找本地文件或附件；"
                           "直接按下面「靶机地址」用 run_cmd / run_python 发起请求与实操，从返回结果继续。"]
        else:
            lines += ["", "（本题没有本地附件：按题面要求直接作答或 finish，不必查找本地文件。）"]
    # 用户已确认错误的 flag：压成一行省上下文；"错误"两字供否定词提取命中
    _wf = [str(x).strip() for x in (c.get("wrong_flags") or []) if str(x).strip()]
    if _wf:
        lines += ["", "【已确认错误，禁止提交，换前缀也无效】" + "、".join(_wf)]
    target = (c.get("target") or "").strip()
    if target:
        lines += ["", "靶机地址：", target]
    # 注意：不要写 "flag{...}" 这种占位示例，否则会被 flag 提取误当成真 flag
    _req_prefix = ""
    try:
        import re as _re2
        _mm2 = _re2.search(r"([A-Za-z][A-Za-z0-9_]{1,20})\s*\{\s*\}", (c.get("description") or ""))
        if _mm2:
            _req_prefix = _mm2.group(1)
    except Exception:
        _req_prefix = ""
    if _req_prefix:
        lines += ["", "flag 格式：题面要求必须使用 %s{} 前缀（原样使用此前缀，不要用别的前缀）。" % _req_prefix]
    else:
        lines += ["", "flag 格式：以题目要求为准，原样提交。"]
    # 专项提示（题型卡）：只有人工显式选择才注入；未选 / 未知 id → 不注入，保留通用流程
    # 云端模式（AGENT_MODE=cloud）忽略题型卡：云端固定用完整版 CTF_PROMPT，不注入本地专项提示（12-26 确认）
    _th = str(type_hint if type_hint is not None else (c.get("type_hint") or "")).strip()
    if _th and not _cloud_runtime_now():
        try:
            from agent import type_hints as _type_hints
            _th_block = _type_hints.hint_block(_th)
        except Exception:  # noqa: BLE001
            _th_block = ""
        if _th_block:
            lines += ["", _th_block]
    return "\n".join(lines)


_ROUTE_TEXT_EXTS = (".py", ".txt", ".md", ".sh", ".json", ".c", ".cpp", ".h", ".js")
_ROUTE_MAX_FILE = 200_000


def _read_unpacked_text(unpacked):
    """拼接预解压目录里的小文本文件（≤200KB/个）；失败忽略。"""
    chunks = []
    for d in unpacked or []:
        for root, _, fs in os.walk(d):
            for fn in fs:
                if os.path.splitext(fn)[1].lower() not in _ROUTE_TEXT_EXTS:
                    continue
                p = os.path.join(root, fn)
                try:
                    if os.path.getsize(p) > _ROUTE_MAX_FILE:
                        continue
                    with open(p, encoding="utf-8", errors="ignore") as f:
                        chunks.append(f.read())
                except OSError:
                    continue
    return "\n".join(chunks)[:200_000]


def _source_route_hint(unpacked):
    """按附件源码的通用特征给「题型大类」提示（非题目专属；不确定时返回 []）。

    纯关键词组合的粗分类：如「分类器概率输出（softmax/pred/置信度）+ 像素差/扰动」
    → 对抗样本方向；「hint.py + 长度/字符表 + 权重/邻接」→ 权重隐写方向。
    不包含固定题目的路径、flag 或答案，模型可据实际源码纠正。
    """
    try:
        low = _read_unpacked_text(unpacked).lower()
    except Exception:
        return []
    if not low:
        return []
    tips = []
    _prob = any(k in low for k in ("softmax", "pred[", "pred[0]", "logits", "confidence", "置信度"))
    _pix = any(k in low for k in ("pixel", "像素", "different_pixel", "perturb", "扰动"))
    if _prob and _pix:
        tips.append(
            "源码同时出现「分类器概率输出（softmax/pred/置信度）」与「像素/元素差异（扰动预算）」→ "
            "属于【对抗样本—白盒梯度攻击】大类。建议下一步：search_skill(\"对抗样本 梯度\") → "
            "read_file 读返回章节 → 按文档构造对抗样本并复验，再按题面方式提交。"
        )
    _has_hint = any(os.path.exists(os.path.join(d, "hint.py")) for d in (unpacked or []))
    _chars = any(k in low for k in ("字符表", "字符集", "候选字符", "charset", "flag 长度", "flag长度"))
    _w = any(k in low for k in ("weight", "权重", "adjacency", "邻接"))
    if _has_hint and _chars and _w and not tips:
        tips.append(
            "存在 hint.py 且源码出现「flag 长度/字符表 + 权重/邻接」→ 属于【模型权重隐写】大类。"
            "建议下一步：search_skill(\"模型权重 隐写\") → read_file 读返回章节 → 按文档提取。"
        )
    # 提交协议是通用特征（不是题目专属）：源码用 input()/print() 或 socket 收发文本
    # → 靶机是原始 TCP 服务。v5 独立测验里模型自己猜 http://host:port/predict，空转 4 步。
    _stream = ("input(" in low and "base64" in low) or ("socket" in low and ("send" in low or "recv" in low))
    if _stream:
        tips.append(
            "源码用 input()/print() 或 socket 收发文本（如一行 base64）→ 靶机是原始 TCP 服务（不是 HTTP）："
            "用 socket.create_connection((host, port)) 先收 banner，再按 run.py 的 input() 格式按行发送；"
            "不要假设 http://.../predict 之类的接口。"
        )
    if not tips:
        return []
    return ["", "【题型线索（系统按附件源码通用特征自动判别，不是题目答案；若与源码不符以源码为准）】"] + ["- " + t for t in tips]


def _coder_work_dir():
    """代码助手窗口的运行目录：RUNTIME_DIR 下的隐藏目录 .coder（不计入比赛列表）。"""
    base = RUNTIME_DIR or os.path.join(SRC, "..", "temp_work")
    d = os.path.join(base, ".coder")
    os.makedirs(d, exist_ok=True)
    return d


def log_tail(path, n=100):
    if not path or not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="ignore") as f:
        return "".join(f.readlines()[-n:])


def run_job(job_id, cid):
    try:
        jobs.setdefault(job_id, {})["cid"] = cid  # 关联题目（归档留痕用）
        with _lock:
            items = load_challenges()
            c = find_challenge(items, cid)
        if c is None:
            jobs.setdefault(job_id, {})["status"] = "error"
            jobs[job_id]["result"] = {"error": "题目不存在"}
            return
        cfg = Config.from_env()
        cfg.runtime_dir = RUNTIME_DIR
        cfg.runtime_contest = CURRENT_CONTEST
        if RUNTIME_DIR:
            cfg.flag_file = _flags_file()
        # flag 自动兜底模式：优先用前端传来的选择；未指定时按题型自动判断
        mode = jobs.get(job_id, {}).get("flag_mode")
        if mode:
            cfg.flag_mode = mode
        elif (c.get("category") or "").strip() in ("渗透", "渗透测试", "应急", "应急响应"):
            # 渗透/应急类是多 flag 长线题，默认记录不停（不做单题即停）
            cfg.flag_mode = "record"
        # 专项提示（题型卡）：优先取本次 job 的显式选择，否则沿用题目记录里保存的选择
        th = jobs.get(job_id, {}).get("type_hint")
        if th is None:
            th = c.get("type_hint") or ""
        # 提示词选项（按赛制分类的本地瘦身提示词 / 完整版）：本次 job 优先，否则沿用题目记录
        ps = jobs.get(job_id, {}).get("prompt_set")
        if ps is None:
            ps = c.get("prompt_set") or ""
        task_name = c.get("name") or c["id"]
        paths = _challenge_paths(c)
        _ensure_runtime_meta(c)
        agent = Agent(cfg, task_name=task_name, prompt_set=ps,
                      stop_check=lambda: jobs.get(job_id, {}).get("stopped", False),
                      **_agent_paths(paths))
        # 立即暴露日志路径：solve 是阻塞的，若不提前设置，前端在解题过程中读不到实时日志
        jobs[job_id]["log_path"] = agent.session.log_path
        result = agent.solve(build_challenge_text(c, type_hint=th))
        jobs[job_id]["status"] = "done"
        jobs[job_id]["result"] = result
        # 日志路径持久化到题目记录：webui 重启后归档仍能找回全部日志（留痕不丢）
        # 独立 try：持久化失败不能废掉已算完的解题结果
        try:
            with _lock:
                items = load_challenges()
                c2 = find_challenge(items, cid)
                if c2 is not None:
                    _ensure_runtime_meta(c2)
                    c2.setdefault("jobs", [])
                    c2["jobs"].append({"log": agent.session.log_path,
                                       "model": cfg.model,
                                       "time": time.strftime("%Y-%m-%d %H:%M"),
                                       "ok": result.get("ok"),
                                       "steps": result.get("steps"),
                                       "thought": result.get("thought"),
                                       "facts": result.get("facts", [])})
                    save_challenges(items)
        except Exception as e:  # noqa: BLE001
            print("[警告] 日志路径持久化失败（不影响解题结果）：%s" % e)
    except Exception as e:  # noqa: BLE001
        jobs.setdefault(job_id, {})["status"] = "error"
        jobs[job_id]["result"] = {"error": str(e), "hint": self_help(str(e))}


def run_job_all(job_id, workers):
    """批量求解：只解 status!=solved 的题目（已解的不重解，省额度）。"""
    try:
        with _lock:
            items = [c for c in load_challenges() if c.get("status") != "solved"]
        if not items:
            jobs.setdefault(job_id, {})["status"] = "error"
            jobs[job_id]["result"] = {"error": "没有未完成的题目"}
            return
        from agent.coordinator import solve_many
        cfg = Config.from_env()
        cfg.runtime_dir = RUNTIME_DIR
        cfg.runtime_contest = CURRENT_CONTEST
        if RUNTIME_DIR:
            cfg.flag_file = _flags_file()
        # task_name 用 name（与单题一致），name 空则回退 id；维护 name→id 映射用于写回
        id_by_name = {}
        challenges = {}
        for c in items:
            key = c.get("name") or c["id"]
            id_by_name[key] = c["id"]
            paths = _challenge_paths(c)
            _ensure_runtime_meta(c)
            spec = {"text": build_challenge_text(c), "flag_mode": c.get("flag_mode")}
            spec.update(_agent_paths(paths))
            challenges[key] = spec

        def on_done(name, res, log_path):
            cid = id_by_name.get(name)
            if not cid:
                return
            with _lock:
                items2 = load_challenges()
                c2 = find_challenge(items2, cid)
                if c2 is not None:
                    _ensure_runtime_meta(c2)
                    c2.setdefault("jobs", [])
                    c2["jobs"].append({"log": log_path, "model": cfg.model,
                                       "time": time.strftime("%Y-%m-%d %H:%M"),
                                       "ok": res.get("ok"),
                                       "facts": res.get("facts", [])})
                    # 不自动设 solved——「已解」由用户手动确认 flag 后点「标记已解」
                    save_challenges(items2)

        log_path = _job_log(job_id)
        with _stdout_lock:
            with open(log_path, "w", encoding="utf-8") as f, contextlib.redirect_stdout(f):
                results = solve_many(challenges, cfg, max_workers=max(1, int(workers)), on_done=on_done)
        jobs[job_id]["status"] = "done"
        jobs[job_id]["log_path"] = log_path
        jobs[job_id]["result"] = {
            "solved": sum(1 for r in results.values() if r["ok"]),
            "total": len(results),
            "detail": results,
        }
    except Exception as e:  # noqa: BLE001
        jobs.setdefault(job_id, {})["status"] = "error"
        jobs[job_id]["result"] = {"error": str(e), "hint": self_help(str(e))}


def _job_log(job_id):
    d = runtime.job_log_dir(_runtime_cfg())
    if not d:
        d = os.path.join(SRC, "logs")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "%s.log" % job_id)


def run_job_dir(job_id, directory, workers):
    """批量求解：目录下所有 .md/.txt 题目并行解（对应 main.py --dir）。"""
    try:
        from agent.coordinator import solve_many, load_challenges_from_dir
        cfg = Config.from_env()
        cfg.runtime_dir = RUNTIME_DIR
        cfg.runtime_contest = CURRENT_CONTEST
        if RUNTIME_DIR:
            cfg.flag_file = _flags_file()
        d = directory if os.path.isabs(directory) else os.path.join(SRC, directory)
        challenges = load_challenges_from_dir(d)
        if not challenges:
            jobs.setdefault(job_id, {})["status"] = "error"
            jobs[job_id]["result"] = {"error": "目录下没有 .md/.txt 题目文件"}
            return
        log_path = _job_log(job_id)
        with _stdout_lock:
            with open(log_path, "w", encoding="utf-8") as f, contextlib.redirect_stdout(f):
                results = solve_many(challenges, cfg, max_workers=max(1, int(workers)))
        jobs[job_id]["status"] = "done"
        jobs[job_id]["log_path"] = log_path
        jobs[job_id]["result"] = {
            "solved": sum(1 for r in results.values() if r["ok"]),
            "total": len(results),
            "detail": results,
        }
    except Exception as e:  # noqa: BLE001
        jobs.setdefault(job_id, {})["status"] = "error"
        jobs[job_id]["result"] = {"error": str(e), "hint": self_help(str(e))}


def run_job_race(job_id, cid, models):
    """单题赛马：多模型并行解同一题（对应 main.py --race）。"""
    try:
        with _lock:
            items = load_challenges()
            c = find_challenge(items, cid)
        if c is None:
            jobs.setdefault(job_id, {})["status"] = "error"
            jobs[job_id]["result"] = {"error": "题目不存在"}
            return
        from agent.coordinator import solve_one_racing
        cfg = Config.from_env()
        cfg.runtime_dir = RUNTIME_DIR
        cfg.runtime_contest = CURRENT_CONTEST
        if RUNTIME_DIR:
            cfg.flag_file = _flags_file()
        paths = _challenge_paths(c)
        _ensure_runtime_meta(c)
        log_path = _job_log(job_id)
        with _stdout_lock:
            with open(log_path, "w", encoding="utf-8") as f, contextlib.redirect_stdout(f):
                results = solve_one_racing(build_challenge_text(c), cfg, models,
                                           flag_mode=c.get("flag_mode"),
                                           agent_paths=_agent_paths(paths))
        jobs[job_id]["status"] = "done"
        jobs[job_id]["log_path"] = log_path
        jobs[job_id]["result"] = {
            "solved": sum(1 for _, r in results if r["ok"]),
            "total": len(results),
            "detail": [{"model": m, "ok": r["ok"], "steps": r["steps"],
                        "thought": r.get("thought", "")} for m, r in results],
        }
        # 持久化日志路径（与单题求解一致；独立 try 不废结果）
        try:
            with _lock:
                items = load_challenges()
                c2 = find_challenge(items, cid)
                if c2 is not None:
                    _ensure_runtime_meta(c2)
                    c2.setdefault("jobs", [])
                    c2["jobs"].append({"log": log_path,
                                       "model": ",".join(models),
                                       "time": time.strftime("%Y-%m-%d %H:%M")})
                    save_challenges(items)
        except Exception as e:  # noqa: BLE001
            print("[警告] 日志路径持久化失败（不影响解题结果）：%s" % e)
    except Exception as e:  # noqa: BLE001
        jobs.setdefault(job_id, {})["status"] = "error"
        jobs[job_id]["result"] = {"error": str(e), "hint": self_help(str(e))}


# ---------------------------------------------------------------------------
# .env 配置读写（配置面板）
# ---------------------------------------------------------------------------
EDITABLE_KEYS = ["LLM_MODEL", "LLM_BASE_URL", "MAX_STEPS", "AGENT_PROFILE",
                 "STALL_LIMIT", "ADVISOR", "FLAG_SUBMIT_URL", "LLM_SAFETY_GUARD"]


def self_help(err: str) -> str:
    """出错自诊（L3）：把常见错误翻译成人话 + 给解决建议，减少来回问人。"""
    e = (err or "").lower()
    if "invalid literal for int" in e or "int()" in e:
        return "配置面板里 MAX_STEPS / STALL_LIMIT 是空值或非数字。打开配置面板点保存（会自动回填默认 50 / 3），然后重新求解。"
    if "402" in e or "insufficient" in e or "余额" in e:
        return "DeepSeek API 余额不足（402）：去 platform.deepseek.com 充值，或更换有效的 API Key 后重试。"
    if "api key" in e or "apikey" in e or "401" in e or "unauthorized" in e:
        return "API Key 缺失或无效。打开网页配置面板检查 DEEPSEEK_API_KEY（.env），填正确的 DeepSeek Key 后保存再试。"
    if "model not found" in e or "invalid model" in e:
        return "LLM_MODEL 模型名不被 API 接受。在配置面板下拉里换 deepseek-flash 或 deepseek-v4-pro 再试。"
    if "connect" in e or "timeout" in e or "timed out" in e or "refused" in e:
        return "连不上 API（网络或地址问题）。检查网络；若用了自定义 LLM_BASE_URL，确认地址正确且服务在跑。"
    if "题目不存在" in e:
        return "该题目记录不见了。刷新页面重选题目；若刚删除过题目，重新创建即可。"
    if "docker" in e:
        return "Docker 相关错误：确认 Docker Desktop 已启动（鲸鱼图标稳定），镜像可用 docker images 查看。"
    return "把上面错误原文发给 IDE 里的 Agent（或运行 python selftest.py 自查）。"


def read_env():
    """读 src/.env 返回 {key: value}，API Key 脱敏。"""
    env_path = os.path.join(SRC, ".env")
    d = {}
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, v = s.split("=", 1)
                d[k.strip()] = v.strip()
    if "DEEPSEEK_API_KEY" in d:
        key = d["DEEPSEEK_API_KEY"]
        d["DEEPSEEK_API_KEY"] = key[:8] + "...（已隐藏）" if len(key) > 12 else "..."
    return d


def write_env(updates: dict, env_path: str = None):
    """更新 .env 的白名单键，其他行原样保留。数值键做校验，非法抛 ValueError。

    env_path 仅测试用（默认 src/.env）。保存后同步 os.environ，
    让「配置面板保存即生效」：手动切换 LLM_MODEL / LLM_BASE_URL 无需重启。
    """
    allowed = {k: str(v).strip() for k, v in updates.items() if k in EDITABLE_KEYS}
    for k in ("MAX_STEPS", "STALL_LIMIT"):
        if k in allowed:
            if allowed[k] == "":
                allowed[k] = "50" if k == "MAX_STEPS" else "3"  # 空值回退默认
            try:
                n = int(allowed[k])
                if n < 1:
                    raise ValueError
                allowed[k] = str(n)
            except ValueError:
                raise ValueError("%s 必须是正整数" % k)
    env_path = env_path or os.path.join(SRC, ".env")
    lines, done = [], set()
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith("#") and "=" in s:
                    k = s.split("=", 1)[0].strip()
                    if k in allowed:
                        lines.append("%s=%s\n" % (k, allowed[k]))
                        done.add(k)
                        continue
                lines.append(line if line.endswith("\n") else line + "\n")
    for k, v in allowed.items():
        if k not in done:
            lines.append("%s=%s\n" % (k, v))
    with open(env_path, "w", encoding="utf-8") as f:
        f.writelines(lines)
    # 进程内环境同步：保存后新的求解请求立即使用新值（手动切换模型/服务地址免重启）
    for k, v in allowed.items():
        os.environ[k] = v
    # 同步写回当前模式的预设（.env.local / .env.cloud），切模式来回不丢改动
    try:
        if env_path == os.path.join(SRC, ".env") and allowed:
            _m = _infer_mode(_parse_env_file(env_path))
            _preset = os.path.join(SRC, MODE_FILE_LOCAL if _m == MODE_LOCAL else MODE_FILE_CLOUD)
            if os.path.exists(_preset):
                _patch_env_file(_preset, allowed)
    except Exception:  # noqa: BLE001
        pass
    return sorted(allowed.keys())


# ---------------------------------------------------------------------------
# 本地 / 云端 模式切换（两套 .env 预设：src/.env.local ↔ src/.env.cloud）
# 切换 = 用预设覆盖 src/.env，随后请重启 WebUI 生效（不热切 os.environ，避免半切换）
# ---------------------------------------------------------------------------
MODE_LOCAL = "local"
MODE_CLOUD = "cloud"
MODE_FILE_LOCAL = ".env.local"
MODE_FILE_CLOUD = ".env.cloud"


def _env_file(name=".env"):
    return os.path.join(SRC, name)


def _parse_env_file(path):
    d = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                t = line.strip()
                if t and not t.startswith("#") and "=" in t:
                    k, v = t.split("=", 1)
                    d[k.strip()] = v.strip()
    return d


def _patch_env_file(path, updates):
    """把 updates 写进 env 文件：已存在的键就地替换，缺键追加；其余行原样保留。"""
    lines, done = [], set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                t = line.strip()
                if t and not t.startswith("#") and "=" in t:
                    k = t.split("=", 1)[0].strip()
                    if k in updates:
                        lines.append("%s=%s\n" % (k, str(updates[k]).replace("\n", " ").strip()))
                        done.add(k)
                        continue
                lines.append(line if line.endswith("\n") else line + "\n")
    for k, v in updates.items():
        if k not in done:
            lines.append("%s=%s\n" % (k, str(v).replace("\n", " ").strip()))
    with open(path, "w", encoding="utf-8") as f:
        f.writelines(lines)


def _infer_mode(envd):
    m = (envd.get("AGENT_MODE") or "").strip().lower()
    if m in (MODE_LOCAL, MODE_CLOUD):
        return m
    base = envd.get("LLM_BASE_URL", "")
    return MODE_LOCAL if any(h in base for h in ("127.0.0.1", "localhost", "11434")) else MODE_CLOUD


def _mask_key(k):
    k = (k or "").strip()
    if not k or "REPLACE" in k:
        return "未设置"
    return k[:6] + "...（已隐藏）" if len(k) > 10 else "已设置"


def mode_status():
    cur = _parse_env_file(_env_file(".env"))
    cloud = _parse_env_file(_env_file(MODE_FILE_CLOUD))
    local = _parse_env_file(_env_file(MODE_FILE_LOCAL))
    ck = cloud.get("DEEPSEEK_API_KEY", "")
    return {
        "mode": _infer_mode(cur),
        "local_ready": bool(local),
        "cloud_ready": bool(cloud),
        "cloud": {
            "api_key_hint": _mask_key(ck),
            "key_set": bool(ck) and "REPLACE" not in ck and ck != "ollama-local",
            "base_url": cloud.get("LLM_BASE_URL", "https://api.deepseek.com"),
            "model": cloud.get("LLM_MODEL", "deepseek-flash"),
        },
        "local": {
            "model": local.get("LLM_MODEL", ""),
            "base_url": local.get("LLM_BASE_URL", ""),
            "prompt_tune": local.get("RRC_PROMPT_TUNE", "1"),
        },
        "current": {
            "model": cur.get("LLM_MODEL", ""),
            "base_url": cur.get("LLM_BASE_URL", ""),
            "prompt_tune": cur.get("RRC_PROMPT_TUNE", ""),
            "ctx_budget": cur.get("RRC_CTX_BUDGET", ""),
        },
        "restart_hint": "切换模式会重写 src/.env；请关闭 WebUI 窗口后重新运行 src\\run.bat 生效。",
    }


def apply_mode(req):
    """切换运行模式：local → 用 .env.local；cloud → 用 .env.cloud（可带 api_key/base_url/model 更新）。
    返回 dict；失败抛 ValueError。切换后必须重启 WebUI。"""
    mode = str((req or {}).get("mode") or "").strip().lower()
    if mode not in (MODE_LOCAL, MODE_CLOUD):
        raise ValueError("mode 只能是 local 或 cloud")
    envp = _env_file(".env")
    if mode == MODE_LOCAL:
        lp = _env_file(MODE_FILE_LOCAL)
        if not os.path.exists(lp):
            if os.path.exists(envp):
                shutil.copyfile(envp, lp)
            else:
                raise ValueError("没有本地预设 .env.local，且 src/.env 也不存在")
        _patch_env_file(lp, {"AGENT_MODE": MODE_LOCAL})
        shutil.copyfile(lp, envp)
        return {"ok": True, "mode": MODE_LOCAL, "restart_required": True,
                "note": "已切回本地模式（.env.local → .env）；请重启 WebUI 生效。"}

    cp = _env_file(MODE_FILE_CLOUD)
    if not os.path.exists(cp):
        ex = _env_file(".env.cloud.example")
        if not os.path.exists(ex):
            raise ValueError("缺少云端预设 .env.cloud 与模板 .env.cloud.example")
        shutil.copyfile(ex, cp)
    cloud_in = (req or {}).get("cloud") or {}
    upd = {}
    apikey = str(cloud_in.get("api_key") or "").strip()
    if apikey and "..." not in apikey and "REPLACE" not in apikey:
        upd["DEEPSEEK_API_KEY"] = apikey
    if str(cloud_in.get("base_url") or "").strip():
        upd["LLM_BASE_URL"] = str(cloud_in["base_url"]).strip()
    if str(cloud_in.get("model") or "").strip():
        upd["LLM_MODEL"] = str(cloud_in["model"]).strip()
    upd["AGENT_MODE"] = MODE_CLOUD
    _patch_env_file(cp, upd)
    cd = _parse_env_file(cp)
    key = cd.get("DEEPSEEK_API_KEY", "")
    if not key or "REPLACE" in key or key == "ollama-local":
        raise ValueError("云端 API Key 未填写：请先填入有效的 DeepSeek Key 再切到云端模式")
    shutil.copyfile(cp, envp)
    return {"ok": True, "mode": MODE_CLOUD, "restart_required": True,
            "note": "已切到云端模式（.env.cloud → .env；原版提示词 + 40K 上下文）；请重启 WebUI 生效。"}


def flags_from(job):
    """提取 flag：只信「实际提交成功」的 submit_flag 记录 + 结果 findings 里的 note。
    不扫日志全文——Agent 解题时可能读取 flags.txt/题目文本，全文正则会把
    历史 flag 和占位示例（如 "flag 格式：flag{...}"）误提取，污染输出框。"""
    out, seen = [], set()
    log = log_tail(job.get("log_path"), 400)

    # 1) 权威来源：observation 记录中 submit_flag 成功（output 含"已记录"）的 input
    for m in re.finditer(
        r'"action":\s*"submit_flag"\s*,\s*"input":\s*"([^"]+)"\s*,\s*"output":\s*"([^"]+)"',
        log, re.S,
    ):
        f, obs = m.group(1), m.group(2)
        if "已记录" in obs and f not in seen:
            seen.add(f)
            out.append(f)

    # 2) 结果 findings（note）+ facts（程序提取的结论）
    # 注意：facts 里有「候选flag(待确认)」「否定flag(不提交)」这类中间记录，
    # 只提取「flag=xxx」（真正提交的），避免暴力破解的中间结果刷屏输出框。
    r = job.get("result") or {}
    for text in list(r.get("findings") or []):
        for f in extract_flags(str(text)):
            if f not in seen and not f.endswith("..."):
                seen.add(f)
                out.append(f)
    for text in list(r.get("facts") or []):
        if not str(text).startswith("flag="):
            continue
        for f in extract_flags(str(text)):
            if f not in seen and not f.endswith("..."):
                seen.add(f)
                out.append(f)
    return out


def archive_challenge(cid):
    """归档题目：生成 <archive>/<id>_<name>/ 完整留痕，从列表删除。返回 (路径或None, 错误或None)。"""
    with _lock:
        items = load_challenges()
        c = find_challenge(items, cid)
        if c is None:
            return None, "题目不存在"
        if any(j.get("cid") == cid and j.get("status") == "running" and not j.get("stopped")
               for j in jobs.values()):
            return None, "该题正在求解，请先停止再归档"
        _ensure_runtime_meta(c)
        folder = "%s_%s" % (cid, _sanitize_name(c.get("name") or cid))
        ad = os.path.join(_archive_root(), folder)
        if os.path.exists(ad):
            return None, "归档目录已存在：%s（ID 被占用，已阻止覆盖历史留痕）" % ad
        os.makedirs(os.path.join(ad, "logs"), exist_ok=True)

        # 1) 题目信息 + 归档时间
        c = dict(c)
        c["archived_at"] = time.strftime("%Y-%m-%d %H:%M")
        with open(os.path.join(ad, "challenge.json"), "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=2)

        # 2) 该题最近的解题 job（含结果）；重启后内存为空则回退持久化 jobs 记录
        best = None
        for job in jobs.values():
            if job.get("cid") == cid and isinstance(job.get("result"), dict):
                best = job
        if best is None:
            for j in reversed(c.get("jobs") or []):
                lp = j.get("log")
                if lp and os.path.exists(lp):
                    best = {"log_path": lp, "result": j}
                    break

        flags = flags_from(best) if best else []

        # 3) 题解 writeup.md
        lines = ["# 题解：%s（%s）" % (cid, c.get("category") or "未分类"), "",
                 "## 题目描述", (c.get("description") or "").strip() or "（无）", "",
                 "## 解题结果"]
        if best:
            r = best["result"]
            lines += ["- 完成：%s" % ("是" if r.get("ok") else "否"),
                      "- 步数：%s" % r.get("steps", "?"),
                      "- 结论：%s" % r.get("thought", ""),
                      "- 发现：%s" % ("；".join(r.get("findings") or []) or "（模型未记录解题过程）"),
                      "- 关键结论：%s" % ("；".join(r.get("facts") or []) or "（无）")]
        else:
            lines.append("- （该题未在本工作台求解过）")
        lines += ["", "## Flag"]
        lines += flags if flags else ["（无）"]
        if c.get("files"):
            lines += ["", "## 附件"] + c["files"]
        lines += ["", "## 归档时间", c["archived_at"]]
        with open(os.path.join(ad, "writeup.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

        # 4) flag.txt
        with open(os.path.join(ad, "flag.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(flags) + ("\n" if flags else ""))

        # 5) 该题全部解题日志（内存 + 持久化记录合并，重启后也不丢）
        seen = set()
        for src in list(jobs.values()) + [{"log_path": j.get("log")} for j in c.get("jobs") or []]:
            lp = src.get("log_path")
            if lp and os.path.exists(lp) and lp not in seen:
                seen.add(lp)
                shutil.copy2(lp, os.path.join(ad, "logs", os.path.basename(lp)))

        # 6) 附件移入归档
        src_up = upload_dir_of(cid)
        if os.path.isdir(src_up):
            shutil.move(src_up, os.path.join(ad, "attachments"))

        # 6.5) 临时产物/状态并入归档
        if RUNTIME_DIR:
            paths = _challenge_paths(c)
            cd = paths.get("challenge_dir")
            wd_abs = paths.get("work_dir")
            st = paths.get("state_path")
            if st and os.path.exists(st):
                shutil.copy2(st, os.path.join(ad, "state.json"))
        else:
            wd = work_dir_for(c.get("name"))
            wd_abs = os.path.join(SRC, wd) if wd else ""
            cd = ""
        if wd_abs and os.path.isdir(wd_abs):
            shutil.move(wd_abs, os.path.join(ad, "temp_work"))
        # 7) 从列表删除；runtime 题目目录在日志/临时/状态都归档后清理
        items = [x for x in items if x.get("id") != cid]
        save_challenges(items)
        if RUNTIME_DIR and cd and os.path.isdir(cd):
            shutil.rmtree(cd, ignore_errors=True)
        return ad, None


# ---------------------------------------------------------------------------
# 知识台：Playbook 浏览/检索 + 知识库/技能库/WP 检索（H04/H05）
# ---------------------------------------------------------------------------
def _kb_playbooks():
    """列出 assets/playbooks 下所有 md，按目录分组。"""
    out = []
    if not os.path.isdir(PLAYBOOK_DIR):
        return out
    for root, dirs, files in os.walk(PLAYBOOK_DIR):
        dirs.sort()
        for fn in sorted(files):
            if not fn.lower().endswith(".md"):
                continue
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, PLAYBOOK_DIR).replace("\\", "/")
            out.append({
                "group": rel.split("/")[0] if "/" in rel else "根目录",
                "name": os.path.splitext(fn)[0],
                "path": rel,
                "size": os.path.getsize(p),
            })
    return out


def _kb_read_playbook(rel):
    """安全读取 playbook；只允许 PLAYBOOK_DIR 内的 .md。返回 (文本, 错误)。"""
    if not rel:
        return None, "path 为空"
    base = os.path.abspath(PLAYBOOK_DIR)
    p = os.path.abspath(os.path.join(base, rel))
    try:
        if os.path.commonpath([base, p]) != base:
            return None, "非法路径"
    except ValueError:
        return None, "非法路径"
    if not p.lower().endswith(".md") or not os.path.isfile(p):
        return None, "文件不存在（仅支持 .md）"
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read(), None


def _kb_doc(kind, rel):
    """知识台全文读取：knowledge → assets/knowledge/raw/，skill → assets/skills/，wp → reference/Des-CTF-Knowledge-main/。

    返回 (title, text, err)。12-20：知识台结果点开即可看全文（此前只有 280 字 snippet）。
    """
    kind = (kind or "").lower()
    if kind == "knowledge":
        base = os.path.abspath(os.path.join(ASSETS_DIR, "knowledge", "raw"))
    elif kind == "skill":
        base = os.path.abspath(os.path.join(ASSETS_DIR, "skills"))
    elif kind == "wp":
        base = os.path.abspath(os.path.join(SRC, "..", "reference", "Des-CTF-Knowledge-main"))
    else:
        return "", None, "该类型不支持全文（仅 knowledge/skill/wp）"
    if not rel:
        return "", None, "path 为空"
    p = os.path.abspath(os.path.join(base, rel.replace("/", os.sep)))
    try:
        if os.path.commonpath([base, p]) != base:
            return "", None, "非法路径"
    except ValueError:
        return "", None, "非法路径"
    if not os.path.isfile(p) or not p.lower().endswith((".md", ".txt", ".json", ".py", ".html")):
        return "", None, "文件不存在"
    with open(p, encoding="utf-8", errors="replace") as f:
        text = f.read()
    title = os.path.basename(p)
    m = re.search(r"(?m)^#\s+(.+)$", text)
    if m:
        title = m.group(1).strip()
    return title, text, None


def _kb_cats():
    """知识库目录列表 + 每目录文档数（供知识台按目录过滤/浏览：AI / 信创 / …）。"""
    try:
        from agent import knowledge_search
        idx = knowledge_search._load_index()
        counts = {}
        for e in idx.get("entries", []):
            c = e.get("cat") or "(未分类)"
            counts[c] = counts.get(c, 0) + 1
        return [{"cat": c, "count": n} for c, n in sorted(counts.items(), key=lambda x: (-x[1], x[0]))]
    except Exception:  # noqa: BLE001
        return []


def _kb_search_playbooks(q, top_k=10):
    """对 playbook 文件名/正文做轻量关键词检索。"""
    ql = (q or "").lower().strip()
    if not ql:
        return []
    terms = [t for t in re.split(r"[\s,，;；/]+", ql) if len(t) >= 2]
    cn = {ql[i:i + 2] for i in range(len(ql) - 1)} if re.search(r"[\u4e00-\u9fff]", ql) else set()
    hits = []
    for item in _kb_playbooks():
        if item["path"].lower() == "readme.md":
            continue  # 索引页不参与检索，避免抢占真实 playbook
        try:
            with open(os.path.join(PLAYBOOK_DIR, item["path"]), encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        low = text.lower()
        name = (item["group"] + "/" + item["name"]).lower()
        score, why = 0, []
        for t in terms:
            if t in name:
                score += 5
                why.append("名称:" + t)
            c = low.count(t)
            if c:
                score += min(c, 5)
        for c in cn:
            if c in name:
                score += 4
            score += min(low.count(c), 3)
        if score < 4:
            continue
        # 片段优先取「标题/命令行」，保证关键命令进入 RAG，而不是被开头的适用特征占满。
        lines = text.splitlines()
        cmd_marks = ("security-switch", "curl ", "ss ", "grep ", "systemctl", "select ",
                     "python", "disql", "cat ", "find ", "chmod ", "nmap ")
        cand = []
        for i, ln in enumerate(lines):
            lln = ln.lower()
            line_score = 0
            if any(t in lln for t in terms):
                line_score += 2
            if any(c in ln for c in cn):
                line_score += 1
            if ln.lstrip().startswith("#"):
                line_score += 3
            if any(m in lln for m in cmd_marks):
                line_score += 2
            if line_score >= 2:
                cand.append((line_score, i))
        cand.sort(key=lambda x: (-x[0], x[1]))
        picks = []
        for _, i in cand:
            if all(abs(i - j) > 2 for j in picks):
                picks.append(i)
            if len(picks) >= 4:
                break
        picks.sort()
        if picks:
            chunks = []
            for i in picks:
                chunk = " ".join(x.strip() for x in lines[max(0, i - 1):i + 2] if x.strip())
                chunks.append(chunk[:180])
            snippet = " … ".join(chunks)[:520]
        else:
            snippet = re.sub(r"\s+", " ", text[:280])
        hits.append({
            "kind": "playbook",
            "title": item["name"],
            "group": item["group"],
            "path": item["path"],
            "snippet": snippet,
            "score": score,
            "why": why[:4],
        })
    hits.sort(key=lambda x: -x["score"])
    return hits[:top_k]


def _kb_search(q, kind="all", top_k=10, cat=""):
    """统一检索入口：playbook / knowledge / skill / wp / case / type_hint。cat 仅过滤 knowledge 目录。"""
    q = (q or "").strip()
    kind = (kind or "all").lower()
    cat = (cat or "").strip()
    top_k = max(1, min(30, int(top_k or 10)))
    if kind == "all" and cat:
        # 12-20 修复：选了目录 → 只在知识库里按目录过滤（此前 kind=all 时其它类型不受目录约束，结果混杂）。
        kind = "knowledge"
    if not q:
        # 空关键词 + 指定目录 → 浏览该目录下的全部知识文档（AI / 信创 …）
        if cat and kind in ("all", "knowledge"):
            try:
                from agent import knowledge_search
                idx = knowledge_search._load_index()
                ents = [e for e in idx.get("entries", []) if (e.get("cat") or "") == cat]
                ents.sort(key=lambda e: e.get("title", ""))
                return [{"kind": "knowledge", "cat": cat, "title": e.get("title") or "",
                         "path": e.get("path") or "", "snippet": "", "score": 0, "why": []}
                        for e in ents[:top_k]]
            except Exception:  # noqa: BLE001
                return []
        return []
    out = []
    if kind in ("all", "playbook"):
        out += _kb_search_playbooks(q, top_k)
    if kind in ("all", "knowledge"):
        try:
            from agent import knowledge_search
            for e in knowledge_search.search(q, top_k=top_k, cat=(cat or None)):
                out.append({
                    "kind": "knowledge",
                    "cat": e.get("cat") or "",
                    "title": e.get("title") or e.get("cat") or "知识库",
                    "path": e.get("path") or "",
                    "snippet": (e.get("snippet") or "")[:280],
                    "score": e.get("score", 0),
                    "why": (e.get("why") or [])[:4],
                })
        except Exception as exc:  # noqa: BLE001
            out.append({"kind": "error", "title": "知识库检索失败", "snippet": str(exc), "score": 0})
    if kind in ("all", "skill"):
        try:
            from agent import skill_search
            for e in skill_search.search(q, top_k=top_k):
                out.append({
                    "kind": "skill",
                    "title": e.get("section") or e.get("file") or "技能",
                    "path": e.get("path") or e.get("file") or "",
                    "snippet": re.sub(r"\s+", " ", e.get("text") or "")[:280],
                    "score": e.get("score", 0),
                    "why": (e.get("why") or [])[:4],
                })
        except Exception as exc:  # noqa: BLE001
            out.append({"kind": "error", "title": "技能库检索失败", "snippet": str(exc), "score": 0})
    if kind in ("all", "wp"):
        try:
            from agent import search_wp
            for e in search_wp.search(q, top_k=top_k):
                out.append({
                    "kind": "wp",
                    "title": e.get("title") or "WP",
                    "path": e.get("path") or "",
                    "snippet": (e.get("one_liner") or e.get("lesson") or "")[:280],
                    "score": e.get("score", 0),
                    "why": (e.get("why") or [])[:4],
                })
        except Exception as exc:  # noqa: BLE001
            out.append({"kind": "error", "title": "WP 检索失败", "snippet": str(exc), "score": 0})
    if kind in ("all", "case"):
        try:
            from agent import case_search
            for e in case_search.search(q, top_k=top_k):
                out.append({
                    "kind": "case",
                    "title": e.get("title") or e.get("id") or "案例",
                    "path": e.get("source") or "assets/cases/ai_xinchuang.jsonl",
                    "snippet": ("特征: " + "；".join(e.get("features") or [])
                                + "\n首步: " + "；".join(e.get("first_steps") or [])
                                + "\n命令: " + "；".join(e.get("commands") or []))[:400],
                    "score": e.get("score", 0),
                    "why": (e.get("why") or [])[:4],
                })
        except Exception as exc:  # noqa: BLE001
            out.append({"kind": "error", "title": "案例库检索失败", "snippet": str(exc), "score": 0})
    if kind in ("all", "type_hint"):
        try:
            from agent import type_hints as _type_hints
            for e in _type_hints.search(q, top_k=top_k):
                out.append({
                    "kind": "type_hint",
                    "id": e.get("id") or "",
                    "title": e.get("title") or "题型卡",
                    "path": e.get("path") or ("assets/type_hints/" + str(e.get("id") or "")),
                    "snippet": e.get("snippet") or "",
                    "score": e.get("score", 0),
                    "why": (e.get("why") or [])[:4],
                })
        except Exception as exc:  # noqa: BLE001
            out.append({"kind": "error", "title": "题型卡检索失败", "snippet": str(exc), "score": 0})
    out.sort(key=lambda x: -(x.get("score") or 0))
    if kind == "all" and len(out) > 1:
        # 12-20 修复：kind=all 时 WP 条目分数（18+）会整体压过知识条目（9~12），搜「AI安全」看不到大典。
        # 改为「按类型轮询」：每个 kind 按分数依次各取 1 条（knowledge → type_hint → playbook → skill →
        # case → wp，再循环），保证知识/技能/题型卡/案例不会整类被 WP 挤掉。
        groups = {}
        for r in out:
            groups.setdefault(r.get("kind"), []).append(r)
        order = [k for k in ("knowledge", "type_hint", "playbook", "skill", "case", "wp") if k in groups]
        order += [k for k in groups if k not in order and k != "error"]
        if "error" in groups:
            order.append("error")
        res, idx = [], 0
        while len(res) < top_k:
            added = False
            for k in order:
                if idx < len(groups[k]):
                    res.append(groups[k][idx])
                    added = True
                    if len(res) >= top_k:
                        break
            if not added:
                break
            idx += 1
        out = res
    return out[:top_k]


# ---------------------------------------------------------------------------
# 页面
# ---------------------------------------------------------------------------
HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>解题 Agent 工作台 v3</title>
<style>
 body{font-family:'Segoe UI',Consolas,monospace;background:#1e1e1e;color:#ccc;margin:0;display:flex;height:100vh}
 #left{width:300px;border-right:1px solid #444;padding:14px;overflow:auto}
 #right{flex:1;display:flex;flex-direction:column;padding:14px;overflow:auto}
 h1{font-size:16px;color:#4fc3f7;margin:0 0 10px}
 .card{background:#2a2a2a;border:1px solid #444;border-radius:6px;padding:10px;margin-bottom:8px;cursor:pointer}
 .card.sel{border-color:#4fc3f7}
 .card .cat{color:#81c784;font-size:12px}
 .card .desc{font-size:13px;margin:4px 0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 .card .meta{color:#888;font-size:11px}
 button{background:#0288d1;color:#fff;border:0;padding:6px 14px;cursor:pointer;border-radius:4px}
 button.gray{background:#555}
 button.red{background:#c62828}
 button:disabled{background:#666}
 input,textarea{background:#333;color:#ccc;border:1px solid #555;border-radius:4px;padding:6px;font-family:inherit}
 textarea{width:100%;height:120px;resize:vertical}
 .row{margin:8px 0}
 label{font-size:13px;color:#aaa}
 pre{background:#111;padding:10px;min-height:160px;max-height:300px;overflow:auto;font-size:12px;line-height:1.5;margin:0}
 #flagbox{width:70%;background:#1b5e20;color:#e8f5e9;border:1px solid #2e7d32;padding:8px;border-radius:4px;font-size:14px}
  .file-item{display:flex;justify-content:space-between;background:#252525;padding:4px 8px;margin:4px 0;border-radius:4px;font-size:13px}
  .file-item button{background:transparent;color:#ef9a9a;padding:0 6px}
  h2{font-size:13px;color:#4fc3f7;margin:14px 0 6px}
  #coder .cmsg{padding:8px 10px;border-radius:6px;margin:8px 0;white-space:pre-wrap;word-break:break-word;font-size:13px;line-height:1.55}
  #coder .cmsg.user{background:#1e3a5f;color:#e3f2fd;margin-left:60px}
  #coder .cmsg.assistant{background:#2a2a2a;border:1px solid #444;margin-right:24px}
  #coder .cmsg pre{white-space:pre;margin:8px 0;max-height:340px;background:#111;border:1px solid #333}
  #coder .crunout{background:#111;border:1px solid #3a3a3a;padding:8px;font-size:12px;white-space:pre-wrap;max-height:220px;overflow:auto;margin:4px 0 8px;color:#ddd;font-family:Consolas,monospace}
  #coder .cbtn{background:#0288d1;color:#fff;border:0;padding:4px 10px;border-radius:4px;cursor:pointer;font-size:12px;margin-right:6px}
  #coder .cbtn.gray{background:#555}
</style>
</head>
<body>
<div id="left">
  <h1>题目列表</h1>
  <div class="row" style="margin-bottom:6px">
    <label>比赛：</label>
    <select id="contest" onchange="switchContest()" style="width:128px"></select>
    <button class="gray" onclick="newContest()" style="padding:4px 8px">新建</button>
  </div>
  <div id="contestpath" style="color:#666;font-size:11px;margin-bottom:8px"></div>
  <button onclick="newChallenge()">＋ 新增题目</button>
  <div id="list"></div>
  <h2>已归档（留痕）</h2>
  <div id="archived"></div>
  <h2>知识台</h2>
  <button class="gray" onclick="openKb()" style="width:100%">知识检索 / Playbook</button>
  <button class="gray" onclick="openCoder()" style="width:100%;margin-top:6px" title="独立对话窗口：让本地模型写代码/改代码，可一键在本机运行看输出">代码助手窗口（本地模型）</button>
</div>
<div id="right">
  <h1 id="title">未选择题目 <span style="color:#666;font-size:11px">(v3.1)</span></h1>
  <div class="row">
    <label>题目名称：</label>
    <input id="name" placeholder="例如 rsa_困难题">
  </div>
  <div class="row">
    <label>靶机地址：</label>
    <input id="target" placeholder="例如 http://127.0.0.1:18080">
  </div>
  <div class="row">
    <label>题目分类：</label>
    <input id="cat" placeholder="例如 web">
  </div>
  <div class="row">
    <label>题目描述：</label>
    <textarea id="desc" placeholder="把题目说明贴到这里；有附件可写简要说明"></textarea>
  </div>
  <div class="row">
    <button onclick="saveCurrent()">保存题目</button>
    <label>解题模式：</label>
    <select id="flagmode" style="width:140px">
      <option value="auto" selected>自动（单题即停）</option>
      <option value="record">长线（记录不停）</option>
      <option value="off">不自动提交</option>
    </select>
    <button class="gray" id="solvebtn" onclick="solve()" disabled>求解</button>
    <button class="gray" id="retrybtn" onclick="retrySolve()" disabled title="重跑本题并注入该题最近 1–2 条历史复盘（尝试#、失败类型、已试动作、避免重复）">再试一次（读复盘）</button>
    <span id="retryhint" style="color:#9e9e9e;font-size:12px"></span>
    <button class="gray" id="solvedbtn" onclick="markSolved()" disabled>标记已解</button>
    <button class="gray" id="archivebtn" onclick="archiveCur()" disabled>归档</button>
    <button class="red" id="delbtn" onclick="delCurrent()" disabled>删除题目</button>
  </div>
  <div class="row">
    <label>专项提示（题型卡）：</label>
    <select id="typehint" style="width:340px" onchange="onTypeHintChange()"><option value="">无（仅通用能力）</option></select>
    <button class="gray" onclick="previewTypeHint()">查看题型卡</button>
    <span id="typehintnote" style="color:#9e9e9e;font-size:12px">可选：人工判定题型后选一张（不选=纯通用流程）</span>
  </div>
  <div class="row">
    <label>提示词：</label>
    <select id="promptset" style="width:340px" onchange="onPromptSetChange()"><option value="">默认（自动）</option></select>
    <button class="gray" onclick="previewPromptSet()">查看提示词</button>
    <span id="promptsetnote" style="color:#9e9e9e;font-size:12px">本地默认=传统 CTF 瘦身版；云端固定完整版（本选项仅本地生效）</span>
  </div>
  <h2>附件</h2>
  <div class="row">
    <input type="file" id="file" multiple>
    <button class="gray" onclick="upload()">上传到当前题目</button>
    <button class="gray" id="unzipbtn" onclick="unzipFiles()" title="把 zip 附件解到 uploads/题目id/unpacked_xxx/，求解时 Agent 直接读，省它自己解压的步数">解压 zip 附件</button>
  </div>
  <div id="files"></div>
  <h2>高级功能（对应命令行）</h2>
  <div class="row">
    <button class="gray" onclick="solveAll()">批量求解未完成（跳过已解）</button>
    <label>并发：</label>
    <input id="workers" value="3" style="width:48px">
  </div>
  <div class="row">
    <label>批量求解目录（相对 src，如 examples）：</label>
    <input id="dir" placeholder="examples" style="width:180px">
    <button class="gray" onclick="solveDir()">批量求解</button>
  </div>
  <div class="row">
    <label>赛马模型（逗号分隔）：</label>
    <input id="models" value="deepseek-flash,deepseek-v4-pro" style="width:260px">
    <button class="gray" onclick="solveRace()">赛马解当前题</button>
  </div>
  <h2>证据 / 审计 / POC（比赛用）</h2>
  <div class="row">
    <label>截图标签：</label>
    <input id="evlabel" placeholder="如：登录成功" style="width:150px">
    <button class="gray" onclick="evidenceCapture()">截图取证</button>
    <button class="gray" onclick="evidenceSnapshot()">导出审计快照</button>
    <button class="gray" onclick="evidencePoc()">生成 POC 模板</button>
    <button class="gray" onclick="evidenceWriteup()">生成复盘 Writeup</button>
  </div>
  <div id="evstatus" style="color:#9ccc65;font-size:13px">证据工具就绪（截图存 RUNTIME_DIR/evidence/日期/，自动归属当前题）</div>
  <h2>配置（.env，保存后对新求解立即生效）</h2>
  <div id="cfg"></div>
  <div class="row"><button class="gray" onclick="saveCfg()">保存配置</button></div>
  <h2>运行模式（本地 / 云端，切换后需重启 WebUI）</h2>
  <div class="row"><label>当前模式：</label><b id="mode_now">…</b> <span id="mode_hint" style="color:#ffcc80;font-size:13px"></span></div>
  <div class="row">
    <label><input type="radio" name="runmode" value="local" id="mode_local" onclick="modeSel()" onchange="modeSel()"> 本地模式（Ollama qwen3-8k，约 1 万字本地提示词，7.5K 上下文）</label>
    &nbsp;&nbsp;<label><input type="radio" name="runmode" value="cloud" id="mode_cloud" onclick="modeSel()" onchange="modeSel()"> 云端模式（DeepSeek API，6,763 字原版提示词，40K 上下文）</label>
  </div>
  <div class="row" id="cloud_fields">
    <label>云端 API Key：</label><input type="password" id="mode_apikey" placeholder="留空=沿用已保存 Key（不回显）" style="width:230px">
    <label>Base URL：</label><input id="mode_baseurl" value="https://api.deepseek.com" style="width:230px">
    <label>模型：</label><input id="mode_model" value="deepseek-flash" style="width:160px">
  </div>
  <div class="row">
    <button class="gray" onclick="applyMode()">应用模式（写入 .env，需重启 WebUI）</button>
    <span style="color:#9ccc65;font-size:13px">本地预设 src/.env.local ｜ 云端预设 src/.env.cloud ｜ 两份互不影响</span>
  </div>
  <h2>求解日志</h2>
  <div style="color:#ffcc80;font-size:13px"><span id="status">状态：空闲</span> <button class="gray" id="stopbtn" onclick="stopJob()" style="display:none;margin-left:8px">停止</button></div>
  <pre id="log">（点"求解"后实时显示 Agent 每一步）</pre>
  <h2>Flag 提取（自动填充，点复制）</h2>
  <div class="row">
    <textarea id="flagbox" readonly placeholder="解出后自动填充" style="width:70%;height:64px;background:#1b5e20;color:#e8f5e9;border:1px solid #2e7d32;border-radius:4px;padding:8px;font-size:14px"></textarea>
    <button class="gray" onclick="copyFlag()">复制</button>
    <button class="gray" id="wrongflagbtn" onclick="markWrongFlag()" title="把 flag 框里的值记为错误答案：重跑时 Agent 会被告知不要提交">标记为错误 flag</button>
  </div>
  <div class="row" id="wrongflagrow" style="display:none;color:#ffab91;font-size:12px">已标错误：<span id="wrongflaglist"></span></div>
</div>
<div id="kb" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.72);z-index:50">
  <div style="background:#252525;width:min(1100px,92vw);height:86vh;margin:4vh auto;border:1px solid #555;border-radius:8px;display:flex;flex-direction:column">
    <div style="padding:10px;border-bottom:1px solid #444;display:flex;gap:8px;align-items:center">
      <b style="color:#4fc3f7">知识台</b>
      <input id="kbq" placeholder="检索：提示注入 / SM4 / webshell ..." style="flex:1" onkeydown="if(event.key==='Enter')kbSearch()">
      <select id="kbkind">
        <option value="all">全部</option>
        <option value="playbook">Playbook</option>
        <option value="knowledge">知识库</option>
        <option value="skill">技能库</option>
        <option value="wp">WP 库</option>
        <option value="case">案例库</option>
        <option value="type_hint">题型卡（专项提示）</option>
      </select>
      <select id="kbcat" title="知识库按目录过滤/浏览（AI / 信创 / …）；留空=全部目录" style="max-width:160px">
        <option value="">全部目录</option>
      </select>
      <button onclick="kbSearch()">检索</button>
      <button class="gray" onclick="closeKb()">关闭</button>
    </div>
    <div style="flex:1;display:flex;min-height:0">
      <div style="width:42%;border-right:1px solid #444;overflow:auto;padding:8px">
        <div id="kblist" style="font-size:12px;color:#888">输入关键词回车；或选目录后点「检索」浏览该目录全部文档（AI / 信创）；下方是 Playbook 列表。点击结果可看全文。</div>
        <h2 style="margin-top:12px">Playbook 列表</h2>
        <div id="kbplaybooks"></div>
      </div>
      <div style="flex:1;display:flex;flex-direction:column;min-width:0">
        <div style="padding:8px;border-bottom:1px solid #444;display:flex;justify-content:space-between;align-items:center">
          <span id="kbtitle" style="font-size:12px;color:#81c784">未选择内容</span>
          <button class="gray" onclick="kbCopy()" style="padding:4px 10px">复制内容</button>
        </div>
        <pre id="kbcontent" style="flex:1;max-height:none;border:0;margin:0">（从左侧选择一条结果或 Playbook）</pre>
      </div>
    </div>
  </div>
</div>
<div id="coder" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.72);z-index:60">
  <div style="background:#252525;width:min(980px,92vw);height:88vh;margin:3vh auto;border:1px solid #555;border-radius:8px;display:flex;flex-direction:column">
    <div style="padding:10px;border-bottom:1px solid #444;display:flex;gap:8px;align-items:center">
      <b style="color:#4fc3f7">代码助手（本地模型）</b>
      <span id="codermodel" style="color:#9e9e9e;font-size:12px"></span>
      <span style="flex:1"></span>
      <button class="gray" onclick="coderReset()">新会话</button>
      <button class="gray" onclick="closeCoder()">关闭</button>
    </div>
    <div id="codermsgs" style="flex:1;overflow:auto;padding:10px"></div>
    <div style="padding:10px;border-top:1px solid #444">
      <textarea id="coderinput" style="height:80px" placeholder="给代码助手的要求（Ctrl+Enter 发送），例如：写一个脚本读取 D:/.../model.pth 并打印 state_dict 的 key 与 shape" onkeydown="if(event.ctrlKey && event.key==='Enter'){event.preventDefault();coderSend();}"></textarea>
      <div style="margin-top:6px;display:flex;gap:8px;align-items:center">
        <button id="codersendbtn" onclick="coderSend()">发送</button>
        <span style="color:#888;font-size:12px">独立会话（不占题目记忆/上下文）；生成代码可点「运行」在本机执行；把运行输出发回助手可让它修</span>
      </div>
    </div>
  </div>
</div>
<script>
var cur = null, job = null, timer = null, all = [], viewCid = null;
function api(path, opt){
  return fetch(path, opt).then(function(r){
    if(!r.ok) throw new Error(path + ' -> ' + r.status);
    return r.json();
  }).catch(function(e){ alert('请求失败：' + e.message); throw e; });
}
function evlog(msg){
  var el = document.getElementById('evstatus');
  if(el) el.textContent = msg;
  var lg = document.getElementById('log');
  if(lg) lg.textContent += '\\n[证据] ' + msg;
}
function evidenceCapture(){
  var label = (document.getElementById('evlabel') || {}).value || '';
  evlog('截图中…');
  api('/api/evidence/capture', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({label:label, task:(cur && cur.id) || ''})})
    .then(function(d){ evlog('已截图：' + d.entry.file + '（' + d.entry.width + 'x' + d.entry.height + '）'); })
    .catch(function(e){ evlog('截图失败：' + e.message); });
}
function evidenceSnapshot(){
  var label = (cur && cur.name) || '';
  evlog('导出审计快照中…');
  api('/api/evidence/snapshot', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({label:label})})
    .then(function(d){
      if(d.ok) evlog('快照完成：' + d.zip + '（' + d.size_mb + 'MB，会话' + d.sessions + '，文件树' + d.tree + '）');
      else evlog('快照失败：' + ((d.warnings||[]).join('；') || '未知错误'));
    })
    .catch(function(e){ evlog('快照失败：' + e.message); });
}
function evidencePoc(){
  evlog('生成 POC 模板中…');
  api('/api/evidence/poc', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id:(cur && cur.id) || '', title:(cur && cur.name) || ''})})
    .then(function(d){
      if(d.errors && d.errors.length) evlog('POC 未通过校验：' + d.errors.join('；'));
      else evlog('POC 已生成：' + d.path + '（' + d.size_mb + 'MB）');
    })
    .catch(function(e){ evlog('POC 生成失败：' + e.message); });
}
function evidenceWriteup(){
  evlog('生成复盘 Writeup 初稿中…');
  api('/api/evidence/writeup', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id:(cur && cur.id) || '', model:''})})
    .then(function(d){
      if(d.ok) evlog('复盘初稿已生成：' + d.md + (d.docx ? '；' + d.docx : '') + '（轮次' + d.rounds + '，动作' + d.actions + '，截图' + d.screenshots + '）');
      else evlog('复盘生成失败：' + (d.error || (d.warnings||[]).join('；') || '未知错误'));
    })
    .catch(function(e){ evlog('复盘生成失败：' + e.message); });
}
function esc(s){
  var d = document.createElement('div');
  d.textContent = s == null ? '' : String(s);
  return d.innerHTML;
}
var kbLoaded = false, kbText = '';
function openKb(){
  document.getElementById('kb').style.display = 'block';
  if(!kbLoaded){ kbLoaded = true; kbLoadPlaybooks(); kbLoadCats(); }
}
function closeKb(){ document.getElementById('kb').style.display = 'none'; }
function kbLoadCats(){
  api('/api/kb/cats').then(function(d){
    var el = document.getElementById('kbcat');
    if(!el) return;
    var cur = el.value;
    el.innerHTML = '<option value="">全部目录</option>';
    (d.cats || []).forEach(function(c){
      var o = document.createElement('option');
      o.value = c.cat; o.textContent = c.cat + '（' + c.count + '）';
      el.appendChild(o);
    });
    el.value = cur || '';
  });
}
function kbShowDoc(kind, path, title){
  api('/api/kb/doc?kind=' + encodeURIComponent(kind) + '&path=' + encodeURIComponent(path)).then(function(d){
    kbText = d.content || '';
    document.getElementById('kbtitle').textContent = kind + ' · ' + (d.title || title || path);
    document.getElementById('kbcontent').textContent = kbText;
  });
}
function kbLoadPlaybooks(){
  api('/api/kb/playbooks').then(function(list){
    var el = document.getElementById('kbplaybooks');
    el.innerHTML = '';
    var groups = {};
    (list || []).forEach(function(p){ (groups[p.group] = groups[p.group] || []).push(p); });
    Object.keys(groups).sort().forEach(function(g){
      var h = document.createElement('div');
      h.style.cssText = 'color:#81c784;font-size:12px;margin:8px 0 4px';
      h.textContent = g;
      el.appendChild(h);
      groups[g].forEach(function(p){
        var d = document.createElement('div');
        d.className = 'file-item';
        d.style.cursor = 'pointer';
        d.textContent = p.name;
        d.onclick = function(){ kbShowPlaybook(p.path); };
        el.appendChild(d);
      });
    });
  });
}
function kbShowPlaybook(path){
  api('/api/kb/playbook?path=' + encodeURIComponent(path)).then(function(d){
    kbText = d.content || '';
    document.getElementById('kbtitle').textContent = d.path || path;
    document.getElementById('kbcontent').textContent = kbText;
  });
}
function kbSearch(){
  var q = document.getElementById('kbq').value.trim();
  var kind = document.getElementById('kbkind').value;
  var catEl = document.getElementById('kbcat');
  var cat = catEl ? catEl.value : '';
  var el = document.getElementById('kblist');
  if(!q && !cat){ el.textContent = '请输入关键词，或选择目录后点检索浏览该目录全部文档'; return; }
  el.textContent = '检索中...';
  api('/api/kb/search?q=' + encodeURIComponent(q) + '&kind=' + encodeURIComponent(kind) + '&cat=' + encodeURIComponent(cat) + '&top_k=12')
    .then(function(d){
      el.innerHTML = '';
      var list = d.results || [];
      if(!list.length){ el.textContent = '无结果'; return; }
      list.forEach(function(r){
        var row = document.createElement('div');
        row.className = 'card';
        row.style.marginBottom = '6px';
        row.innerHTML = '<div class="cat">' + esc(r.kind) + ' · ' + esc(r.title || '') + '</div>'
          + '<div class="desc" style="white-space:normal">' + esc(r.snippet || '') + '</div>'
          + '<div class="meta">' + esc((r.why || []).join(' ')) + ' · ' + esc(r.path || '') + ' · 分数 ' + esc(r.score || 0) + '</div>';
        row.onclick = function(){
          if(r.kind === 'playbook'){ kbShowPlaybook(r.path); }
          else if(r.kind === 'type_hint' && r.id){
            api('/api/type_hints/' + encodeURIComponent(r.id)).then(function(d){
              kbText = d.body || '';
              document.getElementById('kbtitle').textContent = '题型卡 · ' + (d.title || r.id);
              document.getElementById('kbcontent').textContent = kbText;
            });
          }
          else { kbShowDoc(r.kind, r.path, r.title); }
        };
        el.appendChild(row);
      });
    });
}
function kbCopy(){
  if(!kbText) return;
  if(navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(kbText);
    return;
  }
  var ta = document.createElement('textarea');
  ta.value = kbText;
  document.body.appendChild(ta);
  ta.select();
  document.execCommand('copy');
  document.body.removeChild(ta);
}
var coderMsgs = [], coderBlocks = [], coderBusy = false, coderCfgLoaded = false;
function coderPost(path, body){
  return fetch(path, {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)}).then(function(r){
    return r.json().then(function(d){ if(!r.ok) throw new Error((d && d.error) || ('HTTP ' + r.status)); return d; });
  });
}
function openCoder(){
  document.getElementById('coder').style.display = 'block';
  if(!coderCfgLoaded){
    coderCfgLoaded = true;
    api('/api/coder/config').then(function(d){
      var el = document.getElementById('codermodel');
      if(el) el.textContent = '模型：' + (d.model || '') + ' · ' + (d.base_url || '') + ' · 独立上下文';
    }).catch(function(){});
  }
  if(!coderMsgs.length){
    coderMsgs = [{role:'assistant', content:'你好，我是代码助手（独立于解题 Agent）。把要求贴给我：写什么代码、读哪个文件、期望输出或报错。我会给出完整可运行的代码；点「运行」在本机执行，点「把运行结果发给助手」我会继续改。'}];
    coderRender();
  }
  var inp = document.getElementById('coderinput'); if(inp) inp.focus();
}
function closeCoder(){ document.getElementById('coder').style.display = 'none'; }
function coderReset(){
  coderMsgs = []; coderBlocks = [];
  document.getElementById('codermsgs').innerHTML = '';
  openCoder();
}
function coderAddText(container, text){
  if(!text || !text.trim()) return;
  var t = document.createElement('div');
  t.textContent = text.replace(/^\\n+|\\n+$/g, '');
  t.style.whiteSpace = 'pre-wrap';
  container.appendChild(t);
}
function coderAddBlock(container, code, lang){
  var bi = coderBlocks.length;
  var wrap = document.createElement('div');
  wrap.style.margin = '8px 0';
  var bar = document.createElement('div');
  bar.style.marginBottom = '4px';
  bar.innerHTML = '<span style="color:#81c784;font-size:12px">' + esc(lang || 'code') + ' · 代码块</span> ';
  var runBtn = document.createElement('button'); runBtn.className = 'cbtn'; runBtn.textContent = '▶ 运行';
  var sendBtn = document.createElement('button'); sendBtn.className = 'cbtn gray'; sendBtn.textContent = '把运行结果发给助手'; sendBtn.style.display = 'none';
  var pre = document.createElement('pre'); pre.textContent = code;
  var out = document.createElement('div'); out.className = 'crunout'; out.style.display = 'none';
  coderBlocks.push({code: code, outEl: out, sendBtn: sendBtn, hasResult: false, result: ''});
  runBtn.onclick = function(){ coderRun(bi); };
  sendBtn.onclick = function(){ coderSendResult(bi); };
  bar.appendChild(runBtn); bar.appendChild(sendBtn);
  wrap.appendChild(bar); wrap.appendChild(pre); wrap.appendChild(out);
  container.appendChild(wrap);
}
function coderRender(){
  var box = document.getElementById('codermsgs');
  if(!box) return;
  box.innerHTML = '';
  coderBlocks = [];
  coderMsgs.forEach(function(m){
    var d = document.createElement('div');
    d.className = 'cmsg ' + ((m.role === 'user') ? 'user' : 'assistant');
    var content = m.content || '';
    var parts = content.split('```');
    for(var i = 0; i < parts.length; i++){
      if(i % 2 === 0){ coderAddText(d, parts[i]); continue; }
      var seg = parts[i];
      var nl = seg.indexOf('\\n');
      var lang = '', code = seg;
      if(nl >= 0 && nl < 24){ lang = seg.slice(0, nl).trim(); code = seg.slice(nl + 1); }
      code = code.replace(/\\s+$/, '');
      if(code.trim()) coderAddBlock(d, code, lang);
    }
    box.appendChild(d);
  });
  if(coderBusy){
    var w = document.createElement('div'); w.className = 'cmsg assistant'; w.textContent = '思考中，请稍候…（本地模型可能需要几十秒）'; box.appendChild(w);
  }
  box.scrollTop = box.scrollHeight;
}
function coderRun(bi){
  var b = coderBlocks[bi];
  if(!b) return;
  b.outEl.style.display = 'block';
  b.outEl.textContent = '运行中…';
  coderPost('/api/coder/run', {code: b.code, timeout: 60}).then(function(d){
    var s;
    if(d.timed_out){
      s = '⏱ 超时：' + (d.error || '运行超过时间限制');
      if(d.stdout) s += '\\n' + d.stdout;
      if(d.stderr) s += '\\n[stderr]\\n' + d.stderr;
    } else {
      s = 'rc=' + d.rc + ' · ' + (d.elapsed_ms || 0) + 'ms\\n' + (d.stdout || '');
      if(d.stderr) s += '\\n[stderr]\\n' + d.stderr;
      if(d.error) s += '\\n[error] ' + d.error;
    }
    b.outEl.textContent = s;
    b.result = s; b.hasResult = true;
    if(b.sendBtn) b.sendBtn.style.display = 'inline-block';
  }).catch(function(e){
    b.outEl.textContent = '运行请求失败：' + e.message;
  });
}
function coderSendResult(bi){
  var b = coderBlocks[bi];
  if(!b || !b.hasResult) return;
  var msg = '我运行了你上面的代码（python3），结果如下：\\n' + b.result + '\\n请分析原因，并给出修正后的完整代码（如果已经成功，也给一句结论）。';
  coderSend(msg);
}
function coderSend(textOverride){
  if(coderBusy) return;
  var inp = document.getElementById('coderinput');
  var text = (textOverride != null ? String(textOverride) : (inp ? inp.value : '')).trim();
  if(!text) return;
  if(textOverride == null && inp) inp.value = '';
  coderMsgs.push({role:'user', content:text});
  var hist = coderMsgs.slice(0, -1).slice(-24).map(function(m){ return {role:m.role, content:m.content}; });
  coderBusy = true; coderRender();
  if(inp) inp.disabled = true;
  coderPost('/api/coder/chat', {messages: hist, message: text}).then(function(d){
    coderMsgs.push({role:'assistant', content: d.reply || '(空回复)'});
  }).catch(function(e){
    coderMsgs.push({role:'assistant', content: '⚠ 代码助手请求失败：' + e.message});
  }).then(function(){
    coderBusy = false; if(inp) inp.disabled = false; coderRender();
  });
}
var typeHints = [];
function loadTypeHints(){
  return api('/api/type_hints').then(function(d){
    typeHints = (d && d.hints) || [];
    var sel = document.getElementById('typehint');
    if(!sel) return;
    var curVal = sel.value || '';
    sel.innerHTML = '<option value="">无（仅通用能力）</option>';
    var groups = {};
    typeHints.forEach(function(h){ (groups[h.kind] = groups[h.kind] || []).push(h); });
    Object.keys(groups).forEach(function(k){
      var og = document.createElement('optgroup');
      og.label = (groups[k][0] && groups[k][0].kind_label) || k;
      groups[k].forEach(function(h){
        var o = document.createElement('option');
        o.value = h.id; o.textContent = h.title;
        og.appendChild(o);
      });
      sel.appendChild(og);
    });
    sel.value = curVal;
    updateTypeHintNote();
  }).catch(function(){});
}
function updateTypeHintNote(){
  var sel = document.getElementById('typehint'), note = document.getElementById('typehintnote');
  if(!sel || !note) return;
  var h = typeHints.filter(function(x){ return x.id === sel.value; })[0];
  note.textContent = h ? ('触发词：' + (h.triggers || '')) : '可选：人工判定题型后选一张（不选=纯通用流程）';
}
function onTypeHintChange(){
  updateTypeHintNote();
  if(!cur) return;
  var v = (document.getElementById('typehint') || {}).value || '';
  cur.type_hint = v;
  fetch('/api/challenges/' + encodeURIComponent(cur.id), {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({type_hint: v})}).catch(function(){});
}
function previewTypeHint(){
  var sel = document.getElementById('typehint');
  var hid = sel ? sel.value : '';
  if(!hid){ alert('先在下拉框里选一张题型卡'); return; }
  fetch('/api/type_hints/' + encodeURIComponent(hid)).then(function(r){ return r.json(); }).then(function(d){
    if(!d || d.error){ alert('读取失败：' + ((d && d.error) || '')); return; }
    document.getElementById('kbtitle').textContent = '题型卡 · ' + (d.title || d.id);
    document.getElementById('kbcontent').textContent = d.body || '';
    document.getElementById('kb').style.display = 'block';
    if(!kbLoaded){ kbLoaded = true; kbLoadPlaybooks(); }
  }).catch(function(e){ alert('读取失败：' + ((e && e.message) || e)); });
}
var promptSets = [];
function loadPromptSets(){
  return api('/api/prompt_sets').then(function(d){
    promptSets = (d && d.sets) || [];
    var sel = document.getElementById('promptset');
    if(!sel) return;
    var curVal = sel.value || '';
    sel.innerHTML = '';
    promptSets.forEach(function(p){
      var o = document.createElement('option');
      o.value = p.id;
      o.textContent = p.id === '' ? p.label : (p.label + (p.chars ? ('（' + p.chars + ' 字 / ~' + p.est + ' tokens）') : ''));
      sel.appendChild(o);
    });
    sel.value = curVal;
    updatePromptSetNote();
  }).catch(function(){});
}
function _psById(id){ return promptSets.filter(function(x){ return x.id === id; })[0]; }
function updatePromptSetNote(){
  var sel = document.getElementById('promptset'), note = document.getElementById('promptsetnote');
  if(!sel || !note) return;
  var v = sel.value || '';
  var cloud = ((document.getElementById('mode_now') || {}).textContent || '').indexOf('云端') >= 0;
  if(cloud){
    note.textContent = '☁ 云端模式：固定使用完整版 CTF_PROMPT（分类瘦身与题型卡不参与；此选项仅本地生效）';
    return;
  }
  var p = _psById(v);
  if(!v){
    var d = _psById('ctf');
    note.textContent = '本地默认（自动）= 分类版 · 传统 CTF' + (d ? ('（' + d.chars + ' 字 / ~' + d.est + ' tokens）') : '');
  } else if(v === 'full'){
    note.textContent = '完整版 CTF_PROMPT' + (p ? ('（' + p.chars + ' 字 / ~' + p.est + ' tokens）') : '') + ' — 12-19 瘦身前全文，与云端同款';
  } else {
    note.textContent = p ? (p.label + ' 瘦身版：' + p.chars + ' 字 / ~' + p.est + ' tokens') : '';
  }
}
function onPromptSetChange(){
  updatePromptSetNote();
  if(!cur) return;
  var v = (document.getElementById('promptset') || {}).value || '';
  cur.prompt_set = v;
  fetch('/api/challenges/' + encodeURIComponent(cur.id), {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({prompt_set: v})}).catch(function(){});
}
function previewPromptSet(){
  var v = (document.getElementById('promptset') || {}).value || '';
  fetch('/api/prompt_sets/' + encodeURIComponent(v)).then(function(r){ return r.json(); }).then(function(d){
    if(!d || d.error){ alert('读取失败：' + ((d && d.error) || '')); return; }
    document.getElementById('kbtitle').textContent = '提示词 · ' + (d.label || d.id || '默认') + '（' + (d.chars || 0) + ' 字 / ~' + (d.est || 0) + ' tokens）';
    document.getElementById('kbcontent').textContent = d.body || '';
    document.getElementById('kb').style.display = 'block';
    if(!kbLoaded){ kbLoaded = true; kbLoadPlaybooks(); }
  }).catch(function(e){ alert('读取失败：' + ((e && e.message) || e)); });
}
var contests = [];
function loadContests(){
  return api('/api/contests').then(function(d){
    contests = d.contests || [];
    var sel = document.getElementById('contest');
    sel.innerHTML = '';
    if(!d.enabled){
      sel.innerHTML = '<option>旧模式（src/）</option>';
      sel.disabled = true;
      document.getElementById('contestpath').textContent = 'RUNTIME_DIR 未启用：运行数据写在 src/';
      return;
    }
    sel.disabled = false;
    contests.forEach(function(n){
      var o = document.createElement('option');
      o.value = n; o.textContent = n;
      if(n === d.current) o.selected = true;
      sel.appendChild(o);
    });
    document.getElementById('contestpath').textContent = d.base + ' / ' + d.current;
  });
}
function switchContest(){
  var n = document.getElementById('contest').value;
  if(!n) return;
  api('/api/contests/select', {method:'POST', body: JSON.stringify({name:n})}).then(function(){
    cur = null; viewCid = null;
    document.getElementById('title').textContent = '未选择题目';
    document.getElementById('log').textContent = '（切换比赛后，点题目查看日志）';
    document.getElementById('flagbox').value = '';
    loadContests(); loadList(); loadArchive();
  }).catch(function(){ loadContests(); });
}
function newContest(){
  var n = prompt('比赛名（用于 D:\\RRC-runtime 下的运行目录，如 2026复赛）：', '');
  if(!n) return;
  api('/api/contests', {method:'POST', body: JSON.stringify({name:n})}).then(function(){
    loadContests(); loadList(); loadArchive();
  });
}
function loadList(after){
  api('/api/challenges').then(function(list){
    all = list;
    var el = document.getElementById('list');
    el.innerHTML = '';
    list.forEach(function(c){
      var div = document.createElement('div');
      div.className = 'card' + (cur && cur.id === c.id ? ' sel' : '');
      var badge = c.status === 'solved' ? '<span style="color:#81c784">已解 ✓</span>' : '<span style="color:#ffcc80">未解</span>';
      div.innerHTML = '<div class="cat">' + esc(c.category || '未分类') + ' · ' + badge + '</div>'
        + '<div class="desc">' + esc((c.description || '(无描述)').slice(0, 40)) + '</div>'
        + '<div class="meta">' + (c.files || []).length + ' 个附件 · ' + esc(c.created || '') + '</div>';
      div.onclick = function(){ select(c.id); };
      el.appendChild(div);
    });
    if(after) after();
  });
}
function loadArchive(){
  api('/api/archive').then(function(list){
    var el = document.getElementById('archived');
    el.innerHTML = '';
    if(!list.length){ el.innerHTML = '<div style="color:#666;font-size:12px">（暂无归档）</div>'; return; }
    list.forEach(function(a){
      var d = document.createElement('div');
      d.className = 'card';
      d.style.cursor = 'default';
      d.innerHTML = '<div class="cat">' + esc(a.id) + '</div>'
        + '<div class="meta">' + esc((a.flags || []).join(' / ') || '无 flag') + '</div>';
      el.appendChild(d);
    });
  });
}
function select(id){
  cur = all.filter(function(c){ return c.id === id; })[0] || null;
  if(!cur) return;
  document.getElementById('title').textContent = '题目 ' + cur.id + '（' + (cur.category || '未分类') + '）';
  document.getElementById('name').value = cur.name || '';
  document.getElementById('target').value = cur.target || '';
  document.getElementById('cat').value = cur.category || '';
  document.getElementById('flagmode').value = cur.flag_mode || 'auto';
  var thSel = document.getElementById('typehint');
  if(thSel){ thSel.value = cur.type_hint || ''; updateTypeHintNote(); }
  var psSel = document.getElementById('promptset');
  if(psSel){ psSel.value = cur.prompt_set || ''; updatePromptSetNote(); }
  document.getElementById('desc').value = cur.description || '';
  document.getElementById('solvebtn').disabled = false;
  document.getElementById('stopbtn').style.display = 'none';
  document.getElementById('retrybtn').disabled = true;
  document.getElementById('retryhint').textContent = '';
  document.getElementById('solvedbtn').disabled = false;
  document.getElementById('archivebtn').disabled = false;
  document.getElementById('delbtn').disabled = false;
  loadFiles();
  loadList();
  viewCid = id;
  document.getElementById('flagbox').value = '';  // 切题立即清空，避免旧题 flag 短暂残留
  loadAttemptInfo(id);
  refreshView();
}
function loadChallengeLog(id){
  api('/api/challenges/' + id + '/log').then(function(d){
    document.getElementById('log').textContent = d.log || '（该题暂无求解日志）';
  }).catch(function(){});
}
function loadChallengeFlag(id){
  var c = all.filter(function(x){ return x.id === id; })[0];
  if(!c) return;
  var box = document.getElementById('flagbox');
  (c.jobs || []).forEach(function(j){
    (j.facts || []).forEach(function(t){
      var m = /[A-Za-z0-9_]{1,32}[{][^}\\s]{1,100}[}]/.exec(t || '');
      if(m && box.value.indexOf(m[0]) === -1) box.value += (box.value ? '\\n' : '') + m[0];
    });
  });
}
function refreshView(){
  // 持续刷新当前选中题目的日志 + flag（单题/长线/并行统一，不依赖点击）
  if(!viewCid) return;
  api('/api/challenges/' + viewCid + '/status').then(function(d){
    document.getElementById('log').textContent = d.log || '（该题暂无求解日志）';
    var box = document.getElementById('flagbox');
    box.value = (d.flags || []).join('\\n');  // 重建为当前题目的 flag，切题不串
    if(d.stopped){
      document.getElementById('status').textContent = '状态：已停止';
    }else if(d.solving){
      document.getElementById('status').textContent = '状态：求解中...';
    }else if(d.result && d.result.ok){
      document.getElementById('status').textContent = '状态：已完成（' + (d.result.steps || '?') + ' 步）' + (d.result.thought ? '：' + d.result.thought : '');
    }else if(d.result){
      document.getElementById('status').textContent = '状态：未完成（' + (d.result.steps || '?') + ' 步）';
    }else{
      document.getElementById('status').textContent = '状态：未求解';
    }
    var sb = document.getElementById('stopbtn');
    if(d.solving){ sb.style.display = ''; }
    else { sb.style.display = 'none'; document.getElementById('solvebtn').disabled = false; }
    var wrow = document.getElementById('wrongflagrow');
    if(wrow){ var wf = d.wrong_flags || []; wrow.style.display = wf.length ? '' : 'none'; if(wf.length) document.getElementById('wrongflaglist').textContent = wf.join('  /  '); }
    if(!d.solving){ loadAttemptInfo(viewCid); }
    loadList();
  }).catch(function(){});
}
setInterval(refreshView, 2000);
function markSolved(){
  if(!cur) return;
  api('/api/challenges/' + cur.id + '/solved', {method:'POST', body: JSON.stringify({})})
    .then(function(){ loadList(); select(cur.id); });
}
function archiveCur(){
  if(!cur) return;
  if(!confirm('归档题目 ' + cur.id + '？将生成 archive 目录（含题目+题解+flag+日志+附件），并从列表移除。')) return;
  viewCid = null;  // 先停掉 refreshView 轮询，避免归档删除后 status 接口 404 弹窗
  api('/api/challenges/' + cur.id + '/archive', {method:'POST', body: JSON.stringify({})})
    .then(function(r){
      if(r.error){ alert(r.error); return; }
      alert('已归档到：' + r.archive_dir);
      cur = null;
      document.getElementById('title').textContent = '未选择题目';
      document.getElementById('solvebtn').disabled = true;
      document.getElementById('retrybtn').disabled = true;
      document.getElementById('retryhint').textContent = '';
      document.getElementById('solvedbtn').disabled = true;
      document.getElementById('archivebtn').disabled = true;
      document.getElementById('delbtn').disabled = true;
      document.getElementById('files').innerHTML = '';
      loadList();
      loadArchive();
    });
}
function newChallenge(){
  var nm = prompt('题目名称（用于日志文件夹命名，可留空自动用 ID）：', '');
  if(nm === null) return;
  api('/api/challenges', {method:'POST', body: JSON.stringify({name: nm, category:'', description:''})})
    .then(function(c){ loadList(); select(c.id); })
    .catch(function(){ alert('新建失败：名称可能已存在，请换一个'); });
}
function saveCurrent(){
  if(!cur) return;
  api('/api/challenges/' + cur.id, {method:'PUT', body: JSON.stringify({
    name: document.getElementById('name').value,
    target: document.getElementById('target').value,
    category: document.getElementById('cat').value,
    description: document.getElementById('desc').value,
    flag_mode: document.getElementById('flagmode').value
  })}).then(function(){ loadList(); }).catch(function(){ alert('保存失败：名称可能已存在，请换一个'); });
}
function delCurrent(){
  if(!cur || !confirm('删除题目 ' + cur.id + ' 及其全部附件？')) return;
  viewCid = null;  // 先停掉 refreshView 轮询，避免删除后 status 接口 404 弹窗
  api('/api/challenges/' + cur.id, {method:'DELETE'}).then(function(){
    cur = null;
    document.getElementById('title').textContent = '未选择题目';
    document.getElementById('solvebtn').disabled = true;
    document.getElementById('retrybtn').disabled = true;
    document.getElementById('retryhint').textContent = '';
    document.getElementById('delbtn').disabled = true;
    document.getElementById('files').innerHTML = '';
    loadList();
  });
}
function loadFiles(){
  var el = document.getElementById('files');
  el.innerHTML = '';
  (cur.files || []).forEach(function(f){
    var d = document.createElement('div');
    d.className = 'file-item';
    var n = document.createElement('span');
    n.textContent = f;
    var b = document.createElement('button');
    b.textContent = '删除';
    b.onclick = function(){
      api('/api/challenges/' + cur.id + '/files/' + encodeURIComponent(f), {method:'DELETE'})
        .then(function(){ loadList(); select(cur.id); });
    };
    d.appendChild(n); d.appendChild(b);
    el.appendChild(d);
  });
}
function upload(){
  if(!cur) return alert('先选择题目');
  var inp = document.getElementById('file');
  var files = Array.prototype.slice.call(inp.files);
  if(!files.length) return alert('请先选择附件');
  // 关键：不要在 FileReader 读取完成前清空 input——部分浏览器会在
  // input.value='' 时回收 File 的底层 blob，即使数组里持有引用也会读取失败，
  // 导致首次上传落空、需拖两次。改为等所有文件上传成功后再清空 input。
  var pending = files.length;
  var hasZip = false;
  files.forEach(function(f){
    var rd = new FileReader();
    rd.onload = function(){
      api('/api/challenges/' + cur.id + '/upload', {method:'POST', body: JSON.stringify({
        name: f.name, data: rd.result.split(',')[1]
      })}).then(function(){
        if(f.name.toLowerCase().slice(-4) === '.zip') hasZip = true;
        if(--pending === 0){
          inp.value = '';
          if(hasZip){
            // 上传 zip 后自动预解压（失败不影响上传；仍可点「解压 zip 附件」重试）
            api('/api/challenges/' + cur.id + '/unzip', {method:'POST', body: JSON.stringify({})})
              .then(function(){ loadList(function(){ select(cur.id); }); })
              .catch(function(){ loadList(function(){ select(cur.id); }); });
          } else { loadList(function(){ select(cur.id); }); }
        }
      }).catch(function(){ alert('上传失败：' + f.name); });
    };
    rd.onerror = function(){ alert('文件读取失败：' + f.name); };
    rd.readAsDataURL(f);
  });
}
function unzipFiles(){
  if(!cur) return alert('先选择题目');
  api('/api/challenges/' + cur.id + '/unzip', {method:'POST', body: JSON.stringify({})}).then(function(r){
    if(r.errors && r.errors.length){ alert('解压有提示（可点「停止」旁的状态查看）：' + r.errors.join(' ; ')); }
    loadList(function(){ select(cur.id); });
  }).catch(function(e){ alert('解压失败：' + ((e && e.message) || e)); });
}
function markWrongFlag(){
  if(!cur) return;
  var box = document.getElementById('flagbox');
  var val = (box.value || '').trim();
  if(!val) return alert('flag 框为空：先把要标记的错 flag 写进 flag 框');
  if(!confirm('把以下 flag 记为「错误答案」，重跑时告知 Agent 不要提交？' + String.fromCharCode(10) + String.fromCharCode(10) + val)) return;
  fetch('/api/challenges/' + cur.id + '/wrong_flag', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({flag: val})})
    .then(function(r){ return r.json().then(function(d){ return {ok:r.ok, d:d}; }); })
    .then(function(x){
      if(!x.ok) throw new Error((x.d && x.d.error) || '标记失败');
      box.value = '';
      refreshView();
    })
    .catch(function(e){ alert('标记失败：' + ((e && e.message) || e)); });
}
function solve(){
  if(!cur) return;
  job = null; viewCid = cur.id;  // 保持当前题目，让 refreshView 持续刷新该题实时日志
  document.getElementById('solvebtn').disabled = true;
  document.getElementById('retrybtn').disabled = true;
  document.getElementById('stopbtn').style.display = '';
  document.getElementById('status').textContent = '状态：求解中...';
  document.getElementById('log').textContent = '';
  document.getElementById('flagbox').value = '';
  api('/api/solve', {method:'POST', body: JSON.stringify({id: cur.id, mode: document.getElementById('flagmode').value, type_hint: (document.getElementById('typehint') || {}).value || '', prompt_set: (document.getElementById('promptset') || {}).value || ''})}).then(function(d){
    job = d.job;  // 单题靠 refreshView 全局轮询（按 viewCid 绑定状态/日志/flag），不再 poll()，避免 poll 与 refreshView 双轨写状态导致抖动
  });
}
function loadAttemptInfo(id){
  // T4：读该题历史复盘条数，决定「再试一次（读复盘）」按钮是否可用
  var b = document.getElementById('retrybtn'), h = document.getElementById('retryhint');
  if(!b || !h || !id) return;
  fetch('/api/challenges/' + id + '/attempts').then(function(r){ return r.ok ? r.json() : null; }).then(function(d){
    if(!d || viewCid !== id) return;
    var n = d.count || 0;
    var m = d.max_attempts || 3;
    b.disabled = (n <= 0 || n >= m);
    h.textContent = n <= 0 ? '首次求解跑完后可重试'
      : (n >= m ? ('已存 ' + n + ' 次复盘，已达上限 ' + m + ' 次；请换题或做复盘')
                : ('已存 ' + n + ' 次复盘（上限 ' + m + ' 次）；重跑自动注入最近 2 条'));
  }).catch(function(){});
}
function retrySolve(){
  // T4：重跑同一道题；后端 /api/retry 会校验至少存在 1 条复盘，Agent 自动注入历史复盘
  if(!cur) return;
  job = null; viewCid = cur.id;
  document.getElementById('solvebtn').disabled = true;
  document.getElementById('retrybtn').disabled = true;
  document.getElementById('stopbtn').style.display = '';
  document.getElementById('status').textContent = '状态：再试一次（已注入历史复盘）...';
  document.getElementById('log').textContent = '';
  document.getElementById('flagbox').value = '';
  fetch('/api/retry', {method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({id: cur.id, mode: document.getElementById('flagmode').value, type_hint: (document.getElementById('typehint') || {}).value || '', prompt_set: (document.getElementById('promptset') || {}).value || ''})})
    .then(function(r){ return r.json().then(function(d){ return {ok:r.ok, d:d}; }); })
    .then(function(x){
      if(!x.ok){ throw new Error((x.d && x.d.error) || '重试失败'); }
      job = x.d.job;
      document.getElementById('status').textContent = '状态：重跑中（已注入 ' + (x.d.reviews || 0) + ' 条历史复盘）...';
    })
    .catch(function(e){
      document.getElementById('solvebtn').disabled = false;
      document.getElementById('stopbtn').style.display = 'none';
      document.getElementById('status').textContent = '状态：无法重试';
      alert((e && e.message) || '重试失败');
      loadAttemptInfo(cur && cur.id);
    });
}
function stopJob(){
  if(!job) return;
  api('/api/stop/' + job, {method:'POST', body: JSON.stringify({})}).then(function(r){
    if(r && r.stopped === false){ document.getElementById('stopbtn').style.display = 'none'; return; }
    document.getElementById('status').textContent = '状态：已请求停止（下一步生效，不烧多余额度）';
    document.getElementById('solvebtn').disabled = false;
    document.getElementById('stopbtn').style.display = 'none';
  });
}
function solveDir(){
  var d = document.getElementById('dir').value;
  var w = document.getElementById('workers').value;
  if(!d) return alert('填批量求解目录');
  job = null; viewCid = null;
  document.getElementById('status').textContent = '状态：批量求解 ' + d + ' ...';
  document.getElementById('log').textContent = '';
  document.getElementById('flagbox').value = '';
  api('/api/solve_dir', {method:'POST', body: JSON.stringify({dir: d, workers: w})})
    .then(function(r){ job = r.job; poll(); });
}
function solveAll(){
  var w = document.getElementById('workers').value;
  job = null; viewCid = null;
  document.getElementById('status').textContent = '状态：批量求解未完成题目...';
  document.getElementById('log').textContent = '';
  document.getElementById('flagbox').value = '';
  api('/api/solve_all', {method:'POST', body: JSON.stringify({workers: w})})
    .then(function(r){ job = r.job; poll(); });
}
function solveRace(){
  if(!cur) return alert('先选题目');
  var ms = document.getElementById('models').value;
  job = null; viewCid = null;
  document.getElementById('status').textContent = '状态：赛马求解中（' + ms + '）...';
  document.getElementById('log').textContent = '';
  document.getElementById('flagbox').value = '';
  api('/api/solve_race', {method:'POST', body: JSON.stringify({id: cur.id, models: ms})})
    .then(function(r){ job = r.job; poll(); });
}
var CFG_KEYS = ['LLM_MODEL','MAX_STEPS','AGENT_PROFILE','STALL_LIMIT','ADVISOR','FLAG_SUBMIT_URL'];
var MODEL_OPTIONS = ['deepseek-flash','deepseek-v4-pro'];
function loadCfg(){
  api('/api/config').then(function(d){
    var el = document.getElementById('cfg');
    el.innerHTML = '';
    CFG_KEYS.forEach(function(k){
      var row = document.createElement('div');
      row.className = 'row';
      if(k === 'LLM_MODEL'){
        var opts = MODEL_OPTIONS.slice();
        if(d[k] && opts.indexOf(d[k]) === -1) opts.unshift(d[k]);
        row.innerHTML = '<label>' + k + '（flash=V4.1 经济快速 / v4-pro=V4 Pro 强推理）：</label> <select id="cfg_' + k + '" style="width:300px">'
          + opts.map(function(o){ return '<option value="' + o + '"' + (o === (d[k] || 'deepseek-flash') ? ' selected' : '') + '>' + o + '</option>'; }).join('')
          + '</select>';
      } else {
        var def = (k === 'MAX_STEPS') ? '50' : (k === 'STALL_LIMIT') ? '3' : '';
        row.innerHTML = '<label>' + k + '：</label> <input id="cfg_' + k + '" value="' + esc(d[k] || def) + '" style="width:300px">';
      }
      el.appendChild(row);
    });
  });
}
function saveCfg(){
  var body = {};
  CFG_KEYS.forEach(function(k){ body[k] = document.getElementById('cfg_' + k).value; });
  api('/api/config', {method:'POST', body: JSON.stringify(body)}).then(function(r){
    if(r.error){ alert('保存失败：' + r.error); return; }
    alert('已保存：' + (r.updated || []).join(', ') + '。对新求解立即生效。');
    loadCfg();
  });
}
function loadMode(){
  api('/api/mode').then(function(d){
    document.getElementById('mode_now').textContent = (d.mode === 'cloud' ? '☁ 云端模式' : '💻 本地模式');
    if(d.mode === 'cloud'){ document.getElementById('mode_cloud').checked = true; } else { document.getElementById('mode_local').checked = true; }
    var c = d.cloud || {};
    if(c.model) document.getElementById('mode_model').value = c.model;
    if(c.base_url) document.getElementById('mode_baseurl').value = c.base_url;
    document.getElementById('mode_apikey').placeholder = c.key_set ? ('已保存：' + (c.api_key_hint || '已设置') + '（留空=沿用）') : '未设置：请填 DeepSeek API Key';
    document.getElementById('mode_hint').textContent = '切换会重写 src/.env，需重启 WebUI 生效';
    modeSel();
    if(typeof updatePromptSetNote === 'function') updatePromptSetNote();
  });
}
function modeSel(){
  var cloud = document.getElementById('mode_cloud').checked;
  document.getElementById('cloud_fields').style.display = cloud ? 'flex' : 'none';
}
function applyMode(){
  var mode = document.getElementById('mode_cloud').checked ? 'cloud' : 'local';
  var body = {mode: mode};
  if(mode === 'cloud'){
    body.cloud = {
      api_key: document.getElementById('mode_apikey').value,
      base_url: document.getElementById('mode_baseurl').value,
      model: document.getElementById('mode_model').value
    };
  }
  if(!confirm('确认切换到「' + (mode === 'cloud' ? '云端' : '本地') + '」模式？将覆盖 src/.env，需要重启 WebUI。')) return;
  api('/api/mode', {method:'POST', body: JSON.stringify(body)}).then(function(r){
    if(r.error){ alert('切换失败：' + r.error); return; }
    alert((r.note || '已切换') + '\\n\\n现在请：关闭这个 WebUI 窗口 → 重新运行 src\\\\run.bat');
    loadMode();
  });
}
function poll(){
  api('/api/status/' + job).then(function(d){
    if(viewCid){
      loadChallengeLog(viewCid);
    }else{
      document.getElementById('log').textContent = d.log || '（暂无日志）';
    }
    (d.flags || []).forEach(function(f){
      var box = document.getElementById('flagbox');
      if(box.value.indexOf(f) === -1) box.value += (box.value ? '\\n' : '') + f;
    });
    if(d.status === 'running'){
      document.getElementById('status').textContent = '状态：求解中...';
      loadList();
      timer = setTimeout(poll, 2000);
    }else if(d.status === 'stopped'){
      document.getElementById('status').textContent = '状态：已停止（' + JSON.stringify(d.result || {}) + '）';
      document.getElementById('solvebtn').disabled = false;
      document.getElementById('stopbtn').style.display = 'none';
    }else if(d.status === 'done'){
      var r = d.result || {};
      var msg;
      if(r.solved !== undefined){
        msg = '状态：完成（' + r.solved + '/' + r.total + ' 解出）';
        // 批量求解：从每道题的 facts 提取 flag 汇总到 flagbox，并刷新左侧状态
        var box = document.getElementById('flagbox');
        Object.keys(r.detail || {}).forEach(function(name){
          var rr = r.detail[name];
          (rr.facts || []).forEach(function(t){
            var m = /[A-Za-z0-9_]{1,32}[{][^}\\s]{1,100}[}]/.exec(t || '');
            if(m && box.value.indexOf(m[0]) === -1) box.value += (box.value ? '\\n' : '') + m[0];
          });
        });
        loadList();
      }else{
        msg = '状态：完成（' + (r.steps || '?') + ' 步）：' + (r.thought || '');
      }
      document.getElementById('status').textContent = msg;
      document.getElementById('solvebtn').disabled = false;
      document.getElementById('stopbtn').style.display = 'none';
    }else{
      var r = d.result || {};
      document.getElementById('status').textContent = '状态：出错 ' + (r.error || '');
      var hint = r.hint ? ('【自诊建议】' + r.hint + '\\n\\n') : '';
      document.getElementById('log').textContent = hint + (d.log || '（暂无日志）');
      document.getElementById('solvebtn').disabled = false;
      document.getElementById('stopbtn').style.display = 'none';
    }
  });
}
function copyFlag(){
  var box = document.getElementById('flagbox');
  box.select();
  document.execCommand('copy');
}
loadContests();
loadList();
loadCfg();
loadTypeHints();
loadPromptSets();
loadMode();
loadArchive();
</script>
</body>
</html>
"""


LOGIN_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>登录 - 解题 Agent 工作台</title>
<style>
 body{background:#1e1e1e;color:#ccc;font-family:'Segoe UI',Consolas,monospace;display:flex;justify-content:center;align-items:center;height:100vh;margin:0}
 .box{background:#2a2a2a;border:1px solid #444;border-radius:8px;padding:28px;text-align:center}
 h1{font-size:18px;color:#4fc3f7;margin:0 0 16px}
 input{background:#333;color:#ccc;border:1px solid #555;border-radius:4px;padding:8px;font-family:inherit;width:220px}
 button{background:#0288d1;color:#fff;border:0;padding:8px 18px;cursor:pointer;border-radius:4px;margin-left:6px}
 #e{color:#ef9a9a;font-size:13px;margin-top:10px;min-height:18px}
</style>
</head>
<body>
<div class="box">
  <h1>解题 Agent 工作台</h1>
  <form onsubmit="return doLogin()">
    <input type="password" id="t" placeholder="访问口令" autofocus>
    <button type="submit">进入</button>
    <div id="e"></div>
  </form>
</div>
<script>
function doLogin(){
  fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:document.getElementById('t').value})})
    .then(function(r){ if(r.ok){ location.reload(); } else { document.getElementById('e').textContent='口令错误'; } });
  return false;
}
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# HTTP 处理
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # 支持浏览器 keep-alive，防请求卡住

    def _authed(self) -> bool:
        """校验访问口令：Cookie 携带 wb_token 且等于 TOKEN 即放行；TOKEN 为空则关闭鉴权。"""
        if not TOKEN:
            return True
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            part = part.strip()
            if part.startswith("wb_token=") and part.split("=", 1)[1] == TOKEN:
                return True
        return False

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        n = int(self.headers.get("Content-Length", 0))
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:  # noqa: BLE001
            return None

    # ---------- GET ----------
    def do_GET(self):
        # 首页 / 登录页：未认证给登录页，已认证给主界面
        if self.path == "/" or self.path == "/login":
            if self._authed():
                self._send(200, HTML, "text/html; charset=utf-8")
            else:
                self._send(200, LOGIN_PAGE, "text/html; charset=utf-8")
            return
        # 其余接口需鉴权
        if not self._authed():
            self._send(401, json.dumps({"error": "unauthorized"}))
            return
        if self.path == "/api/contests":
            contests = _list_contests()
            if RUNTIME_DIR and CURRENT_CONTEST not in contests:
                _switch_contest(CURRENT_CONTEST)
                contests = _list_contests()
            self._send(200, json.dumps({
                "enabled": bool(RUNTIME_DIR),
                "base": RUNTIME_DIR,
                "current": CURRENT_CONTEST,
                "contests": contests,
            }, ensure_ascii=False))
        elif self.path == "/api/challenges":
            with _lock:
                self._send(200, json.dumps(load_challenges(), ensure_ascii=False))
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/log"):
            # 按题目 id 返回该题最新求解日志（供「点击题目看日志」，与单题一致）
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
            c = find_challenge(items, cid)
            if c is None:
                self._send(404, json.dumps({"error": "not found"}))
                return
            log_path = None
            # 优先内存 jobs（正在运行的题目）
            for job in jobs.values():
                if job.get("cid") == cid and job.get("log_path") and os.path.exists(job["log_path"]):
                    log_path = job["log_path"]
            # 其次 challenges.json 里的历史 jobs 记录
            if not log_path:
                for j in (c.get("jobs") or []):
                    lp = j.get("log")
                    if lp and os.path.exists(lp):
                        log_path = lp
            if not log_path:
                self._send(200, json.dumps({"log": "（该题暂无求解日志）"}))
                return
            self._send(200, json.dumps({"log": log_tail(log_path, 200), "log_path": log_path}))
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/status"):
            # 题目实时状态：日志 + 已提交 flag + 是否正在求解（供前端持续轮询，单题/长线/并行统一）
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
            c = find_challenge(items, cid)
            if c is None:
                self._send(404, json.dumps({"error": "not found"}))
                return
            job = None
            for j in jobs.values():
                if j.get("cid") == cid:
                    job = j
            log_path = None
            if job and job.get("log_path") and os.path.exists(job["log_path"]):
                log_path = job["log_path"]
            else:
                for j in (c.get("jobs") or []):
                    lp = j.get("log")
                    if lp and os.path.exists(lp):
                        log_path = lp
            flags = flags_from({"log_path": log_path, "result": (job or {}).get("result")})
            _wf0 = set(str(x).strip() for x in (c.get("wrong_flags") or []) if str(x).strip())
            if _wf0:
                flags = [f for f in flags if f not in _wf0]
            # 解题结果：优先取内存 job（单题刚跑完，含 ok/steps/thought）；无则取题目历史记录最后一条
            result = (job or {}).get("result")
            if not result:
                for j in reversed(c.get("jobs") or []):
                    if j.get("ok") is not None:
                        result = j
                        break
            _running = bool(job and job.get("status") == "running")
            _res_thought = str(((job or {}).get("result") or result or {}).get("thought") or "")
            _stopped = bool(job and job.get("stopped") and (_running or "已被用户停止" in _res_thought))
            self._send(200, json.dumps({
                "log": log_tail(log_path, 200) if log_path else "（该题暂无求解日志）",
                "flags": flags,
                "wrong_flags": c.get("wrong_flags") or [],
                "solving": _running and not job.get("stopped"),
                "stopped": _stopped,
                "result": result,
            }, ensure_ascii=False))
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/attempts"):
            # T4：该题历史复盘条数 + 最近一条摘要（供「再试一次（读复盘）」按钮判断可用性）
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
            c = find_challenge(items, cid)
            if c is None:
                self._send(404, json.dumps({"error": "not found"}))
                return
            p = _attempts_path_for(c)
            rv = attempts.load_reviews(p, limit=1) if p else []
            latest = None
            if rv:
                r0 = rv[-1]
                latest = {"attempt": r0.get("attempt"), "failure_class": r0.get("failure_class"),
                          "steps": r0.get("steps"), "time_str": r0.get("time_str")}
            self._send(200, json.dumps({"count": _attempts_count(c), "latest": latest,
                                        "max_attempts": _max_attempts()}, ensure_ascii=False))
        elif self.path.startswith("/api/status/"):
            job = jobs.get(self.path.rsplit("/", 1)[-1])
            if not job:
                self._send(404, json.dumps({"error": "no such job"}))
                return
            status = job["status"]
            if status == "running" and job.get("stopped"):
                status = "stopped"  # 已请求停止（单题求解会在下一步真正终止）
            self._send(200, json.dumps({
                "status": status,
                "log": log_tail(job.get("log_path")),
                "flags": flags_from(job),
                "result": job.get("result"),
            }, ensure_ascii=False))
        elif self.path == "/api/flags":
            p = _flags_file()
            body = []
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    body = f.read().splitlines()[-20:]
            self._send(200, json.dumps(body, ensure_ascii=False))
        elif self.path == "/api/config":
            self._send(200, json.dumps(read_env(), ensure_ascii=False))
        elif self.path == "/api/mode":
            self._send(200, json.dumps(mode_status(), ensure_ascii=False))
        elif self.path == "/api/health":
            self._send(200, json.dumps({"problems": HEALTH}, ensure_ascii=False))
        elif self.path == "/api/archive":
            ad = _archive_root()
            entries = []
            if os.path.isdir(ad):
                for name in sorted(os.listdir(ad), reverse=True):
                    p = os.path.join(ad, name)
                    if not os.path.isdir(p):
                        continue
                    flags = []
                    fp = os.path.join(p, "flag.txt")
                    if os.path.exists(fp):
                        with open(fp, encoding="utf-8") as f:
                            flags = [x for x in f.read().splitlines() if x.strip()]
                    entries.append({"id": name, "flags": flags,
                                    "dir": p})
            self._send(200, json.dumps(entries, ensure_ascii=False))
        elif self.path.startswith("/api/kb/search"):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            q = (qs.get("q") or [""])[0].strip()
            kind = (qs.get("kind") or ["all"])[0]
            cat = (qs.get("cat") or [""])[0].strip()
            try:
                top_k = int((qs.get("top_k") or ["10"])[0])
            except ValueError:
                top_k = 10
            self._send(200, json.dumps({"query": q, "cat": cat, "results": _kb_search(q, kind, top_k, cat)},
                                       ensure_ascii=False))
        elif self.path == "/api/kb/playbooks":
            self._send(200, json.dumps(_kb_playbooks(), ensure_ascii=False))
        elif self.path == "/api/kb/cats":
            self._send(200, json.dumps({"cats": _kb_cats()}, ensure_ascii=False))
        elif self.path.startswith("/api/kb/doc"):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            kind = (qs.get("kind") or [""])[0]
            rel = (qs.get("path") or [""])[0]
            title, text, err = _kb_doc(kind, rel)
            if err:
                self._send(404, json.dumps({"error": err}, ensure_ascii=False))
            else:
                self._send(200, json.dumps({"kind": kind, "path": rel, "title": title,
                                            "content": text}, ensure_ascii=False))
        elif self.path.startswith("/api/kb/playbook"):
            u = urlparse(self.path)
            rel = (parse_qs(u.query).get("path") or [""])[0]
            text, err = _kb_read_playbook(rel)
            if err:
                self._send(404, json.dumps({"error": err}, ensure_ascii=False))
            else:
                self._send(200, json.dumps({"path": rel, "content": text}, ensure_ascii=False))
        elif self.path == "/api/type_hints":
            try:
                from agent import type_hints as _type_hints
                self._send(200, json.dumps({"hints": _type_hints.list_hints()}, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"error": "type_hints 加载失败：%s" % exc}, ensure_ascii=False))
        elif self.path.startswith("/api/type_hints/"):
            from urllib.parse import unquote
            hid = unquote(self.path.split("/api/type_hints/", 1)[1].split("?", 1)[0]).strip("/")
            try:
                from agent import type_hints as _type_hints
                h = _type_hints.get_hint(hid)
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"error": "type_hints 加载失败：%s" % exc}, ensure_ascii=False))
                return
            if h is None:
                self._send(404, json.dumps({"error": "type hint not found"}, ensure_ascii=False))
            else:
                self._send(200, json.dumps({
                    "id": h["id"], "title": h["title"], "kind": h["kind"],
                    "kind_label": h["kind_label"], "triggers": h["triggers"],
                    "body": h["body"], "lines": h["lines"],
                }, ensure_ascii=False))
        elif self.path == "/api/prompt_sets":
            try:
                from agent import profiles as _profiles
                self._send(200, json.dumps({"sets": _profiles.prompt_set_options()}, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"error": "prompt_sets 加载失败：%s" % exc}, ensure_ascii=False))
        elif self.path == "/api/coder/config":
            try:
                from agent import coder as _coder
                _cfg = Config.from_env()
                self._send(200, json.dumps({"model": _cfg.model, "base_url": _cfg.base_url,
                                            "system_prompt_chars": len(_coder.CODER_SYSTEM_PROMPT),
                                            "timeout_s": 60}, ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"error": "coder 配置读取失败：%s" % exc}, ensure_ascii=False))
        elif self.path.startswith("/api/prompt_sets/"):
            from urllib.parse import unquote
            pid = unquote(self.path.split("/api/prompt_sets/", 1)[1].split("?", 1)[0]).strip("/")
            try:
                from agent import profiles as _profiles
                from agent.context import estimate_tokens
                pid = _profiles._normalize_prompt_set(pid)
                if pid not in _profiles.PROMPT_SET_IDS:
                    self._send(404, json.dumps({"error": "prompt set not found"}, ensure_ascii=False))
                    return
                if pid == "":
                    text = _profiles.get_profile_prompt(Config.from_env(), prompt_set="")
                    label = "默认（自动）"
                elif pid == "full":
                    text = _profiles.CTF_PROMPT
                    label = _profiles.PROMPT_SET_LABELS["full"]
                else:
                    text = _profiles.ALL_LOCAL_PROMPTS[pid]
                    label = _profiles.PROMPT_SET_LABELS[pid]
                self._send(200, json.dumps({"id": pid, "label": label, "body": text,
                                            "chars": len(text), "est": estimate_tokens(text)},
                                           ensure_ascii=False))
            except Exception as exc:  # noqa: BLE001
                self._send(500, json.dumps({"error": "prompt_sets 加载失败：%s" % exc}, ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    # ---------- 证据 / 审计 / POC（比赛用） ----------
    def _handle_coder(self, req):
        """代码助手窗口：独立对话（POST /api/coder/chat）+ 运行代码（POST /api/coder/run）。

        与解题 Agent 隔离：不写 session、不读题目、不进上下文压缩；提示词是 coder.CODER_SYSTEM_PROMPT。
        """
        try:
            from agent import coder as _coder
            if self.path == "/api/coder/chat":
                messages = req.get("messages") or []
                message = str(req.get("message") or "").strip()
                if not message and not messages:
                    self._send(400, json.dumps({"error": "message 不能为空"}, ensure_ascii=False))
                    return
                if not isinstance(messages, list):
                    self._send(400, json.dumps({"error": "messages 必须是数组"}, ensure_ascii=False))
                    return
                reply = _coder.chat(messages, message)
                self._send(200, json.dumps({"reply": reply, "blocks": _coder.extract_code_blocks(reply),
                                            "model": Config.from_env().model}, ensure_ascii=False))
            elif self.path == "/api/coder/run":
                code = req.get("code") or ""
                if not str(code).strip():
                    self._send(400, json.dumps({"error": "code 不能为空"}, ensure_ascii=False))
                    return
                res = _coder.run_code(code, timeout=req.get("timeout") or 60, work_dir=_coder_work_dir())
                self._send(200, json.dumps(res, ensure_ascii=False))
            else:
                self._send(404, json.dumps({"error": "not found"}, ensure_ascii=False))
        except Exception as exc:  # noqa: BLE001
            self._send(500, json.dumps({"error": "代码助手出错：%s" % exc}, ensure_ascii=False))

    def _handle_evidence(self, req):
        """截图取证 / 审计快照 / POC 模板生成。失败只返回 JSON，不影响 WebUI。"""
        try:
            from evidence import capture, poc, snapshot
        except Exception as e:  # noqa: BLE001
            self._send(500, json.dumps({"error": "evidence 模块不可用：%s" % e}, ensure_ascii=False))
            return
        try:
            if self.path == "/api/evidence/capture":
                entry = capture.capture(label=(req.get("label") or "").strip(),
                                        task=(req.get("task") or "").strip())
                self._send(200, json.dumps({"ok": True, "entry": entry}, ensure_ascii=False))
                return
            if self.path == "/api/evidence/snapshot":
                res = snapshot.build_snapshot(label=(req.get("label") or "").strip(),
                                              model=(req.get("model") or "").strip(),
                                              notes=(req.get("notes") or "").strip())
                self._send(200, json.dumps({
                    "ok": bool(res.get("zip")), "zip": res.get("zip"),
                    "manifest": res.get("manifest_path"),
                    "size_mb": round((res.get("size") or 0) / 1048576, 2),
                    "sessions": res.get("session_count"), "tree": res.get("tree_count"),
                    "warnings": res.get("warnings"), "manifest_info": res.get("manifest"),
                }, ensure_ascii=False))
                return
            if self.path == "/api/evidence/poc":
                items = load_challenges()
                cid = str(req.get("id") or "")
                c = find_challenge(items, cid) if cid else None
                ev = capture.list_evidence()
                shots = [it for it in capture.filter_by_task(ev, cid) if it.get("path")][-6:]
                steps = [{
                    "desc": "复现步骤（自动模板）：%s，截图时间 %s" % (it.get("label") or "截图", it.get("time")),
                    "screenshot": it.get("path"),
                    "caption": it.get("label") or it.get("file"),
                } for it in shots] or [{"desc": "请补充：复现步骤 + 插入截图（先点「截图取证」）"}]
                spec = {
                    "title": req.get("title") or ((c or {}).get("name") or "漏洞 POC（自动模板）"),
                    "vuln_type": req.get("vuln_type") or "待定（请按专家定级口径填写）",
                    "severity_self": req.get("severity_self") or "",
                    "affected": req.get("affected") or ((c or {}).get("target") or "待填：组件/版本"),
                    "discovered_at": time.strftime("%Y-%m-%d %H:%M"),
                    "env": req.get("env") or "比赛现场环境（本地离线）",
                    "description": req.get("description") or ((c or {}).get("description") or "请补充：漏洞位置、触发条件与原理。"),
                    "impact": req.get("impact") or "请补充：影响范围与危害。",
                    "steps": steps,
                    "evidence": req.get("evidence") or "验证证据见截图；如需粘贴命令输出请补充。",
                    "flag": req.get("flag") or "",
                    "remediation": req.get("remediation") or "请补充：修复/加固建议。",
                    "ai_used": True,
                    "ai_discovered": bool(req.get("ai_discovered", True)),
                    "ai_generated": bool(req.get("ai_generated", True)),
                    "tool_name": snapshot.TOOL_NAME,
                    "tool_version": snapshot.TOOL_VERSION,
                    "model": req.get("model") or os.environ.get("MODEL_NAME") or "ling-mini-2.0",
                }
                out = os.path.join(capture.evidence_root(), "poc",
                                   "POC_%s.docx" % time.strftime("%Y%m%d_%H%M%S"))
                res = poc.build_poc(spec, out)
                self._send(200 if not res.get("errors") else 400, json.dumps(res, ensure_ascii=False))
                return
            if self.path == "/api/evidence/writeup":
                from evidence import writeup
                items = load_challenges()
                cid = str(req.get("id") or "")
                c = find_challenge(items, cid) if cid else None
                if cid and c is None:
                    self._send(404, json.dumps({"error": "题目不存在"}, ensure_ascii=False))
                    return
                paths = _challenge_paths(c) if c else {}
                res = writeup.generate(
                    task_name=(c or {}).get("name") or cid,
                    log_dir=paths.get("log_dir"),
                    title=(c or {}).get("name") or "解题复盘",
                    model=(req.get("model") or os.environ.get("MODEL_NAME") or "").strip(),
                    notes=(req.get("notes") or "").strip(),
                    task_id=cid)
                self._send(200, json.dumps(res, ensure_ascii=False))
                return
            self._send(404, json.dumps({"error": "unknown evidence api"}, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            self._send(500, json.dumps({"error": "evidence failed: %s" % e}, ensure_ascii=False))

    # ---------- POST ----------
    def do_POST(self):
        global _job_seq
        req = self._read_json()

        # 登录接口（无需鉴权）：口令正确则种 Cookie
        if self.path == "/api/login":
            if not TOKEN:
                self._send(200, json.dumps({"ok": True}))
                return
            if req and (req.get("token") or "") == TOKEN:
                body = json.dumps({"ok": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Set-Cookie", "wb_token=%s; Path=/; HttpOnly; SameSite=Lax" % TOKEN)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self._send(401, json.dumps({"error": "wrong token"}))
            return

        # 其余接口需鉴权
        if not self._authed():
            self._send(401, json.dumps({"error": "unauthorized"}))
            return

        if req is None:
            self._send(400, json.dumps({"error": "bad json"}))
            return

        # 代码助手窗口（独立对话 + 运行代码）
        if self.path.startswith("/api/coder/"):
            self._handle_coder(req)
            return

        # 证据 / 审计 / POC（比赛用）
        if self.path.startswith("/api/evidence/"):
            self._handle_evidence(req)
            return

        # 比赛/运行目录切换
        if self.path in ("/api/contests", "/api/contests/select"):
            if not RUNTIME_DIR:
                self._send(400, json.dumps({"error": "RUNTIME_DIR 未启用；请在 .env 设置后重启"}, ensure_ascii=False))
                return
            name = (req.get("name") or "").strip()
            if not name:
                self._send(400, json.dumps({"error": "name 不能为空"}, ensure_ascii=False))
                return
            if _has_running_jobs():
                self._send(409, json.dumps({"error": "有任务正在运行，先停止再切换比赛"}, ensure_ascii=False))
                return
            _switch_contest(name)
            self._send(200, json.dumps({"ok": True, "current": CURRENT_CONTEST,
                                        "contests": _list_contests()}, ensure_ascii=False))
            return

        # 新建题目
        if self.path == "/api/challenges":
            with _lock:
                items = load_challenges()
                cname = (req.get("name") or "").strip()
                # 防重：name 决定日志子文件夹名，已存在则拒绝
                if cname and any(c.get("name") == cname for c in items):
                    self._send(400, json.dumps({"error": "名称已存在，请换一个"}, ensure_ascii=False))
                    return
                c = {
                    "id": next_id(items),
                    "name": cname or None,
                    "target": (req.get("target") or "").strip(),
                    "category": (req.get("category") or "").strip(),
                    "description": (req.get("description") or "").strip(),
                    "files": [],
                    "status": "new",
                    "created": time.strftime("%Y-%m-%d %H:%M"),
                }
                items.append(c)
                if RUNTIME_DIR:
                    _ensure_runtime_meta(c)
                save_challenges(items)
            self._send(200, json.dumps(c, ensure_ascii=False))

        # 上传附件（绑定题目）
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/upload"):
            cid = self.path.split("/")[3]
            name = os.path.basename((req.get("name") or "").strip())
            data = req.get("data") or ""
            if not name or not data:
                self._send(400, json.dumps({"error": "name/data required"}))
                return
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
                if c is None:
                    self._send(404, json.dumps({"error": "challenge not found"}))
                    return
                d = upload_dir_of(cid)
                os.makedirs(d, exist_ok=True)
                try:
                    with open(os.path.join(d, name), "wb") as f:
                        f.write(base64.b64decode(data))
                except Exception as e:  # noqa: BLE001
                    self._send(400, json.dumps({"error": "bad base64: %s" % e}))
                    return
                if name not in c["files"]:
                    c["files"].append(name)
                save_challenges(items)
            self._send(200, json.dumps({"ok": True}))

        # 求解
        elif self.path == "/api/solve":
            cid = req.get("id", "")
            mode = req.get("mode") or "auto"
            th = None
            if "type_hint" in req:
                th = str(req.get("type_hint") or "").strip()
                if th:
                    try:
                        from agent import type_hints as _type_hints
                        ok_th = _type_hints.get_hint(th) is not None
                    except Exception:  # noqa: BLE001
                        ok_th = False
                    if not ok_th:
                        self._send(400, json.dumps({"error": "未知的专项提示（题型卡）：%s" % th}, ensure_ascii=False))
                        return
                with _lock:
                    items = load_challenges()
                    c = find_challenge(items, cid)
                    if c is not None:
                        c["type_hint"] = th
                        save_challenges(items)
            ps = None
            if "prompt_set" in req:
                from agent import profiles as _profiles
                ps = _profiles._normalize_prompt_set(str(req.get("prompt_set") or ""))
                if ps not in _profiles.PROMPT_SET_IDS:
                    self._send(400, json.dumps({"error": "未知的提示词选项：%s" % (ps or "(默认)")}, ensure_ascii=False))
                    return
                with _lock:
                    items = load_challenges()
                    c = find_challenge(items, cid)
                    if c is not None:
                        c["prompt_set"] = ps
                        save_challenges(items)
            _job_seq += 1
            jid = "job%d" % _job_seq
            jobs[jid] = {"status": "running", "log_path": None, "result": None, "flag_mode": mode}
            if th is not None:
                jobs[jid]["type_hint"] = th
            if ps is not None:
                jobs[jid]["prompt_set"] = ps
            t = threading.Thread(target=run_job, args=(jid, cid), daemon=True)
            jobs[jid]["thread"] = t
            t.start()
            self._send(200, json.dumps({"job": jid}))

        # T4「再试一次」：重跑同一道题（Agent 会自动注入该题最近 1–2 条 attempt 复盘）
        elif self.path == "/api/retry":
            cid = req.get("id", "")
            mode = req.get("mode") or "auto"
            with _lock:
                items = load_challenges()
            c = find_challenge(items, cid)
            if c is None:
                self._send(404, json.dumps({"error": "题目不存在"}, ensure_ascii=False))
                return
            n = _attempts_count(c)
            if n <= 0:
                self._send(400, json.dumps(
                    {"error": "该题还没有历史复盘：先正常「求解」一次并跑完，再点「再试一次（读复盘）」"},
                    ensure_ascii=False))
                return
            if n >= _max_attempts():
                self._send(400, json.dumps(
                    {"error": "已达最大尝试次数（%d 次，含首次）：请换题或先做复盘；如需继续可调大 .env 的 MAX_ATTEMPTS" % _max_attempts()},
                    ensure_ascii=False))
                return
            th = None
            if "type_hint" in req:
                th = str(req.get("type_hint") or "").strip()
                if th:
                    try:
                        from agent import type_hints as _type_hints
                        ok_th = _type_hints.get_hint(th) is not None
                    except Exception:  # noqa: BLE001
                        ok_th = False
                    if not ok_th:
                        self._send(400, json.dumps({"error": "未知的专项提示（题型卡）：%s" % th}, ensure_ascii=False))
                        return
                with _lock:
                    items2 = load_challenges()
                    c2 = find_challenge(items2, cid)
                    if c2 is not None:
                        c2["type_hint"] = th
                        save_challenges(items2)
            ps = None
            if "prompt_set" in req:
                from agent import profiles as _profiles
                ps = _profiles._normalize_prompt_set(str(req.get("prompt_set") or ""))
                if ps not in _profiles.PROMPT_SET_IDS:
                    self._send(400, json.dumps({"error": "未知的提示词选项：%s" % (ps or "(默认)")}, ensure_ascii=False))
                    return
                with _lock:
                    items2 = load_challenges()
                    c2 = find_challenge(items2, cid)
                    if c2 is not None:
                        c2["prompt_set"] = ps
                        save_challenges(items2)
            _job_seq += 1
            jid = "job%d" % _job_seq
            jobs[jid] = {"status": "running", "log_path": None, "result": None,
                         "flag_mode": mode, "retry": True, "reviews": n}
            if th is not None:
                jobs[jid]["type_hint"] = th
            if ps is not None:
                jobs[jid]["prompt_set"] = ps
            t = threading.Thread(target=run_job, args=(jid, cid), daemon=True)
            jobs[jid]["thread"] = t
            t.start()
            self._send(200, json.dumps({"job": jid, "reviews": n}, ensure_ascii=False))

        # 标记/取消「错误 flag」：写进题目 wrong_flags，重跑时写进题面并让 Agent 跳过
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/wrong_flag"):
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
                if c is None:
                    self._send(404, json.dumps({"error": "challenge not found"}, ensure_ascii=False))
                    return
                wf = [str(x).strip() for x in (c.get("wrong_flags") or []) if str(x).strip()]
                if req.get("clear"):
                    wf = []
                elif req.get("remove"):
                    f = str(req.get("flag") or "").strip()
                    wf = [x for x in wf if x != f]
                else:
                    raw = req.get("flag") or req.get("flags") or ""
                    adds = raw if isinstance(raw, list) else str(raw).splitlines()
                    for f in adds:
                        f = str(f).strip()
                        if f and f not in wf:
                            wf.append(f)
                c["wrong_flags"] = wf
                save_challenges(items)
            self._send(200, json.dumps({"ok": True, "wrong_flags": wf}, ensure_ascii=False))

        # 一键预解压 zip 附件：解到 uploads/<cid>/unpacked_<zip名>/，Agent 直接读（省它自己反复 7z 的步数）
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/unzip"):
            import zipfile as _zipfile
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
            if c is None:
                self._send(404, json.dumps({"error": "challenge not found"}, ensure_ascii=False))
                return
            udir = upload_dir_of(cid)
            zips = [f for f in (c.get("files") or []) if str(f).lower().endswith(".zip")]
            done, errs = [], []
            for fn in zips:
                src = os.path.join(udir, fn)
                if not os.path.exists(src):
                    errs.append("%s: 文件不存在" % fn)
                    continue
                stem = re.sub(r"[^A-Za-z0-9._\u4e00-\u9fff-]+", "_", os.path.splitext(fn)[0])[:60] or "zip"
                dest = os.path.join(udir, "unpacked_" + stem)
                try:
                    with _zipfile.ZipFile(src) as zf:
                        names = zf.namelist()
                        os.makedirs(dest, exist_ok=True)
                        dreal = os.path.realpath(dest)
                        for zi in zf.infolist():
                            if zi.is_dir():
                                continue
                            tgt = os.path.realpath(os.path.join(dest, zi.filename))
                            if not (tgt == dreal or tgt.startswith(dreal + os.sep)):
                                errs.append("%s: 跳过越界路径 %s" % (fn, zi.filename))
                                continue
                            os.makedirs(os.path.dirname(tgt), exist_ok=True)
                            with zf.open(zi) as fin, open(tgt, "wb") as fout:
                                shutil.copyfileobj(fin, fout)
                        done.append({"zip": fn, "dir": dest,
                                     "files": len([n for n in names if not n.endswith("/")])})
                except Exception as e:  # noqa: BLE001
                    errs.append("%s: %s" % (fn, e))
            self._send(200 if not errs else 400,
                       json.dumps({"ok": not errs, "extracted": done, "errors": errs}, ensure_ascii=False))

        # 批量求解（目录 + workers）
        elif self.path == "/api/solve_dir":
            directory = (req.get("dir") or "").strip()
            if not directory:
                self._send(400, json.dumps({"error": "目录不能为空"}))
                return
            d = directory if os.path.isabs(directory) else os.path.join(SRC, directory)
            if not os.path.isdir(d):
                self._send(400, json.dumps({"error": "目录不存在：" + d}))
                return
            try:
                workers = max(1, int(req.get("workers", 3)))
            except (TypeError, ValueError):
                workers = 3
            _job_seq += 1
            jid = "job%d" % _job_seq
            jobs[jid] = {"status": "running", "log_path": None, "result": None}
            t = threading.Thread(target=run_job_dir, args=(jid, directory, workers), daemon=True)
            jobs[jid]["thread"] = t
            t.start()
            self._send(200, json.dumps({"job": jid}))

        # 单题赛马（多模型）
        elif self.path == "/api/solve_race":
            cid = req.get("id", "")
            models = [m.strip() for m in (req.get("models") or "").split(",") if m.strip()]
            if not models:
                self._send(400, json.dumps({"error": "models 不能为空（逗号分隔）"}))
                return
            _job_seq += 1
            jid = "job%d" % _job_seq
            jobs[jid] = {"status": "running", "log_path": None, "result": None}
            t = threading.Thread(target=run_job_race, args=(jid, cid, models), daemon=True)
            jobs[jid]["thread"] = t
            t.start()
            self._send(200, json.dumps({"job": jid}))

        # 批量求解未完成（只解 status!=solved 的题目）
        elif self.path == "/api/solve_all":
            try:
                workers = max(1, int(req.get("workers", 3)))
            except (TypeError, ValueError):
                workers = 3
            _job_seq += 1
            jid = "job%d" % _job_seq
            jobs[jid] = {"status": "running", "log_path": None, "result": None}
            t = threading.Thread(target=run_job_all, args=(jid, workers), daemon=True)
            jobs[jid]["thread"] = t
            t.start()
            self._send(200, json.dumps({"job": jid}))

        # 停止任务（单题求解真正中断；批量/赛马停止刷新但任务继续跑完）
        elif self.path.startswith("/api/stop/"):
            job = jobs.get(self.path.rsplit("/", 1)[-1])
            if not job:
                self._send(404, json.dumps({"error": "no such job"}))
                return
            if job.get("status") == "running":
                job["stopped"] = True
                self._send(200, json.dumps({"ok": True, "stopped": True}))
            else:
                # 已完成/失败的任务不接受「停止」，否则前端状态会被错改成已停止
                self._send(200, json.dumps({"ok": True, "stopped": False, "already": job.get("status")}))

        # 标记已解
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/solved"):
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
                if c is None:
                    self._send(404, json.dumps({"error": "challenge not found"}))
                    return
                c["status"] = "solved"
                c["solved_at"] = time.strftime("%Y-%m-%d %H:%M")
                save_challenges(items)
            self._send(200, json.dumps({"ok": True}))

        # 归档（留痕）
        elif self.path.startswith("/api/challenges/") and self.path.endswith("/archive"):
            cid = self.path.split("/")[3]
            ad, err = archive_challenge(cid)
            if err:
                self._send(404, json.dumps({"error": err}))
                return
            self._send(200, json.dumps({"ok": True, "archive_dir": ad}))

        # 保存配置（.env 白名单键）
        elif self.path == "/api/config":
            try:
                keys = write_env(req)
                self._send(200, json.dumps({"ok": True, "updated": keys}))
            except Exception as e:  # noqa: BLE001
                self._send(500, json.dumps({"error": str(e)}))

        # 切换运行模式（本地 / 云端 预设）
        elif self.path == "/api/mode":
            try:
                res = apply_mode(req)
                self._send(200, json.dumps(res, ensure_ascii=False))
            except Exception as e:  # noqa: BLE001
                self._send(400, json.dumps({"error": str(e)}, ensure_ascii=False))

        else:
            self._send(404, json.dumps({"error": "not found"}))

    # ---------- PUT / DELETE ----------
    def do_PUT(self):
        if not self._authed():
            self._send(401, json.dumps({"error": "unauthorized"}))
            return
        req = self._read_json()
        if req is None:
            self._send(400, json.dumps({"error": "bad json"}))
            return
        if self.path.startswith("/api/challenges/"):
            cid = self.path.split("/")[3]
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
                if c is None:
                    self._send(404, json.dumps({"error": "challenge not found"}))
                    return
                _ensure_runtime_meta(c)
                if "category" in req:
                    c["category"] = (req.get("category") or "").strip()
                if "description" in req:
                    c["description"] = (req.get("description") or "").strip()
                if "name" in req:
                    newname = (req.get("name") or "").strip()
                    # 防重：改名称时若与他人重名则拒绝
                    if newname and any(x.get("name") == newname and x.get("id") != cid for x in items):
                        self._send(400, json.dumps({"error": "名称已存在，请换一个"}, ensure_ascii=False))
                        return
                    c["name"] = newname or None
                if "target" in req:
                    c["target"] = (req.get("target") or "").strip()
                if "flag_mode" in req:
                    c["flag_mode"] = (req.get("flag_mode") or "auto").strip()
                if "type_hint" in req:
                    _thv = str(req.get("type_hint") or "").strip()
                    if _thv:
                        try:
                            from agent import type_hints as _type_hints
                            _okth = _type_hints.get_hint(_thv) is not None
                        except Exception:  # noqa: BLE001
                            _okth = False
                        if not _okth:
                            self._send(400, json.dumps({"error": "未知的专项提示（题型卡）：%s" % _thv}, ensure_ascii=False))
                            return
                    c["type_hint"] = _thv
                if "prompt_set" in req:
                    from agent import profiles as _profiles
                    _psv = _profiles._normalize_prompt_set(str(req.get("prompt_set") or ""))
                    if _psv not in _profiles.PROMPT_SET_IDS:
                        self._send(400, json.dumps({"error": "未知的提示词选项：%s" % (_psv or "(默认)")}, ensure_ascii=False))
                        return
                    c["prompt_set"] = _psv
                save_challenges(items)
            self._send(200, json.dumps({"ok": True}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_DELETE(self):
        if not self._authed():
            self._send(401, json.dumps({"error": "unauthorized"}))
            return
        parts = [p for p in self.path.split("/") if p]
        # /api/challenges/<id>
        if len(parts) == 3 and parts[1] == "challenges":
            cid = parts[2]
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
                if c is None:
                    self._send(404, json.dumps({"error": "challenge not found"}))
                    return
                cd = _challenge_dir(c) if RUNTIME_DIR else ""
                items = [x for x in items if x.get("id") != cid]
                save_challenges(items)
                shutil.rmtree(upload_dir_of(cid), ignore_errors=True)
                if cd and os.path.isdir(cd):
                    shutil.rmtree(cd, ignore_errors=True)
            self._send(200, json.dumps({"ok": True}))
        # /api/challenges/<id>/files/<name>
        elif len(parts) == 5 and parts[1] == "challenges" and parts[3] == "files":
            from urllib.parse import unquote
            cid, name = parts[2], unquote(parts[4])
            with _lock:
                items = load_challenges()
                c = find_challenge(items, cid)
                if c is None:
                    self._send(404, json.dumps({"error": "challenge not found"}))
                    return
                if name in (c.get("files") or []):
                    c["files"].remove(name)
                    save_challenges(items)
                    try:
                        os.remove(os.path.join(upload_dir_of(cid), name))
                    except OSError:
                        pass
            self._send(200, json.dumps({"ok": True}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def log_message(self, *args):  # 静音访问日志
        pass


HEALTH = []  # 启动自检问题列表（L2），main() 时填充，/api/health 返回给前端显示横幅


def startup_check():
    """启动自检（L2）：不调 LLM，只查配置和模块，问题在控制台打印 + 网页横幅提示。"""
    problems = []
    if not os.path.exists(os.path.join(SRC, ".env")):
        problems.append("src\\.env 不存在：复制 .env.example 为 .env 并填入 DEEPSEEK_API_KEY")
    else:
        d = read_env()
        if not d.get("DEEPSEEK_API_KEY"):
            problems.append(".env 里没有 DEEPSEEK_API_KEY：打开网页配置面板填写后保存")
    try:
        import agent.agent  # noqa: F401
        import agent.ai_security  # noqa: F401
    except Exception as e:  # noqa: BLE001
        problems.append("核心模块导入失败：%s（运行 python selftest.py 看详情）" % e)
    try:
        load_challenges()
    except Exception as e:  # noqa: BLE001
        problems.append("题目数据文件损坏：%s" % e)
    if RUNTIME_DIR:
        try:
            d = runtime.contest_dir(_runtime_cfg())
            os.makedirs(d, exist_ok=True)
            test = os.path.join(d, ".write_test")
            with open(test, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(test)
        except Exception as e:  # noqa: BLE001
            problems.append("RUNTIME_DIR 不可写：%s（%s）" % (RUNTIME_DIR, e))
    return problems


def main():
    print("解题 Agent Web 工作台 v3：http://%s:%d" % (HOST, PORT))
    if RUNTIME_DIR:
        print("运行目录：%s（比赛：%s）" % (RUNTIME_DIR, CURRENT_CONTEST))
    else:
        print("运行目录：旧模式（运行数据写在 src/）")
    if TOKEN:
        print("已启用访问口令（WEBUI_TOKEN）。")
    if HOST == "127.0.0.1":
        print("仅本机可访问。Ctrl+C 停止。")
    else:
        print("监听 %s（内网穿透用）。务必已设置 WEBUI_TOKEN 口令！Ctrl+C 停止。" % HOST)
    HEALTH.extend(startup_check())
    if HEALTH:
        print("\n[启动自检] 发现 %d 个问题：" % len(HEALTH))
        for p in HEALTH:
            print("  - " + p)
        print("[启动自检] 建议先解决再求解；也可运行 python selftest.py 做全量自检。\n")
    else:
        print("[启动自检] 通过。")
    try:
        ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    except OSError as e:
        print("\n[启动失败] 无法监听 %s:%d：%s" % (HOST, PORT, e))
        print("常见原因：端口被其他程序占用，或被 Windows 动态保留（WinError 10013 / 10048，重启后可能变化）。")
        print("排查：netstat -ano | findstr :%d" % PORT)
        print("      netsh interface ipv4 show excludedportrange protocol=tcp")
        print("换端口：在 src\\.env 增加一行 WEBUI_PORT=18081（任意空闲端口），再重启 webui；")
        print("        用 contest_start/stop 时也请先设同一 WEBUI_PORT（或 --port）。")
        print("说明：2026-12-19 起默认端口由 8080 改为 18080（当时 8080 在系统保留段 7986–8185 内）。")
        sys.exit(2)


if __name__ == "__main__":
    main()
