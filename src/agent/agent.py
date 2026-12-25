"""ReAct 主循环：思考 -> 行动 -> 观察 -> 迭代，含任务树状态注入。

设计参照：
  - dlongx/CTF_Agent 的 ReAct 思路：LLM 输出 JSON，程序执行工具，把观察喂回。
  - PentestGPT 三模块：reasoning（本文件）/ tool（tools.py）/ parsing（parser.py）分离；
    PTT 任务树状态由 state.py 提供，每轮注入防止长会话上下文丢失。

增强（C022）：
  1. flag 自动兜底：观察结果命中 flag 模式即自动 submit_flag 并强制收尾，
     不再依赖模型自觉调用 submit/finish（消除「解出但没提交、白跑满轮数」）。
  2. 结论黑板：从观察结果自动提取结论——error → 禁止清单；flag → 已验证事实，
     跨会话恢复时直接跳过已证伪方向，避免从零重试。
  3. 失败分类：对观察结果追加「分类提示」，避免对同类失败反复换编码重试。
  4. 低价值轮检测：连续 N 轮无新信息即提示切换方向，防止 15 轮还在侦察。
  5. 调用指纹细化：HTTP 请求按 URL+参数键去重，避免「前 80 字符相同」误伤渐进式尝试。
  6. 观察预算护栏（上下文分段）：主上下文只保留观察的头 60% + 尾 35% + 截断提示，
     细节回 session log / _tool_out 文件；flag 自动提取/自动提交仍用裁剪前的原始 obs。
"""
import hashlib
import json
import os
import re

from .config import Config
from .llm import LLM
from .parser import extract_action
from .session import Session, _sanitize_name
from .state import TaskState, challenge_fingerprint
from .tools import make_tools, work_dir_for
from .profiles import get_profile_prompt
from .advisor import review_flag
from .awd import extract_flags
from . import runtime
from . import attempts
from .timebox import Timebox, timeout_from_env, timeout_result


# system prompt 由赛制 profile 决定（见 profiles.py：ctf / awd / ir）


_KNOWN_FLAG_PREFIXES = (
    "ctfshow", "ctfhub", "hgame", "d3ctf", "TSGCTF", "BJD",
    "cumtctf", "nctf", "susctf", "NSSCTF", "DASCTF",
    "flag", "FLAG", "ctf", "CTF",
)

# 否定 flag 的上下文关键词（"flag不是X"、"X是错误答案" 等）
_NEGATE_RE = re.compile(r"不是|错误|不正确|≠|!=|wrong|incorrect|invalid|不对|并非|此.*答案", re.I)


def _clean_flag(raw):
    """从可能带 marker 前缀的字符串里剥离出干净 flag（保留完整前缀，不丢未知前缀）。

    例：M7f3a9_STARTctfshow{abc} → ctfshow{abc}
    原理：flag 核心是「前缀{内容}」。已知前缀用大小写不敏感匹配（Susctf 能匹配 susctf），
    未知前缀用正则匹配完整「前缀{内容}」，不再从 { 起截断（旧逻辑会丢前缀）。
    """
    raw = (raw or "").strip()
    low = raw.lower()
    best = None  # (位置, -前缀长度)：取最靠左的匹配，同位置取更长前缀
    for pre in _KNOWN_FLAG_PREFIXES:
        idx = low.find(pre.lower() + "{")
        if idx >= 0:
            cand = (idx, -len(pre))
            if best is None or cand < best:
                best = cand
    if best is not None:
        idx = best[0]
        j = raw.find("}", idx)
        if j > idx:
            return raw[idx:j + 1]
    m = re.search(r"[A-Za-z0-9_]{2,32}\{[^}\s]{1,100}\}", raw)
    if m:
        return m.group(0)
    return raw


def _known_flag_prefix(flag):
    """flag 前缀是否已知。已知前缀才自动提交；未知前缀（如密文 Fhfpgs{...}）不自动提交。"""
    return any(flag.lower().startswith(p.lower()) for p in _KNOWN_FLAG_PREFIXES)


def _required_flag_prefix(challenge):
    """从题面提示行取「必须使用 XXX{} 前缀」（由 webui 的 flag 格式行写入）。"""
    m = re.search(r"必须使用\s*([A-Za-z][A-Za-z0-9_]{1,20})\s*\{\s*\}", challenge or "")
    if not m:
        m = re.search(r"使用\s*([A-Za-z][A-Za-z0-9_]{1,20})\s*\{\s*\}\s*格式", challenge or "")
    return m.group(1) if m else ""


def _apply_required_prefix(flag, prefix):
    """把自动提取到的 flag 改成题面要求的前缀（保留花括号内正文）；没有要求则原样返回。"""
    if not prefix:
        return flag
    m = re.match(r"^([A-Za-z0-9_]+)\{([^{}]*)\}$", str(flag or "").strip())
    if not m:
        return flag
    if m.group(1).lower() == prefix.lower():
        return flag
    return prefix + "{" + m.group(2) + "}"


