"""解题方法论库（skills）检索：章节级精准定位。

与 knowledge_search 的区别：skills 是「方法论库」，一个 reference 文件里含
多个技术点章节（如 sql-injection.md 有 Second-Order SQL Injection、WAF Bypass
等 10+ 个章节）。按「文件」检索会迫使模型读整个文件（几百行），浪费 token。

方案：按 markdown 标题（#/##/###）把文件切分成章节，每个章节一个检索单元，
检索精确到「文件 + 章节 + 行号」，模型只需读目标章节。

对标 Content Retrieval Protocol 的 L4（章节提取）+ ctf-challenge-playbook 的 CATALOG。

用法：
    from agent.skill_search import search
    search("二阶SQL注入")  # → 定位 sql-injection.md 的 "Second-Order SQL Injection" 章节
"""
import json
import os
import re
import time

from .knowledge_search import _norm, _WORD_RE, _VER_RE

# 知识库路径（相对本文件：src/agent/skill_search.py → src/assets/skills/）
_SKILLS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "assets", "skills",
)
_INDEX_PATH = os.path.join(_SKILLS_DIR, "index.json")

# CTF 方法论技术标签词表：标签 → 命中即视为该技术类型的关键词。
# 覆盖 6 题型（web/crypto/pwn/reverse/forensics/misc），重点做「中文 query → 英文章节标题」映射。
_SKILL_TAGS = {
    # web
    "SQL注入": ("sql注入", "sql injection", "sqli", "union注入", "盲注", "报错注入",
                "二次注入", "second-order", "宽字节"),
    "SSTI": ("ssti", "模板注入", "template injection", "jinja2", "twig", "smarty",
             "服务端模板注入"),
    "SSRF": ("ssrf", "服务端请求伪造", "server-side request forgery"),
    "XXE": ("xxe", "xml外部实体", "xml 外部实体", "xml external entity"),
    "XSS": ("xss", "跨站脚本", "cross-site scripting"),
    "文件包含": ("文件包含", "lfi", "rfi", "file inclusion", "php://filter",
                 "日志包含", "本地文件包含"),
    "反序列化": ("反序列化", "deserialization", "unserialize", "phar", "pop链"),
    "JWT": ("jwt", "json web token", "jwe", "jws"),
    "原型污染": ("原型污染", "prototype pollution"),
    "命令注入": ("命令注入", "command injection", "命令执行", "rce", "远程代码执行"),
    "认证绕过": ("认证绕过", "auth bypass", "authentication bypass", "idor", "越权", "鉴权绕过"),
    "文件上传": ("文件上传", "任意文件上传", "upload"),
    "CSRF": ("csrf", "跨站请求伪造"),
    "请求走私": ("请求走私", "request smuggling"),
    # crypto
    "RSA": ("rsa", "wiener", "coppersmith", "hastad", "fermat", "pollard", "公钥密码"),
    "AES": ("aes", "cbc", "ecb", "ctr", "gcm", "padding oracle", "分组密码"),
    "ECC": ("ecc", "椭圆曲线", "ecdsa", "离散对数", "dlp"),
    "格密码": ("格密码", "lattice", "lll", "lwe", "cvp", "svp", "knapsack"),
    "流密码": ("流密码", "lfsr", "rc4", "stream cipher"),
    "哈希": ("哈希", "hash", "md5", "sha", "长度扩展", "length extension"),
    "PRNG": ("prng", "随机数", "mt19937", "lcg", "伪随机"),
    # pwn
    "栈溢出": ("栈溢出", "stack overflow", "rop", "ret2", "缓冲区溢出", "buffer overflow", "ret2libc"),
    "堆利用": ("堆利用", "heap", "use after free", "uaf", "fastbin", "tcache",
               "unsorted bin", "堆风水"),
    "格式化字符串": ("格式化字符串", "format string", "fmtstr"),
    "整数溢出": ("整数溢出", "integer overflow"),
    # reverse
    "逆向": ("逆向", "reverse", "反汇编", "objdump", "gdb", "ghidra", "ida", "反编译"),
    "脱壳": ("脱壳", "upx", "packer", "加壳"),
    # forensics / misc
    "隐写": ("隐写", "stego", "lsb隐写", "lsb 隐写", "最低有效位", "steganography"),
    "取证": ("取证", "forensics", "内存取证", "磁盘取证", "volatility"),
    "流量分析": ("流量分析", "pcap", "tshark", "wireshark"),
    "二维码": ("二维码", "qr", "qrcode"),
    "编码": ("编码", "base64", "base32", "rot13", "hex", "编码转换", "摩斯", "morse"),
    "压缩包": ("压缩包", "zip", "rar", "crc", "伪加密", "明文攻击"),
    # pentest / CCP
    "信息收集": ("信息收集", "端口扫描", "nmap", "dirsearch", "目录扫描", "指纹", "recon", "子域名"),
    "弱口令": ("弱口令", "弱密码", "默认口令", "默认密码", "爆破", "brute", "hydra"),
    "渗透": ("渗透", "penetration", "pentest", "攻击链", "getshell", "提权", "ccp"),
}

