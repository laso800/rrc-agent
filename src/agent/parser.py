"""解析模块：从模型输出中提取结构化 JSON。

设计参照 PentestGPT 的 parsing 模块 —— 把「解析模型输出」独立成一个环节，
模型输出不干净（前后带文字、非严格 JSON）时在此集中处理，不污染主循环。

增强（C018）：模型偶尔一次输出多个 JSON（行为异常），整体 json.loads 会失败。
此时逐块扫描、按括号配平提取「第一个合法 JSON」，抢救本轮而非整轮作废。

增强（C019）：DeepSeek-reasoner 在长上下文下常输出 DSML 工具调用标签
（<｜DSML｜ invoke name="...">），而非 JSON。加 DSML 解析兜底，避免
「连续解析失败」熔断误伤，也避免模型因解析失败反复空转烧 token。
"""
import html
import json
import os
import re


_ACTION_NAMES = {"run_cmd", "run_python", "search_knowledge", "search_skill", "search_wp", "submit_flag", "finish"}
_DSML_INVOKE_RE = re.compile(r'invoke\s+name="([^"]+)"', re.IGNORECASE)
_DSML_PARAM_RE = re.compile(
    r'parameter\s+name="([^"]+)"[^>]*>\s*(.*?)\s*</', re.IGNORECASE | re.DOTALL
)


def _extract_json(text: str):
    """从文本提取第一个合法 JSON（含前后杂质、多 JSON 场景）。"""
    start = text.find("{")
    if start == -1:
        return None
    end = text.rfind("}")
    if end > start:
        try:
            obj = json.loads(text[start:end + 1])
            if isinstance(obj, dict) and "action" in obj:
                return obj
        except (json.JSONDecodeError, ValueError):
            pass
    # 抢救路径：逐个平衡块尝试，取第一个合法的
    n = len(text)
    i = start
    while i < n:
        j = text.find("{", i)
        if j == -1:
            break
        depth, k, in_str, esc = 0, j, False, False
        while k < n:
            ch = text[k]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        break
            k += 1
        if depth == 0 and k < n:
            try:
                obj = json.loads(text[j:k + 1])
                if isinstance(obj, dict) and "action" in obj:
                    return obj
            except (json.JSONDecodeError, ValueError):
                pass
            i = k + 1
        else:
            i = j + 1
    return None


def _dsml_note(action, arg):
    """从 DSML 的 action/action_input 生成简短动作描述，作为 note 兜底。

    DSML 格式没有 thought/note 字段，会导致 note 不累积、writeup「发现」为空。
    这里从动作内容提取一句可读描述，作为降级版 note（不如模型 JSON 的洞察深度，但至少有内容）。
    """
    a = (arg or "").strip()
    if action == "run_cmd":
        if re.match(r"(type|cat|more)\s", a):
            m = re.search(r'(?:type|cat|more)\s+(?:"([^"]+)"|(\S+))', a)
            fn = (m.group(1) or m.group(2) or "") if m else ""
            return ("读取文件 " + os.path.basename(fn)) if fn else "执行命令"
        if "curl" in a:
            m = re.search(r'https?://[^\s"\'&]+', a)
            return "请求 " + (m.group(0)[:60] if m else "URL")
        return "执行命令：" + a[:40]
    if action == "run_python":
        for line in a.splitlines():
            line = line.strip()
            if line.startswith("#"):
                return line.lstrip("# ").strip()[:60]
        if "import requests" in a:
            return "HTTP 请求/解析脚本"
        return "执行 Python 脚本"
    if action == "search_knowledge":
        return "检索知识库：" + a[:40]
    if action == "search_skill":
        return "检索技能库：" + a[:40]
    if action == "search_wp":
        return "检索WP库：" + a[:40]
    if action == "submit_flag":
        return "提交 flag"
    return "执行动作"


def _extract_dsml(text: str):
    """从 DSML 工具调用文本提取 action（DeepSeek reasoner 漂移兜底）。

    兼容 <｜DSML｜...>（单竖线规范）与 <｜｜DSML｜｜...>（双竖线变体）。
    主参数名映射：run_python → code；run_cmd → cmd；submit_flag → flag。
    """
    m = _DSML_INVOKE_RE.search(text)
    if not m:
        return None
    action = m.group(1).strip()
    if action not in _ACTION_NAMES:
        return None
    param_name = {"run_python": "code", "run_cmd": "cmd",
                  "search_knowledge": "query", "search_skill": "query",
                  "search_wp": "query", "submit_flag": "flag"}.get(action)
    arg = ""
    for pm in _DSML_PARAM_RE.finditer(text):
        name = pm.group(1).strip().lower()
        val = html.unescape(pm.group(2).strip())
        val = re.sub(r"</\s*[^>]+>\s*$", "", val).strip()
        if param_name and name == param_name:
            arg = val
            break
        if not param_name and arg == "":
            arg = val
    return {"thought": "", "action": action, "action_input": arg,
            "note": _dsml_note(action, arg)}


def extract_action(text: str):
    """从模型输出提取 {"thought", "action", "action_input"}，失败返回 None。"""
    if not text:
        return None
    obj = _extract_json(text)
    if obj is not None:
        return obj
    # DSML 兜底：仅当无合法 JSON 时才走（JSON 优先）
    return _extract_dsml(text)