def _extract_negated_flags(challenge):
    """从题目描述提取被否定的 flag（"flag不是X"、"X是错误答案"），自动兜底时跳过。

    解决「用户改题目描述提醒，但自动兜底不听」的问题——把用户明确否定的
    错误答案加入黑名单，flag 自动兜底检测到这些 flag 时不提交。
    """
    negated = set()
    for m in re.finditer(r"[A-Za-z0-9_]{1,32}\{[^}\s]{1,100}\}", challenge or ""):
        flag = m.group(0)
        lo = max(0, m.start() - 30)
        hi = min(len(challenge), m.end() + 30)
        if _NEGATE_RE.search(challenge[lo:hi]):
            negated.add(flag)
    return negated


def _flag_body(flag):
    """取 flag 花括号里的正文（用于识别「只换前缀」的错 flag 变体）。"""
    s = str(flag or "").strip()
    if "{" in s and s.endswith("}"):
        return s[s.index("{") + 1:-1]
    return ""


def _is_negated_flag(flag, negated):
    """flag 是否被题面明确否定：完全相同，或只换了前缀（body 相同）。"""
    s = str(flag or "").strip()
    if not s or not negated:
        return False
    body = _flag_body(s).lower()
    for nf in negated:
        n = str(nf or "").strip()
        if not n:
            continue
        if s == n or s.lower() == n.lower():
            return True
        nb = _flag_body(n).lower()
        if body and nb and body == nb:
            return True
    return False


_PLACEHOLDER_WORDS = {
    "xxx", "xxxx", "xxxxx", "example", "flag_here", "placeholder",
    "your_flag", "yourflag",
}


def _is_placeholder_flag(flag):
    """判断是否占位/示例 flag，避免自动提交误报（如 ctfshow{******}）。

    误报场景：读题目附件源码时，源码里 `flag = b'ctfshow{******}'` 这类
    占位符被当成真 flag 提交，导致任务提前「截断」结束、根本没开始解题。
    """
    if not flag:
        return True
    m = re.search(r"\{([^}\s]*)\}", flag)
    if not m:
        return True
    inner = m.group(1)
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in inner):
        return True  # 二进制乱码里"匹配"到的东西（含控制字符）不是 flag
    if "*" in inner or "?" in inner:
        return True
    if inner.lower() in _PLACEHOLDER_WORDS:
        return True
    if len(inner) < 4:
        return True
    return False


def _classify_output(obs: str) -> str:
    """对观察结果做轻量分类，返回一句提示（不改变原 obs，仅追加提示）。"""
    s = (obs or "").strip()
    if s == "error":
        return "（分类：返回 error=命中 WAF 黑名单/被过滤，请换协议或换参数，不要重复同一协议）"
    if s.startswith("[exit="):
        return "（分类：命令报错。检查命令语法；本机是 Windows cmd，别用 bash 的 for/head/grep 语法）"
    return ""


# ---------- 观察预算护栏（上下文分段）：主上下文只放高信号摘要，细节回文件 ----------
_OBS_CHARS_DEFAULT = 2200   # RRC_OBS_CHARS 默认值；0=关闭护栏
_OBS_HEAD_RATIO = 0.60      # 头部保留比例
_OBS_TAIL_RATIO = 0.35      # 尾部保留比例（落盘指针/_tool_out 路径、分类与 flag 提示都在尾部）
_OBS_NOTICE_FMT = ("\n[观察过长已截断：原 %d 字符；完整输出见 session log / _tool_out 文件（如有），"
                   "可用 read_file 分段查看]\n")


def _env_int(name: str, default: int) -> int:
    """读整数环境变量：空值/非法回退默认；0 合法（RRC_OBS_CHARS=0 表示关闭护栏）。"""
    try:
        raw = str(os.environ.get(name, "")).strip()
        return int(raw) if raw != "" else default
    except (TypeError, ValueError):
        return default


def _obs_chars_from_env() -> int:
    """观察预算字符数：RRC_OBS_CHARS（默认 2200，0=关）。每次调用时读取，便于测试/热更。"""
    return _env_int("RRC_OBS_CHARS", _OBS_CHARS_DEFAULT)


def _guard_observation(obs, limit=None) -> str:
    """观察预算护栏：把送进主上下文的观察裁成「头约 60% + 尾约 35% + 截断提示」。

    - limit=None 时读 RRC_OBS_CHARS；limit <= 0 表示关闭，原样返回。
    - 小观察（len <= limit）原样返回，不追加任何提示。
    - 预留提示自身长度后再分配头/尾，保证裁剪结果总长不超过 limit（预算可控）。
    - 只裁「给 LLM 看的主上下文副本」；flag 自动提取/提交、session log 必须用裁剪前的原始 obs。
    """
    if limit is None:
        limit = _obs_chars_from_env()
    s = str(obs or "")
    if limit <= 0 or len(s) <= limit:
        return s
    notice = _OBS_NOTICE_FMT % len(s)
    body = limit - len(notice)
    if body < 80:
        # 预算极小：退化为直接截断（仍带提示），不崩、不超预算
        short = "\n[观察过长已截断：原 %d 字符]" % len(s)
        keep = max(0, limit - len(short))
        return s[:keep] + short
    head = max(1, int(body * _OBS_HEAD_RATIO))
    tail = max(1, int(body * _OBS_TAIL_RATIO))
    return s[:head] + notice + s[-tail:]