_HEADING_RE = re.compile(r"^(#{1,3})\s+(.+)$")
_ASCII_RE = re.compile(r"^[\x00-\x7f]+$")


def _match_kw(kw, text):
    """关键词匹配：英文用词边界（避免 rop 误命中 Tropical、lsb 误命中 else），中文用子串。"""
    if _ASCII_RE.match(kw):
        return re.search(r"(?<![a-z0-9])" + re.escape(kw) + r"(?![a-z0-9])", text) is not None
    return kw in text

_index_cache = None


def _tag_words():
    flat = {}
    for tag, kws in _SKILL_TAGS.items():
        for kw in kws:
            flat[_norm(kw)] = tag
    return flat


def _split_sections(content):
    """按 #/##/### 标题切分，返回 [(标题, 起始行, 结束行, 文本), ...]。"""
    lines = content.split("\n")
    headings = []
    for i, line in enumerate(lines):
        m = _HEADING_RE.match(line)
        if m:
            headings.append((i, m.group(2).strip()))
    sections = []
    for j, (line_idx, title) in enumerate(headings):
        end = headings[j + 1][0] if j + 1 < len(headings) else len(lines)
        sections.append({
            "title": title,
            "line_start": line_idx + 1,
            "line_end": end,
            "text": "\n".join(lines[line_idx:end]),
        })
    # 文件头（首个标题之前）也作为一节
    if headings and headings[0][0] > 0:
        sections.insert(0, {
            "title": "(文件头)",
            "line_start": 1,
            "line_end": headings[0][0],
            "text": "\n".join(lines[:headings[0][0]]),
        })
    return sections


