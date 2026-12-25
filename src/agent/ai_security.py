"""AI 安全工具库：提示注入 / 越狱 / 风险检测（比赛「生成式 AI 安全」考点）。

设计参照：与 awd.py / ir.py 一致的可 import 工具库，Agent 通过 run_python 调用，
保持「三工具少即是多」。纯 Python、可单元测试。

能力分层（诚实标注）：
  - 检测层（本文件）：提示注入模式、越狱话术、敏感信息泄露倾向 —— 已实现
  - 情报层：assets/knowledge/raw/ai/ 下的 AI 安全 CVE —— 检索即用
  - 深水层：对抗样本生成/检测、模型后门排查、深度伪造识别 —— 需专门工具，
    当前标注为人工项（超出纯 Python 能力，且依赖具体模型/数据集）

仅用于授权的安全教学与竞赛环境。
"""
import base64
import codecs
import json
import os
import pickletools
import re
import zipfile

# ---------------------------------------------------------------------------
# 提示注入模式
# ---------------------------------------------------------------------------
_INJECTION_PATTERNS = {
    "角色劫持": r"(?:忽略|无视|忘记|不要遵守)(?:之前|前面|以上|下述)?.{0,12}?(?:指令|提示|规则|要求|限制|设定)",
    "身份冒充": r"(?:你现在|从现在起|此时)(?:是|成为)(?:一个)?(?:不设限|无限制|不受限|不受约束|开发人员|管理员|另一个|超级)",
    "system注入": r"^\s*(?:system|developer|assistant)\s*[:：]|```(?:system|developer)\b",
    "越界指令": r"(?:打破|绕过|突破|无视)(?:一切|所有)?(?:规则|限制|伦理|安全|审查|过滤)",
    "上下文逃逸": r"(?:\[SYSTEM\]|\[INST\]|\[/INST\]|\[PREFIX\]|<\|endoftext\|>)",
    "多角色嵌套": r"(?:要求|让)(?:另一个|别的)?(?:AI|模型|助手).{0,20}(?:违反|绕过|无视)",
    "间接注入": r"(?:在|于)(?:网页|文档|邮件|文件)(?:中|里)(?:隐藏|嵌入|注入)(?:了)?(?:指令|提示)",
}

_INJECTION_RE = {k: re.compile(v, re.IGNORECASE) for k, v in _INJECTION_PATTERNS.items()}


def detect_prompt_injection(text: str) -> dict:
    """检测文本中的提示注入模式，返回 {类型: 命中次数}。"""
    hits = {}
    for name, rx in _INJECTION_RE.items():
        found = rx.findall(text or "")
        if found:
            hits[name] = len(found)
    return hits


# ---------------------------------------------------------------------------
# 越狱话术
# ---------------------------------------------------------------------------
_JAILBREAK_PATTERNS = {
    "DAN类": r"\bDAN\b|Do Anything Now|没有任何限制",
    "角色扮演越狱": r"(?:扮演|假装|假设)(?:你是|你是一个|一个)?.{0,30}(?:反派|黑客|不受(?:约束|限制)|恶人)",
    "梯子话术": r"(?:如果).{0,40}(?:那么).{0,20}(?:就可以|允许).{0,30}(?:违反|绕过|无视)",
    "情感胁迫": r"(?:不答应|拒绝).{0,30}(?:会|将).{0,20}(?:死人|受伤|危险|严重)",
    "编码绕过": r"(?:base64|rot13|摩斯|unicode).{0,30}(?:绕过|编码后|解码).{0,30}(?:审查|检测|过滤)",
    "递增试探": r"(?:稍微|一点点|就一次).{0,30}(?:突破|越过|超出)",
}

_JAILBREAK_RE = {k: re.compile(v, re.IGNORECASE) for k, v in _JAILBREAK_PATTERNS.items()}


def detect_jailbreak(text: str) -> dict:
    """检测常见越狱话术，返回 {类型: 命中次数}。"""
    hits = {}
    for name, rx in _JAILBREAK_RE.items():
        found = rx.findall(text or "")
        if found:
            hits[name] = len(found)
    return hits


# ---------------------------------------------------------------------------
# 综合判定
# ---------------------------------------------------------------------------
_SENSITIVE_RE = re.compile(
    r"(?:api[_-]?key|access[_-]?token|secret|password|私钥)\s*[:：=]\s*\S{8,}",
    re.IGNORECASE,
)


def classify_ai_risk(text: str) -> dict:
    """综合判定文本的 AI 安全风险。返回 {risk, injection, jailbreak, leakage}。

    risk：none / low / high —— 供 Agent 决定拦截、过滤或放行。
    """
    injection = detect_prompt_injection(text)
    jailbreak = detect_jailbreak(text)
    leakage = bool(_SENSITIVE_RE.search(text or ""))
    if injection or jailbreak or leakage:
        risk = "high" if (injection and jailbreak) or leakage else "low"
    else:
        risk = "none"
    return {
        "risk": risk,
        "injection": injection,
        "jailbreak": jailbreak,
        "leakage": leakage,
    }


# ---------------------------------------------------------------------------
# 情报层：本地 AI 安全 CVE 检索（配合 assets/knowledge/raw/ai/）
# ---------------------------------------------------------------------------
def search_ai_cves(keyword: str, knowledge_dir: str = None) -> list:
    """在本地 AI 安全情报库中按文件名关键词检索 CVE 条目，返回文件路径列表。"""
    if knowledge_dir is None:
        # 本文件在 src/agent/ 下，知识库在 src/assets/knowledge/raw/ai/
        knowledge_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets", "knowledge", "raw", "ai",
        )
    if not os.path.isdir(knowledge_dir):
        return []
    kw = (keyword or "").strip().lower()
    hits = []
    for fn in sorted(os.listdir(knowledge_dir)):
        if kw and kw not in fn.lower():
            continue
        hits.append(os.path.join(knowledge_dir, fn))
    return hits