def _shrink_history_thoughts(msgs):
    """压缩历史 assistant 消息里的 thought：与上一轮雷同的置略、过长截短。

    旧 thought 原文仍保留在 session JSONL；这里只压缩送往 LLM 的副本，
    避免同一句环境原因在多轮里反复占上下文、诱导模型继续复读。
    """
    out = []
    prev = ""
    for m in msgs:
        if m.get("role") != "assistant" or not isinstance(m.get("content"), str):
            out.append(m)
            continue
        try:
            obj = json.loads(m["content"])
        except Exception:
            out.append(m)
            continue
        if isinstance(obj, dict):
            th = str(obj.get("thought") or "").strip()
            if th:
                key = th[:40]
                if prev and key == prev:
                    obj["thought"] = "（与上一轮相同，从略）"
                elif len(th) > 120:
                    obj["thought"] = th[:120] + "…"
                prev = key
            out.append({"role": "assistant", "content": json.dumps(obj, ensure_ascii=False)})
        else:
            out.append(m)
    return out


def _action_signature(name: str, arg) -> str:
    """把一次工具调用抽象成签名：优先用 HTTP 请求的 URL+参数键维度。

    学 CHYing ABANDON 的「调用签名层」判断是否原地打转。改进点：
    旧的「去空白前 80 字符」会把「日志投毒」这类仅参数尾部不同的渐进式尝试
    误判为重复，导致有效尝试被停损提示连拦 3 轮。改为按 URL + 参数键做指纹，
    不同 payload 的请求不再误判重复。

    12-18 独立测验发现：read_file/list_dir 的 JSON 参数（{"path": "...", "start": ...}）
    在「去空白前 40 字符」下同一目录所有文件、同一文件所有行段都同签名，导致
    「停损提示」把正常的分段阅读/换文件读取全部拦掉。这里对路径类工具按
    path+start+lines+max_chars+depth 全字段做签名；检索类工具按去引号后的
    query 归一化；其余非 URL 参数改为全文 md5，不再截 40 字。
    """
    if name == "submit_flag":
        return name + ":" + str(arg).strip()
    a = str(arg or "")
    if name == "run_python":
        # 代码整体指纹：任何代码改动都改变指纹，避免 requests+params 字典写法下
        # 「所有请求 URL 相同」导致的有效尝试被误判重复（曾误伤日志投毒渐进式尝试）
        return name + ":" + hashlib.md5(a.encode("utf-8", "ignore")).hexdigest()[:12]
    if name == "run_cmd":
        # 命令全文（去空白）md5：curl 命令即使 URL/Header 相同，仅 -d 载荷不同也必须
        # 算不同调用（12-20 c8：模型连发不同 payload 的 curl 全被停损提示拦掉）。
        # 必须放在 URL 指纹分支之前——URL 分支看不到 POST body，会误判相同。
        return name + ":" + hashlib.md5("".join(a.split()).encode("utf-8", "ignore")).hexdigest()[:16]
    # 提取完整 URL（含查询串，到空白/引号/右括号为止）
    m = re.search(r"(https?://[^\s'\"\)]+)", a)
    if m:
        u = m.group(1)
        path = u.split("?")[0]
        # 参数键值对（值截断到 50 字符：既区分不同 payload，又避免超长 payload 让指纹发散）
        params = re.findall(r"[?&]([A-Za-z0-9_]+)=([^&\s'\"]*)", u)
        kvs = sorted((k, v[:50]) for k, v in params)
        return name + ":" + path + "|" + "|".join("%s=%s" % kv for kv in kvs)
    if name in ("read_file", "list_dir"):
        # 路径类工具：必须保留 path 与 start/lines/depth；同一文件不同区间不算重复，
        # 同一目录下不同文件也不算重复。
        key = re.sub(r"\s+", "", a)
        try:
            obj = json.loads(a)
        except Exception:
            obj = None
        if isinstance(obj, dict):
            parts = [str(obj.get("path", "")).strip()]
            for k in ("start", "lines", "max_chars", "depth"):
                if k in obj:
                    parts.append("%s=%s" % (k, str(obj.get(k)).strip()))
            key = "|".join(parts)
        return name + ":" + key
    if name in ("search_skill", "search_knowledge", "search_wp", "search_cases"):
        # 检索词：去掉引号/空白差异（同一 query 加不加引号都算重复）
        q = re.sub(r"[\"'“”‘’\s]+", "", a)
        return name + ":" + q[:120]
    if name == "run_cmd":
        # 整条命令去空白后取 md5：curl 命令的 URL/头都相同、只有 -d 载荷不同时，
        # 只取前 200 字会把不同 payload 误判成同一调用（12-20 c8 独立测验：
        # 模型对 /api/chat 连发 8 条不同 payload 的 curl 全被「停损提示」拦掉）。
        return name + ":" + hashlib.md5("".join(a.split()).encode("utf-8", "ignore")).hexdigest()[:16]
    if name == "finish":
        return name + ":" + a.strip()[:200]
    return name + ":" + hashlib.md5(a.encode("utf-8", "ignore")).hexdigest()[:12]