def _raw_section(rel_path, line_start, line_end, skills_dir=None):
    """按行号从源文件取回原始章节文本（保留换行与代码块；索引里的 text 被压成单行）。"""
    if not rel_path:
        return ""
    full = os.path.join(skills_dir or _SKILLS_DIR, rel_path.replace("/", os.sep))
    try:
        with open(full, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""
    a = max(0, int(line_start or 1) - 1)
    b = min(len(lines), int(line_end or len(lines)))
    return "\n".join(lines[a:b]).strip("\n")


def build_index(skills_dir=None, out_path=None):
    """扫描 skills/ 下所有 .md，按章节切分生成 index.json。返回 (章节数, 文件数, out_path)。"""
    skills_dir = skills_dir or _SKILLS_DIR
    out_path = out_path or _INDEX_PATH
    flat = _tag_words()
    entries = []
    n_files = 0
    for root, dirs, files in os.walk(skills_dir):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fn in files:
            if not fn.lower().endswith(".md"):
                continue
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, skills_dir)
            cat = rel.split(os.sep)[0] if os.sep in rel else ""
            try:
                with open(full, encoding="utf-8", errors="ignore") as f:
                    content = f.read()
            except OSError:
                continue
            n_files += 1
            # 跳过索引自身
            if fn == "index.json":
                continue
            for sec in _split_sections(content):
                # 标签分「标题命中」和「正文命中」两档：标题命中是强信号，
                # 正文命中是弱信号（heap/lsb/cbc 等英文词在无关文档正文大量出现）
                low_title = _norm(sec["title"])
                low_text = _norm(sec["text"])
                tags_title = sorted({tag for kw, tag in flat.items() if _match_kw(kw, low_title)})
                tags_text = sorted({tag for kw, tag in flat.items()
                                    if _match_kw(kw, low_text) and tag not in tags_title})
                entries.append({
                    "path": rel.replace("\\", "/"),
                    "cat": cat,
                    "file": fn,
                    "section": sec["title"],
                    "line_start": sec["line_start"],
                    "line_end": sec["line_end"],
                    "tags_title": tags_title,
                    "tags_text": tags_text,
                    "text": re.sub(r"\s+", " ", sec["text"]),
                })
    entries.sort(key=lambda e: (e["cat"], e["path"], e["line_start"]))
    data = {
        "version": 1,
        "built": time.strftime("%Y-%m-%d %H:%M:%S"),
        "files": n_files,
        "count": len(entries),
        "entries": entries,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return len(entries), n_files, out_path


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
    out = set()
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", query):
        for i in range(len(seg) - 1):
            out.add(seg[i:i + 2])
    return out


def search(query, top_k=8, force_rebuild=False):
    """检索技能库，返回章节级结果。每项含 cat/file/section/line_start/line_end/score/path。"""
    idx = _load_index(force_rebuild)
    entries = idx.get("entries", [])
    q = _norm(query)
    if not q:
        return []

    q_words = [w.lower() for w in _WORD_RE.findall(query) if len(w) >= 2]
    flat = _tag_words()
    q_tags = {tag for kw, tag in flat.items() if _match_kw(kw, q)}
    q_cn = _cn_ngrams(query)

    scored = []
    for e in entries:
        section = _norm(e.get("section", ""))
        file_ = _norm(e.get("file", ""))
        score = 0
        why = []

        hit_title = q_tags & set(e.get("tags_title", []))
        if hit_title:
            score += 8 * len(hit_title)
            why.append("标签:" + ",".join(sorted(hit_title)))
        hit_text = q_tags & set(e.get("tags_text", []))
        if hit_text:
            score += 2 * len(hit_text)
        # 章节标题匹配（技术点名称，权重高）
        s_hits = [w for w in q_words if _match_kw(w, section)]
        if s_hits:
            score += 6 * len(s_hits)
            why.append("章节:" + ",".join(s_hits[:3]))
        for cn in q_cn:
            if cn in section:
                score += 4
        # 文件名匹配
        f_hits = [w for w in q_words if _match_kw(w, file_)]
        if f_hits:
            score += 3 * len(f_hits)
        # 章节正文兜底
        if score >= 6:
            text = _norm(e.get("text", ""))
            for w in q_words:
                if _match_kw(w, text):
                    score += 1

        if score >= 4:
            scored.append((score, e, why))

    scored.sort(key=lambda x: -x[0])
    out = []
    for score, e, why in scored[:top_k]:
        out.append({
            "cat": e.get("cat", ""),
            "file": e.get("file", ""),
            "section": e.get("section", ""),
            "line_start": e.get("line_start", 1),
            "line_end": e.get("line_end", 1),
            "path": e.get("path", ""),
            "score": score,
            "snippet": e.get("text", "")[:450],
            # 12-20：整节原文（保留换行/代码块）——供 search_skill 直接返回，免去再 read_file
            "text": _raw_section(e.get("path", ""), e.get("line_start", 1), e.get("line_end", 1)),
            "why": why,
        })
    return out


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        n, f, p = build_index()
        print(f"已生成索引：{n} 个章节 / {f} 个文件 → {p}")
    else:
        q = sys.argv[1] if len(sys.argv) > 1 else "二阶SQL注入"
        t0 = time.time()
        for r in search(q):
            print(f"[{r['cat']}] {r['file']} → {r['section']} (L{r['line_start']}-{r['line_end']}) {r['score']}分")
        print(f"\n耗时 {time.time() - t0:.2f}s")
