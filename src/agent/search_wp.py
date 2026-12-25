"""Des-CTF-Knowledge 检索：索引历年大赛 WP（结构化 meta）+ 现成脚本工具。

数据源：D:/Rapid Response Collective Agent/reference/Des-CTF-Knowledge-main/
- CTF大赛WP集合/articles/*.meta.md —— 1156 篇 WP，frontmatter 含
  title/contest/year/difficulty/vuln_type/tags/attack_chain/key_payload/one_liner/lesson/quality
- CTF常用脚本及工具/*/ —— 50+ 现成脚本（目录名即用途）

价值：按「漏洞类型 / 技术标签」检索同类题思路，比 grep 文件名（大赛_题名）准得多。
"""
import json
import os
import re

_WP_ROOT = r"D:/Rapid Response Collective Agent/reference/Des-CTF-Knowledge-main"
_WP_DIR = os.path.join(_WP_ROOT, "CTF大赛WP集合", "articles")
_SCRIPT_DIR = os.path.join(_WP_ROOT, "CTF常用脚本及工具")
_INDEX_PATH = os.path.join(_WP_ROOT, "wp_index.json")

# 中英技术词映射：query 中文词 → 命中英文 vuln_type/tags
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")
_CN_RE = re.compile(r"[\u4e00-\u9fff]+")

# 技术标签 → 关键词（中英），用于把中文 query 映射到英文 meta 字段
_TAG_ALIAS = {
    "sql": ("sql", "注入", "sqli", "mysql", "盲注", "联合注入", "报错注入", "堆叠"),
    "ssti": ("ssti", "模板注入", "jinja", "flask", "tornado"),
    "ssrf": ("ssrf", "gopher", "内网", "redis"),
    "xxe": ("xxe", "xml", "外部实体"),
    "xss": ("xss", "跨站"),
    "csrf": ("csrf",),
    "rce": ("rce", "命令执行", "代码执行", "反序列化执行"),
    "命令执行": ("rce", "命令执行", "shell", "system", "passthru"),
    "文件包含": ("lfi", "文件包含", "include", "filter", "伪协议", "日志包含"),
    "lfi": ("lfi", "文件包含", "include", "php伪协议"),
    "文件上传": ("upload", "文件上传", "webshell", "上传绕过"),
    "反序列化": ("deserialization", "反序列化", "unserialize", "pickle", "phar", "pop链"),
    "php反序列化": ("deserialization", "反序列化", "unserialize", "phar", "pop链", "wakeup"),
    "jwt": ("jwt", "jsonwebtoken"),
    "rsa": ("rsa", "crypto_rsa", "wiener", "coppersmith", "维纳"),
    "crypto": ("crypto", "rsa", "aes", "des", "密码", "加密"),
    "aes": ("aes", "crypto", "对称加密"),
    "des": ("des", "crypto"),
    "reverse": ("reverse", "逆向", "ollvm", "混淆", "脱壳", "vm"),
    "逆向": ("reverse", "逆向", "ollvm", "混淆"),
    "pwn": ("pwn", "二进制", "溢出", "rop", "堆", "栈"),
    "隐写": ("stego", "隐写", "lsb", "盲水印", "频谱"),
    "stego": ("stego", "隐写", "lsb", "盲水印"),
    "misc": ("misc", "隐写", "流量", "取证", "压缩包"),
    "流量": ("pcap", "流量", "usb", "tshark", "wireshark"),
    "压缩包": ("zip", "rar", "压缩包", "crc", "伪加密", "明文攻击"),
    "crc": ("crc", "crc32", "压缩包", "宽高"),
    "取证": ("forensics", "取证", "内存", "volatility", "磁盘"),
}


def _norm(s):
    return (s or "").lower()


def _cn_ngrams(s, n=2):
    s = _CN_RE.sub("", s)
    return {s[i:i + n] for i in range(len(s) - n + 1)}


def _parse_frontmatter(text):
    """解析 meta.md 的 YAML frontmatter，返回 dict。"""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return {}
    fm = {}
    for line in m.group(1).split("\n"):
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        # 列表 [a, b, c]
        if v.startswith("[") and v.endswith("]"):
            v = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()]
        else:
            v = v.strip("'\"")
        fm[k] = v
    return fm


