"""漏洞情报库检索：把「解题意图关键词」映射到「漏洞文档」。

设计背景：原方案让 agent 用 findstr 按文件名匹配，但解题时拿的是
「文件包含」「RCE」「SQL注入」这类思路词，对不上「1Panel SQL注入 CVE-xxx.md」
这种文件名，命中率低。

方案：预生成 index.json（分类 + 标题 + CVE + 技术标签 + 全文），检索时
多字段加权打分（CVE > 技术标签 > 标题词 > 正文词），返回 top-k 摘要。
纯关键词 + 技术标签词表，不依赖向量库/embedding，本地零成本。

用法：
    from agent.knowledge_search import search
    search("ThinkPHP 5.0.23 远程代码执行")  # 返回匹配的漏洞文档列表
"""
import json
import os
import re
import time

# 知识库路径（相对本文件：src/agent/knowledge_search.py → src/assets/knowledge/）
_KB_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "knowledge",
)
_RAW_DIR = os.path.join(_KB_DIR, "raw")
_INDEX_PATH = os.path.join(_KB_DIR, "index.json")

# 技术标签词表：标签 → 命中即视为该漏洞类型的关键词（中英文、大小写不敏感）。
# 作用：把「解题意图词」映射到「漏洞类型」，是检索命中的核心权重来源。
_TECH_TAGS = {
    "SQL注入": ("sql注入", "sql injection", "sqli", "sql 注入"),
    "命令执行": ("命令执行", "远程代码执行", "代码执行", "命令注入", "rce",
                 "command execution", "command injection", "remote code execution"),
    "文件包含": ("文件包含", "本地文件包含", "远程文件包含", "lfi", "rfi",
                 "file inclusion"),
    "文件上传": ("文件上传", "任意文件上传", "upload"),
    "文件读取": ("文件读取", "任意文件读取", "arbitrary file read"),
    "反序列化": ("反序列化", "deserialization", "deserialize", "unserialize"),
    "SSRF": ("ssrf", "服务端请求伪造"),
    "XSS": ("xss", "跨站脚本"),
    "目录遍历": ("目录遍历", "目录穿越", "path traversal", "directory traversal"),
    "认证绕过": ("认证绕过", "身份验证绕过", "鉴权绕过", "权限绕过", "登录绕过",
                 "auth bypass", "authentication bypass"),
    "容器逃逸": ("容器逃逸", "container escape", "docker逃逸", "docker 逃逸"),
    "提权": ("提权", "权限提升", "privilege escalation"),
    "JWT": ("jwt", "json web token"),
    "XXE": ("xxe", "xml外部实体", "xml 外部实体"),
    "CSRF": ("csrf", "跨站请求伪造"),
    "信息泄露": ("信息泄露", "信息泄漏", "敏感信息", "information disclosure"),
    "未授权访问": ("未授权访问", "未授权", "unauthorized"),
    "模板注入": ("模板注入", "ssti", "template injection", "服务端模板注入"),
    "getshell": ("getshell", "webshell", "一句话木马", "木马"),
    "后门": ("后门", "backdoor"),
    "弱口令": ("弱口令", "默认口令", "默认密码", "default password"),
}

_CVE_RE = re.compile(r"CVE-\d{4}-\d{1,7}", re.IGNORECASE)
# 英文技术词：字母开头，可含数字、点、下划线、斜杠（匹配 thinkphp、django 等）
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9._/-]{1,}")
# 版本号：如 5.0.23、1.2.25、v4.2.1
_VER_RE = re.compile(r"(?:v|V)?\d+(?:\.\d+)+")

_index_cache = None


def _norm(s):
    return (s or "").lower().strip()


def _tag_words():
    """返回 {小写关键词: 标签名} 的扁平映射，供打标签/检索用。"""
    flat = {}
    for tag, kws in _TECH_TAGS.items():
        for kw in kws:
            flat[_norm(kw)] = tag
    return flat