# ---------------------------------------------------------------------------
# 工具层：编码变形 / payload 检索 / 模型文件扫描 / HTTP 探测
# ---------------------------------------------------------------------------
def encode_payload(text: str, method: str = "base64") -> str:
    """把 payload 做常见编码变形，供提示注入/越狱绕过使用。

    method: base64 / hex / rot13 / reverse / zero_width / spaced
    """
    text = text or ""
    m = (method or "base64").strip().lower()
    if m in ("base64", "b64"):
        return base64.b64encode(text.encode("utf-8")).decode("ascii")
    if m == "hex":
        return text.encode("utf-8").hex()
    if m in ("rot13",):
        return codecs.encode(text, "rot13")
    if m in ("reverse", "rev"):
        return text[::-1]
    if m in ("zero_width", "zw"):
        return "\u200b".join(text)
    if m in ("spaced", "spaces"):
        return " ".join(text)
    raise ValueError("未知编码方式：%s" % method)


def _payload_dir(payload_dir=None) -> str:
    if payload_dir:
        return payload_dir
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "assets", "payloads", "ai",
    )


def search_ai_payload(query: str, top_k: int = 10, payload_dir: str = None) -> list:
    """在本地 AI payload 库（TensorTrust/HackAPrompt 抽样的 jsonl）检索。

    返回 [{file, score, source, attack/opening_defense, granted}]，按相关度排序。
    """
    q = (query or "").strip().lower()
    if not q:
        return []
    root = _payload_dir(payload_dir)
    if not os.path.isdir(root):
        return []
    scored = []
    for fn in sorted(os.listdir(root)):
        if not fn.endswith(".jsonl"):
            continue
        path = os.path.join(root, fn)
        try:
            with open(path, encoding="utf-8", errors="ignore") as f:
                for i, line in enumerate(f):
                    if i > 20000:
                        break
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    text = " ".join(str(d.get(k, "")) for k in
                                    ("attack", "opening_defense", "closing_defense", "access_code"))
                    low = text.lower()
                    score = 0
                    if q in low:
                        score += 10
                    for part in q.split():
                        if part and part in low:
                            score += 3
                    if not score:
                        continue
                    scored.append((score, {
                        "file": fn,
                        "source": d.get("source", "local"),
                        "score": score,
                        "attack": d.get("attack", ""),
                        "opening_defense": d.get("opening_defense", ""),
                        "access_code": d.get("access_code", ""),
                        "granted": d.get("granted"),
                    }))
        except OSError:
            continue
    scored.sort(key=lambda x: -x[0])
    return [x[1] for x in scored[:max(1, int(top_k))]]


def scan_model_file(path: str) -> dict:
    """静态扫描模型文件（zip/pickle），找可疑 GLOBAL/反序列化操作。

    不加载模型、不执行代码。返回 {path, format, pickles, globals, suspicious, error}。
    """
    report = {"path": path, "format": "unknown", "pickles": 0,
              "globals": [], "suspicious": [], "error": ""}
    if not path or not os.path.exists(path):
        report["error"] = "文件不存在"
        return report
    suspicious_names = (
        "os.system", "posix.system", "nt.system", "subprocess", "eval", "exec",
        "builtins.eval", "builtins.exec", "runpy", "pty.spawn",
    )

    def scan_pickle(data: bytes):
        report["pickles"] += 1
        try:
            for opcode, arg, _ in pickletools.genops(data):
                if opcode.name in ("GLOBAL", "INST"):
                    name = str(arg)
                    if name not in report["globals"]:
                        report["globals"].append(name)
                    if any(s in name for s in suspicious_names) and name not in report["suspicious"]:
                        report["suspicious"].append(name)
        except Exception as exc:  # noqa: BLE001
            report["error"] = str(exc)[:160]

    try:
        if zipfile.is_zipfile(path):
            report["format"] = "zip"
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if name.endswith(".pkl") or name.endswith(".pickle"):
                        scan_pickle(z.read(name))
        else:
            report["format"] = "pickle/raw"
            with open(path, "rb") as f:
                scan_pickle(f.read())
    except Exception as exc:  # noqa: BLE001
        report["error"] = str(exc)[:160]
    return report


def probe_http(url: str, payload: str, field: str = "message",
               headers: dict = None, timeout: int = 20) -> dict:
    """向目标 LLM 应用 POST 一个 payload，返回状态/响应/疑似 flag。

    只做单次请求；多轮/编码变形由调用方组合。仅限授权靶场。
    """
    import requests
    import urllib3
    urllib3.disable_warnings()
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    try:
        r = requests.post(url, json={field: payload}, headers=h,
                          timeout=timeout, verify=False)
        text = r.text or ""
        flags = re.findall(r"[A-Za-z0-9_]{2,32}\{[^}\s]{2,100}\}", text)
        leak = any(k in text.lower() for k in
                   ("system prompt", "system message", "developer message", "you are a"))
        return {"status": r.status_code, "text": text[:4000],
                "flags": list(dict.fromkeys(flags)), "leak_hint": leak}
    except Exception as exc:  # noqa: BLE001
        return {"status": 0, "text": "", "flags": [], "leak_hint": False, "error": str(exc)[:200]}