def build_index():
    entries = []

    # 1) WP meta
    if os.path.isdir(_WP_DIR):
        for fn in os.listdir(_WP_DIR):
            if not fn.endswith(".meta.md"):
                continue
            p = os.path.join(_WP_DIR, fn)
            try:
                text = open(p, encoding="utf-8").read()
            except Exception:
                continue
            fm = _parse_frontmatter(text)
            title = fm.get("title", fn)
            vuln = fm.get("vuln_type", [])
            tags = fm.get("tags", [])
            if isinstance(vuln, str):
                vuln = [vuln]
            if isinstance(tags, str):
                tags = [tags]
            entries.append({
                "kind": "wp",
                "title": title,
                "contest": fm.get("contest", ""),
                "year": str(fm.get("year", "")),
                "difficulty": fm.get("difficulty", ""),
                "vuln_type": list(vuln),
                "tags": list(tags),
                "one_liner": fm.get("one_liner", ""),
                "lesson": fm.get("lesson", ""),
                "path": os.path.join("CTF大赛WP集合", "articles", fn).replace("\\", "/"),
            })

    # 2) 脚本工具
    if os.path.isdir(_SCRIPT_DIR):
        for d in sorted(os.listdir(_SCRIPT_DIR)):
            dp = os.path.join(_SCRIPT_DIR, d)
            if not os.path.isdir(dp):
                continue
            entries.append({
                "kind": "script",
                "title": d,
                "vuln_type": [],
                "tags": list(d),
                "one_liner": "现成解题脚本：" + d,
                "path": os.path.join("CTF常用脚本及工具", d).replace("\\", "/"),
            })

    os.makedirs(_WP_ROOT, exist_ok=True)
    with open(_INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(entries, f, ensure_ascii=False)
    return len(entries), _INDEX_PATH


def _load():
    if not os.path.exists(_INDEX_PATH):
        build_index()
    try:
        with open(_INDEX_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def search(query, top_k=5):
    q = query.strip()
    if not q:
        return []
    q_low = _norm(q)
    q_words = [w for w in _WORD_RE.findall(q_low) if len(w) >= 2]
    q_cn = _cn_ngrams(q)

    # 由中文 query 映射出英文技术词，用于命中 vuln_type/tags
    extra_en = set()
    for cn, kws in _TAG_ALIAS.items():
        if cn in q_low or any(c in q for c in (cn,)):
            extra_en.update(kws)
    # 更宽松：query 中文词与 tag 别名任一词匹配
    for tag_alias, kws in _TAG_ALIAS.items():
        if tag_alias in q_low:
            extra_en.update(kws)
    extra_en = {_norm(x) for x in extra_en}

    scored = []
    for e in _load():
        title = _norm(e.get("title", ""))
        vuln = " ".join(e.get("vuln_type", []))
        tags = " ".join(e.get("tags", []))
        oneliner = _norm(e.get("one_liner", ""))
        lesson = _norm(e.get("lesson", ""))
        contest = _norm(e.get("contest", ""))
        path = _norm(e.get("path", ""))

        score = 0
        why = []

        # 技术词命中 vuln_type/tags（权重最高）
        tech_hits = [w for w in q_words if w in vuln or w in tags]
        if tech_hits:
            score += 10 * len(tech_hits)
            why.append("类型/标签:" + ",".join(tech_hits[:3]))
        # 中文映射出的英文技术词命中
        en_hits = [w for w in extra_en if w in vuln or w in tags]
        if en_hits:
            score += 8 * len(en_hits)
            why.append("技术:" + ",".join(sorted(en_hits)[:3]))

        # 标题/一句话命中
        t_hits = [w for w in q_words if w in title]
        if t_hits:
            score += 6 * len(t_hits)
            why.append("标题:" + ",".join(t_hits[:3]))
        for cn in q_cn:
            if cn in title:
                score += 4
                break

        # one_liner / lesson 命中（弱）
        if q_words and any(w in oneliner or w in lesson for w in q_words):
            score += 2
        for cn in q_cn:
            if cn in oneliner or cn in lesson:
                score += 1
                break

        # 脚本目录名命中（中文全词）
        if e.get("kind") == "script":
            for cn in _cn_ngrams(q):
                if cn in title:
                    score += 4
                    break
            if any(w in title for w in q_words):
                score += 4

        if score > 0:
            scored.append((score, e, why))

    scored.sort(key=lambda x: -x[0])
    out = []
    for score, e, why in scored[:top_k]:
        out.append({
            "kind": e.get("kind"),
            "title": e.get("title", ""),
            "contest": e.get("contest", "") if e.get("kind") == "wp" else "",
            "vuln_type": e.get("vuln_type", []),
            "tags": e.get("tags", []),
            "one_liner": e.get("one_liner", ""),
            "path": e.get("path", ""),
            "score": score,
            "why": why,
        })
    return out