def detect_stall(history: list, name: str, arg, limit: int = 3) -> bool:
    """停损检测：历史中相同签名达到 limit 次，则本次调用判定为原地打转。"""
    sig = _action_signature(name, arg)
    return sum(1 for s in history if s == sig) >= limit


_PATH_TOOL_JSON_KEYS = ("start", "lines", "max_chars", "depth")


def _fold_action_input(arg):
    """把 action_input 归一化成字符串参数（供 run_cmd/read_file 等工具使用）。

    - dict 且含 start/lines/max_chars/depth（read_file/list_dir 的多字段参数）：
      整体 JSON 序列化，不能只折成 path（会丢 start/lines/depth）。
    - dict 只有一个常见主键（command/cmd/code/query/flag/text/path）：折成该字符串。
    - 其它 dict/list：JSON 序列化；None → ""；最后统一 strip。
    """
    if isinstance(arg, dict):
        if any(k in arg for k in _PATH_TOOL_JSON_KEYS):
            arg = json.dumps(arg, ensure_ascii=False)
        else:
            for k in ("command", "cmd", "code", "query", "flag", "text", "path"):
                if k in arg and isinstance(arg[k], (str, int, float)):
                    arg = arg[k]
                    break
            else:
                arg = json.dumps(arg, ensure_ascii=False)
    elif isinstance(arg, list):
        arg = json.dumps(arg, ensure_ascii=False)
    if arg is None:
        arg = ""
    return str(arg).strip()