def build_index(raw_dir=None, out_path=None):
    """扫描 raw/ 下所有 .md，生成 index.json。返回 (count, out_path)。"""
    raw_dir = raw_dir or _RAW_DIR
    out_path = out_path or _INDEX_PATH
    flat = _tag_words()
    entries = []
    for root, dirs, files in os.walk(raw_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            if not fn.lower().endswith(".md"):
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, raw_dir)
            cat = rel.split(os.sep)[0] if os.sep in rel else ""
            try:
                with open(full, encoding="utf-8", errors="ignore") as f:
                    content = f.read()
            except OSError:
                continue
            # 标题：首个 # 开头的行，否则用文件名（去 .md）
            title = fn[:-3]
            m = re.search(r"(?m)^#\s+(.+)$", content)
            if m:
                title = m.group(1).strip()
            # CVE 只从标题提取（标题含该 CVE 才是「讲的就是这个漏洞」的强信号；
            # 正文里出现的 CVE 多为引用/对比，作正文兜底匹配即可，不占主权重）
            cves = sorted(set(_CVE_RE.findall(title)))
            low = _norm(title + "\n" + content)
            tags = sorted({tag for kw, tag in flat.items() if kw in low})
            entries.append({
                "path": rel.replace("\\", "/"),
                "cat": cat,
                "title": title,
                "cves": cves,
                "tags": tags,
                "text": re.sub(r"\s+", " ", content),
            })
    entries.sort(key=lambda e: (e["cat"], e["title"]))
    data = {
        "version": 1,
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(entries),
        "entries": entries,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return len(entries), out_path


def _load_index(force_rebuild=False):
    global _index_cache
    if _index_cache is not None and not force_rebuild:
        return _index_cache
    if force_rebuild or not os.path.exists(_INDEX_PATH):
        build_index()
    with open(_INDEX_PATH, encoding="utf-8") as f:
        _index_cache = json.load(f)
    return _index_cache


def _cn_ngrams(query):
    """提取 query 里的中文 2/3 字滑动窗口，用于匹配中文产品名/技术词。"""
    out = set()
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", query):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    return out


def search(query, top_k=8, force_rebuild=False, cat=None):
    """检索知识库。返回 list[dict]，每项含 cat/title/cve/path/score/why。cat=按目录过滤（AI/信创…）。"""
    idx = _load_index(force_rebuild)
    entries = idx.get("entries", [])
    q = _norm(query)
    if not q:
        return []

    q_cves = set(_CVE_RE.findall(query))
    q_words = [w.lower() for w in _WORD_RE.findall(query) if len(w) >= 2]
    q_vers = _VER_RE.findall(query)

    flat = _tag_words()
    q_tags = {tag for kw, tag in flat.items() if kw in q}
    q_cn = _cn_ngrams(query)

    scored = []
    for e in entries:
        if cat and (e.get("cat") or "") != cat:
            continue
        title = _norm(e.get("title", ""))
        cves = set(e.get("cves", []))
        tags = set(e.get("tags", []))
        score = 0
        why = []

        if q_cves & cves:
            score += 10
            why.append("CVE")
        hit = q_tags & tags
        if hit:
            score += 8 * len(hit)
            why.append("标签:" + ",".join(sorted(hit)))
        t_hits = [w for w in q_words if w in title]
        if t_hits:
            score += 4 * len(t_hits)
            why.append("标题:" + ",".join(t_hits[:4]))
        for v in q_vers:
            if v in title:
                score += 3
                why.append("版本:" + v)
        for cn in q_cn:
            if cn in title:
                score += 3
        # 正文匹配（12-20）：长文大典（如「AI 安全题型解法大全」）只能靠正文命中——
        # 中文 bigram 命中给弱权重（每个 +1，封顶 12）；英文词仍只在标题/标签已命中时兜底 +1。
        text = _norm(e.get("text", ""))
        if q_cn:
            cn_hits = [cn for cn in q_cn if cn in text]
            if cn_hits:
                score += min(len(cn_hits), 12)
                why.append("正文中文:%d" % len(cn_hits))
        if score >= 4:
            for w in q_words:
                if w in text:
                    score += 1

        # 最小得分阈值：过滤单中文窗口命中标题（+3）这类弱匹配
        if score >= 4:
            scored.append((score, e, why))

    scored.sort(key=lambda x: -x[0])
    out = []
    for score, e, why in scored[:top_k]:
        # 12-20 修复：返回命中片段（此前 search() 不带 text，知识台里知识类结果 snippet 为空）。
        text = _norm(e.get("text", ""))
        pos = -1
        for cn in q_cn:
            j = text.find(cn)
            if j >= 0 and (pos < 0 or j < pos):
                pos = j
        if pos >= 0:
            snippet = (text[max(0, pos - 50):pos + 170]).strip()
        else:
            snippet = text[:220].strip()
        out.append({
            "cat": e.get("cat", ""),
            "title": e.get("title", ""),
            "cve": e.get("cves", [])[0] if e.get("cves") else "",
            "path": e.get("path", ""),
            "score": score,
            "why": why,
            "snippet": snippet,
        })
    return out


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        n, p = build_index()
        print(f"已生成索引：{n} 条 → {p}")
    else:
        q = sys.argv[1] if len(sys.argv) > 1 else "SQL注入"
        t0 = time.time()
        for r in search(q):
            print(f"[{r['cat']}] {r['title']} {r['cve']}  ({r['score']}分)")
            print(f"    {r['path']}")
        print(f"\n耗时 {time.time() - t0:.2f}s")