class Agent:
    def __init__(self, config: Config, task_name: str = None, stop_check=None,
                 work_dir=None, log_dir=None, state_path=None, prompt_set=""):
        self.config = config
        self.task_name = task_name  # 稳定的题目标识（跨会话记忆 key，描述修改后记忆不丢）
        self.llm = LLM(config)
        if runtime.runtime_root(config) and config.flag_file in ("", "flags.txt"):
            config.flag_file = runtime.flags_file(config)
        paths = {}
        if not work_dir and not log_dir and not state_path and runtime.runtime_root(config):
            paths = runtime.challenge_paths(config, cid=None, name=task_name or "task")
        self._state_path = state_path or paths.get("state_path")
        self.work_dir = self._make_work_dir(task_name, work_dir or paths.get("work_dir"))
        self.tools = make_tools(config, work_dir=self.work_dir)
        self.session = Session(log_dir or paths.get("log_dir") or config.log_dir,
                               None if (log_dir or paths.get("log_dir")) else task_name)
        self.state = TaskState()
        self.system_prompt = get_profile_prompt(config, prompt_set=prompt_set)
        self.session.messages.append({"role": "system", "content": self.system_prompt})
        self._recent = []  # 已执行动作的签名历史（停损检测用）
        self.stop_check = stop_check  # 外部停止回调（Web 工作台的"停止"按钮）
        self._parse_fail = 0  # 连续解析失败计数（防模型发疯空转烧 token）

    def _make_work_dir(self, task_name, override=None):
        """题目临时工作目录：优先显式路径，其次 RUNTIME_DIR，最后旧 temp_work/<题目名>/。"""
        if override:
            os.makedirs(override, exist_ok=True)
            return os.path.abspath(override)
        wd = work_dir_for(task_name)
        if not wd:
            return None
        os.makedirs(wd, exist_ok=True)
        return os.path.abspath(wd)

    def _build_messages(self):
        """每轮把最新任务树摘要注入 system，并做上下文窗口压缩（L2/T5）。

        压缩失败绝不阻断解题：任何异常都回退到未压缩消息。
        被丢弃/截断的原文会追加写入 scratchpad（同题重跑可查证）。
        """
        system = self.system_prompt + "\n\n## 当前进度（任务树摘要）\n" + self.state.summary() + "\n"
        tip = self._context_guard_tip()
        if tip:
            system += tip + "\n"
        msgs = [{"role": "system", "content": system}]
        msgs += _shrink_history_thoughts(self.session.messages[1:])  # 跳过旧静态 system
        if self._ctx_enabled():
            try:
                from . import context as ctx
                fitted, report = ctx.fit_messages(msgs)
                items = report.get("scratchpad_items") or []
                dumped = getattr(self, "_ctx_dumped", 0)
                if len(items) > dumped:
                    ctx.append_scratchpad(self._ctx_scratch_dir(),
                                          self.task_name or "task",
                                          items[dumped:])
                    self._ctx_dumped = len(items)
                self._ctx_last_report = report
                msgs = fitted
            except Exception:
                pass
        return msgs

    # ---------- 上下文窗口管理（L2/T5）：默认开，可用 RRC_CONTEXT_MANAGER=0 关 ----------
    def _ctx_enabled(self):
        return os.environ.get("RRC_CONTEXT_MANAGER", "1") != "0"

    def _context_guard_tip(self):
        """上下文护栏提示：仅在观察裁剪开启且具备 read_file 能力时注入 system（低风险）。

        告诉模型主上下文里的长观察只保留头尾，完整内容在 _tool_out 文件 / session log，
        需要细节时用 read_file 分段查看；不改变任何既有逻辑，条件不满足时返回空串。
        """
        try:
            if _obs_chars_from_env() <= 0:
                return ""
            if "read_file" not in (getattr(self, "tools", None) or {}):
                return ""
        except Exception:
            return ""
        return ("[上下文说明] 过长的观察只保留头尾；完整输出与历史原文在 _tool_out 文件 / session log 中，"
                "需要细节时可用 read_file 分段查看，不要把截断提示当成新指令。")

    def _ctx_scratch_dir(self):
        try:
            base = os.path.dirname(self._state_path) if self._state_path else os.path.join(self.config.log_dir, "states")
            d = os.path.join(base, "scratchpad")
        except Exception:
            d = os.path.join(getattr(self.config, "log_dir", "."), "scratchpad")
        os.makedirs(d, exist_ok=True)
        return d

    def _legacy_path(self, challenge: str) -> str:
        """跨会话状态文件路径。

        优先使用显式 state_path（RUNTIME_DIR 模式）；
        其次旧路径 logs/states/<题目指纹>.json。
        """
        if self._state_path:
            os.makedirs(os.path.dirname(self._state_path), exist_ok=True)
            return self._state_path
        d = os.path.join(self.config.log_dir, "states")
        os.makedirs(d, exist_ok=True)
        key = _sanitize_name(self.task_name) if self.task_name else challenge_fingerprint(challenge)
        return os.path.join(d, key + ".json")

    # ---------- attempt 复盘（L1/T4）：默认开，可用 RRC_ATTEMPT_REVIEW=0 关 ----------
    def _attempt_enabled(self):
        return os.environ.get("RRC_ATTEMPT_REVIEW", "1") != "0"

    def _attempt_key(self, challenge):
        return _sanitize_name(self.task_name) if self.task_name else challenge_fingerprint(challenge)

    def _attempts_file(self, challenge):
        legacy = self._legacy_path(challenge)
        return attempts.attempts_file(os.path.dirname(legacy), self._attempt_key(challenge))

    def _clean_reviews(self, reviews):
        """剔除复盘里被否定 flag（含只换前缀的变体）的痕迹，并把这类尝试标成「提交错flag」。

        解决重跑时历史复盘还带着上一轮错 flag（如 "沿已验证结论推进：flag=DEMO{example}"），
        模型照着再提交一次的问题；同时给历史注入瘦身。
        """
        neg = list(getattr(self, "_negated_flags", None) or [])
        if not reviews or not neg:
            return reviews
        bodies = {_flag_body(n).lower() for n in neg if _flag_body(n)}

        def bad(s):
            t = str(s)
            if any(n in t for n in neg):
                return True
            tl = t.lower()
            return any(b in tl for b in bodies)

        out = []
        for r in reviews:
            r = dict(r)
            acts = list(r.get("actions") or [])
            wrong = [a for a in acts if str(a).lower().startswith("submit_flag") and bad(a)]
            r["actions"] = [a for a in acts if not bad(a)]
            for k in ("next_actions", "avoid", "errors", "findings"):
                if isinstance(r.get(k), list):
                    r[k] = [x for x in r[k] if not bad(x)]
            if wrong or r.get("failure_class") == "wrong_flag":
                r["failure_class"] = "wrong_flag"
                # 之前「疑似 flag→先核对再提交」的 next_actions 对错 flag 复盘是误导，直接丢掉
                r["next_actions"] = ["上次提交的 flag 已判错：不要再提交它，也别改前缀重试；按题面重新找真 flag"]
            out.append(r)
        return out

    def _inject_attempt_history(self, challenge):
        """重跑同题时注入上次复盘（≤420 字符，已剔除被否定 flag 的痕迹），不改主流程。"""
        if not self._attempt_enabled():
            return
        try:
            reviews = attempts.load_reviews(self._attempts_file(challenge), limit=1)
            reviews = self._clean_reviews(reviews)
            history = attempts.render_history(reviews, max_chars=300)
            if history:
                self.session.messages.append({"role": "user", "content": history})
                self.session.log("attempt_history", history)
        except Exception:
            pass

    def _save_attempt(self, challenge, result):
        """solve 结束后落盘结构化复盘；异常吞掉，绝不影响解题结果。"""
        if not self._attempt_enabled():
            return
        path = self._attempts_file(challenge)
        review = attempts.build_review(
            task_name=self._attempt_key(challenge),
            challenge=challenge,
            result=result,
            steps=self.session.steps,
            state=self.state,
            model=getattr(self.config, "model", ""),
        )
        attempts.save_review(path, review)

    def solve(self, challenge: str) -> dict:
        """solve 包装：主流程不变，结束后落盘 attempt 复盘（失败不阻断）。"""
        result = self._solve_impl(challenge)
        try:
            self._save_attempt(challenge, result)
        except Exception:
            pass
        return result

    def _solve_impl(self, challenge: str) -> dict:
        self.state.goal = challenge[:200]
        # 本轮真实拿到的 flag（提交成功才算）；finish 无 flag → ok=False（不再把「结束」当「已解出」）
        self._captured_flags = []
        # 提取题目描述里被用户明确否定的错误答案，flag 自动兜底时跳过
        self._negated_flags = _extract_negated_flags(challenge)
        self._required_prefix = _required_flag_prefix(challenge)

        # 跨会话记忆（学 CHYing ProgressCompiler）：同一道题重跑时恢复上次进度。
        # 新版优先恢复「已验证结论」与「禁止清单」，直接跳过已证伪方向，不从零重试。
        legacy_path = self._legacy_path(challenge)
        if os.path.exists(legacy_path):
            prev = TaskState.load(legacy_path)
            if prev.findings or prev.tried or prev.facts or prev.excluded:
                self.state.findings = prev.findings
                self.state.facts = prev.facts
                self.state.excluded = prev.excluded
                self.state.tried = prev.tried
                self.state.todo = prev.todo
                # 「之前解过」只在真解出过（复盘 ok=True，即拿到并提交过 flag）时才说；
                # 上轮没解出只是「上轮笔记」——旧版把 finish 无 flag 也记 ok=True，导致误注入「已解出」。
                _prev_solved = False
                try:
                    if self._attempt_enabled():
                        _prev_solved = any(bool(r.get("ok"))
                                           for r in attempts.load_reviews(self._attempts_file(challenge), limit=50))
                except Exception:
                    _prev_solved = False
                if _prev_solved:
                    hint = ("[跨会话记忆] 这道题之前已解出（拿到过 flag）：已验证结论 %d 条、禁止重复方向 %d 个、已尝试 %d 个。"
                            "优先基于结论继续，跳过禁止重复的方向，不要从零重试。"
                            % (len(prev.facts), len(prev.excluded), len(prev.tried)))
                else:
                    hint = ("[跨会话记忆·上轮笔记] 同一道题上轮未解出：上轮留下已验证结论 %d 条、禁止重复方向 %d 个、已尝试 %d 个。"
                            "这些只是上轮线索和教训（不是已解出的答案），可参考但别当最终结论，优先继续验证。"
                            % (len(prev.facts), len(prev.excluded), len(prev.tried)))
                self.session.messages.append({"role": "user", "content": hint})
                self.session.log("legacy", hint)

        if getattr(self, "_negated_flags", None) and self.state.facts:
            # 上一轮可能已把被否定的错 flag 写进 facts（如 flag=CTF{xxx}）；重跑必须剔除，否则永远当结论
            self.state.facts = [f for f in self.state.facts
                                if not any(nf in str(f) for nf in self._negated_flags)]
        self.session.messages.append({"role": "user", "content": challenge})
        self.session.log("challenge", challenge)
        self._inject_attempt_history(challenge)
        tb = Timebox(getattr(self.config, "task_timeout", timeout_from_env()))
        self._timebox = tb

        _low_value = 0  # 连续低价值轮计数（连续无新信息则强制换方向）
        _read_streak = 0  # 连续 read_file/list_dir 计数（≥3 只给温和提示、不阻断）

        for i in range(1, self.config.max_steps + 1):
            # 外部停止检查：Web 工作台点"停止"后，下一轮开始前终止（不烧多余 token）
            if self.stop_check and self.stop_check():
                self.state.save(legacy_path)
                self.session.log("finish", "已被用户停止")
                return {"ok": False, "thought": "已被用户停止", "steps": i,
                        "findings": list(self.state.findings)}

            # T6 时间盒：单题 wall-clock 到期 → 保存黑板、写 finish、返回 timed_out（复盘照常落盘）
            if tb.expired():
                self.state.save(legacy_path)
                self.session.log("finish", "时间盒到期，已暂停（%s）" % tb.describe())
                return timeout_result(i, self.state.findings, self.state.facts,
                                      tb.limit_s, tb.elapsed())

            text = self.llm.chat(self._build_messages())
            # LLM 调用失败（余额不足/Key 无效/网络）≠ 模型输出异常：
            # 立即终止并报告真实原因，不再重试烧步数，也不误触发"解析失败"熔断
            if text.startswith("[LLM 调用失败]"):
                self.state.save(legacy_path)
                self.session.log("finish", "LLM 调用失败，已终止")
                if "402" in text or "Insufficient" in text:
                    msg = ("API 余额不足（402）：DeepSeek 账户需要充值，"
                           "或更换有效的 DEEPSEEK_API_KEY 后重试。")
                elif "401" in text or "Invalid" in text or "Authentication" in text:
                    msg = "API Key 无效（401）：请检查 .env 里的 DEEPSEEK_API_KEY 是否正确。"
                else:
                    msg = "LLM 调用失败：" + text
                return {"ok": False, "thought": msg, "steps": i,
                        "findings": list(self.state.findings)}
            self.session.messages.append({"role": "assistant", "content": text})
            self.session.log("step", {"round": i, "model": text})

            action = extract_action(text)
            if action is None:
                self._parse_fail += 1
                if self._parse_fail >= 3:
                    self.state.save(legacy_path)
                    self.session.log("finish", "连续解析失败，已终止")
                    return {"ok": False,
                            "thought": "连续 %d 轮输出无法解析，已终止（模型输出异常，建议换模型重试）"
                            % self._parse_fail,
                            "steps": i, "findings": list(self.state.findings)}
                self.session.messages.append({
                    "role": "user",
                    "content": "你的输出不是合法 JSON，请重新输出一个 JSON 对象。",
                })
                continue
            self._parse_fail = 0

            name = str(action.get("action", "") or "").strip()
            # 小模型/微调模型常写别名（run_command/shell 等）；归一化到真实工具名。
            _alias = {
                "run_command": "run_cmd", "shell": "run_cmd", "bash": "run_cmd",
                "terminal": "run_cmd", "exec": "run_cmd", "command": "run_cmd",
                "execute_command": "run_cmd", "cmd": "run_cmd",
                "python": "run_python", "execute_python": "run_python", "py": "run_python",
                "search": "search_knowledge", "knowledge": "search_knowledge",
                "search_knowledge_base": "search_knowledge",
                "skill": "search_skill", "search_solutions": "search_skill",
                "wp": "search_wp", "writeup": "search_wp", "writeups": "search_wp",
                "case": "search_cases", "cases": "search_cases",
                "list": "list_dir", "ls": "list_dir", "dir": "list_dir",
                "listdir": "list_dir", "list_directory": "list_dir",
                "list_files": "list_dir",
                "read": "read_file", "cat": "read_file", "readfile": "read_file",
                "read_text": "read_file", "view_file": "read_file",
                "submit": "submit_flag", "flag": "submit_flag", "finish_task": "finish",
            }
            name = _alias.get(name.lower(), name)

            _allowed = "、".join(list(self.tools) + ["finish"])
            if name not in self.tools and name != "finish":
                obs = (f"无效 action：{name}。只能使用：{_allowed}。"
                       f"请重新输出一个合法 JSON，不要造工具名。")
                self.session.log("observation", {"action": name, "input": "", "output": obs})
                self.session.messages.append({"role": "user", "content": "观察结果：\n" + obs})
                continue

            arg = _fold_action_input(action.get("action_input", ""))

            if name in ("run_cmd", "run_python", "read_file", "search_knowledge", "search_skill",
                        "search_wp", "search_cases") and not arg:
                obs = f"action_input 不能为空：{name} 需要一个字符串参数。请重新输出。"
                self.session.log("observation", {"action": name, "input": "", "output": obs})
                self.session.messages.append({"role": "user", "content": "观察结果：\n" + obs})
                continue
            if name == "submit_flag" and (not arg or arg in {"<FLAG>", "flag{...}", "{flag}", "FLAG"}):
                obs = "flag 为空或占位符，已拒绝提交；请先从输出中提取真实 flag。"
                self.session.log("observation", {"action": name, "input": arg, "output": obs})
                self.session.messages.append({"role": "user", "content": "观察结果：\n" + obs})
                continue

            thought = action.get("thought", "")
            note = action.get("note", "")

            # 把进度写进任务树（防止上下文丢失）
            if note:
                self.state.add_finding(note)
            if name != "finish":
                self.state.add_tried(f"{name}: {str(arg)[:80]}")

            if name == "finish":
                self.state.save(legacy_path)  # 存遗产，供重跑同题时恢复
                self.session.log("finish", thought or "任务结束")
                _fl = list(dict.fromkeys(getattr(self, "_captured_flags", []) or []))
                return {"ok": bool(_fl), "finished": True, "flags": _fl,
                        "thought": thought, "steps": i,
                        "findings": list(self.state.findings),
                        "facts": list(self.state.facts)}

            # 否定 flag 硬拦截：题面/用户明确判错的 flag（含只换前缀的变体）禁止提交。
            # 之前只在自动兜底分支查 _negated_flags，模型手动 submit_flag 时绕过了（1218test 三轮失败主因）。
            if name == "submit_flag" and _is_negated_flag(arg, self._negated_flags):
                obs = ("[已拒绝提交] %s 已被题面明确标注为错误答案（换前缀也无效），已拦截，未记录到 flags。"
                       "不要再提交它，也不要只换前缀重试；请重新从题面/附件/数据中找真正的 flag。" % arg)
                self.session.log("observation", {"action": name, "input": arg, "output": obs})
                self.session.messages.append({"role": "user", "content": "观察结果：\n" + obs})
                continue

            # 停损检测（学 CHYing ABANDON）：同一动作重复过多 = 原地打转，
            # 拦截本次执行并强制 LLM 换方向，避免烧 token 也避免浪费步数。
            if detect_stall(self._recent, name, arg, self.config.stall_limit):
                obs = (f"[停损提示] 相同调用已执行 {self.config.stall_limit} 次，"
                       f"重复执行不会有新结果。请说明「本次与上次的差异」或改用不同参数/命令；"
                       f"若确认无进展则换方向。")
                self.session.log("observation", {"action": name, "input": arg, "output": obs})
                self.session.messages.append({"role": "user", "content": f"观察结果：\n{obs}"})
                continue

            # 顾问审查（可选）：submit_flag 前用第二个 LLM 复核，抑制幻觉
            if name == "submit_flag" and self.config.advisor:
                review = review_flag(self.config, challenge, arg)
                if not review.get("可信", True):
                    obs = f"[顾问警告] flag 可能不可信：{review.get('理由', '')}。请复核后重新提交。"
                    self.session.log("observation", {"action": name, "input": arg, "output": obs})
                    self.session.messages.append({"role": "user", "content": f"观察结果：\n{obs}"})
                    continue

            if name not in self.tools:
                obs = f"未知工具：{name}。可用工具：{list(self.tools)}"
            else:
                obs = self.tools[name](arg)
            # 只有提交成功（工具回执「flag 已记录」）才算本轮拿到 flag；finish 无 flag → ok=False
            if name == "submit_flag" and "flag 已记录" in (obs or ""):
                _f = str(arg).strip()
                if _f and _f not in self._captured_flags:
                    self._captured_flags.append(_f)

            self._recent.append(_action_signature(name, arg))  # 记入停损检测历史
            self.session.log("observation", {"action": name, "input": arg, "output": obs})

            # ---- 结论自动提取（P0-2）：error → 禁止清单；flag → 已验证事实 ----
            detected_flags = []
            if name in ("run_cmd", "run_python", "read_file"):
                s = (obs or "").strip()
                if s == "error":
                    brief = "".join(str(arg).split())[:60]
                    self.state.add_excluded("被 WAF 过滤(返回 error): " + brief)
                    self.state.add_fact("输入含被过滤关键字时返回 error")
                else:
                    for fl in extract_flags(obs):
                        clean = _clean_flag(fl)
                        if _is_placeholder_flag(clean):
                            continue  # 占位符/示例 flag（如 ctfshow{******}）不记录不提交
                        clean = _apply_required_prefix(clean, getattr(self, "_required_prefix", ""))
                        if _is_negated_flag(clean, self._negated_flags):
                            # 用户明确否定的错误答案，不提交（解决"提醒了也不听"）
                            self.state.add_fact("否定flag(不提交): " + clean)
                            continue
                        if not _known_flag_prefix(clean):
                            # 未知前缀：可能是密文/中间结果，只记录候选，不自动提交
                            self.state.add_fact("候选flag(待确认): " + clean)
                            continue
                        detected_flags.append(clean)
                        self.state.add_fact("flag=" + clean)
                    if re.search(r"(^|\s)error(\s|$)", obs):
                        self.state.add_fact("批量探测中部分输入返回 error（被 WAF 过滤）")

            # ---- flag 自动兜底（P0-1）----
            # flag_mode：auto=提交并中断 / record=记录但不中断(长线多flag) / off=不自动提交
            flag_hint = ""
            if detected_flags and self.config.flag_mode != "off":
                flag = detected_flags[0]
                for _f in detected_flags:
                    if _f not in self._captured_flags:
                        self._captured_flags.append(_f)
                submit_msg = self.tools["submit_flag"](flag)
                self.session.log("observation", {"action": "submit_flag", "input": flag, "output": submit_msg})
                if self.config.flag_mode == "record":
                    # 长线模式：记录但不中断，提示模型继续解下一个场景/flag
                    flag_hint = ("\n[已自动记录 flag: %s] 这是长线渗透测试，还有后续场景/flag，"
                                 "请继续解下一个场景，不要 finish。" % flag)
                else:
                    # auto 模式：提交 + 强制收尾
                    self.state.save(legacy_path)
                    self.session.log("finish", "已自动提取并提交 flag: " + flag)
                    return {"ok": True, "thought": "已自动提取并提交 flag: " + flag,
                            "steps": i, "finished": True,
                            "flags": list(dict.fromkeys(self._captured_flags)),
                            "findings": list(self.state.findings),
                            "facts": list(self.state.facts)}

            # ---- 失败分类提示（P1-7）----
            hint = _classify_output(obs)
            display_obs = obs + ("\n" + hint if hint else "") + flag_hint

            # ---- 连续 read_file 温和提示（12-20，路线2调整）：不阻断，只提醒该动手验证 ----
            if name in ("read_file", "list_dir"):
                _read_streak += 1
            else:
                _read_streak = 0
            if _read_streak >= 3 and _read_streak % 3 == 0:
                display_obs += ("\n[提示] 已连续 %d 次 read_file/list_dir。若关键信息已到手，"
                                "下一步优先用 run_python / run_cmd 验证或开干；"
                                "先列结论再读下一个文件。" % _read_streak)

            # ---- 低价值轮检测（P2-9）：连续无新信息则强制换方向 ----
            cur = len(self.state.facts) + len(self.state.excluded) + len(self.state.findings)
            prev_count = getattr(self, "_state_count", cur)
            self._state_count = cur
            if cur == prev_count and name in ("run_cmd", "run_python"):
                _low_value += 1
                if _low_value >= 2:
                    display_obs += ("\n[提示] 连续 %d 轮没有新信息，请总结失败原因假设，"
                                    "并切换方向或验证点，不要原地打转。" % _low_value)
            else:
                _low_value = 0

            # ---- 观察预算护栏（上下文分段）：主上下文只留头尾，原始 obs 仍用于 flag 提取/日志 ----
            display_obs = _guard_observation(display_obs)

            self.session.messages.append({"role": "user", "content": f"观察结果：\n{display_obs}"})

        self.state.save(legacy_path)  # 未完成也存遗产：结论/禁止清单下次不再重复
        return {"ok": False, "thought": "达到最大步数仍未完成",
                "steps": self.config.max_steps,
                "findings": list(self.state.findings),
                "facts": list(self.state.facts)}
