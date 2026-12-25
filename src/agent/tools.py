"""工具注册表：Agent 的「手」。

设计参照 CHYing-agent 的「少即是多」—— 给模型少而清晰的工具，把复杂度交给
LLM 自己写脚本。当前共 9 个工具：

    run_cmd     执行 shell 命令（侦察、跑安全工具）
    run_python  执行 Python（写 exp、算 crypto、解析二进制数据）
    list_dir    第一步：递归列目录看附件（目录在前、带文件大小）
    read_file   分段读文本文件（带行号 / 续读提示；.py/.md 源码先读它）
    search_knowledge / search_skill / search_wp / search_cases  本地知识库检索
    submit_flag 提交 flag

工具硬化（1218）：
  - 大输出落盘：run_cmd / run_python 输出超过 min(max_output_chars, 3000) 时，
    全文写入 <work_dir or cwd>/_tool_out/<seq>_<tool>.txt（单文件上限 3MB），
    返回值末尾给绝对路径指针，模型可用 read_file 分段查看，不必重复打印大对象。
  - _fix_py_singlequote_paths：修 open('D:/…/dog's_toy.png') 这类单引号里含
    未转义撇号的路径（改成合法双引号字面量），挂在 SyntaxError 自动修复链上。
  - 新增 list_dir / read_file 两个一等工具，避免模型用 run_python 手写读文件。

增强（C021）：
  - _smart_compress：观察结果智能压缩（保留 flag / 高熵 marker 关键片段，
    压缩 HTML 冗余），替代原先粗暴的 [:-max_output_chars] 截断，避免关键
    信号被截掉导致模型重复探测。
  - http_get：统一 HTTP 客户端 helper，模型在 run_python 里 import 即可用，
    自动 SSL 告警禁用 / 超时 / 重试，规避 Windows curl/findstr 的编码与转义坑。
"""
import json
import locale
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

from .session import _sanitize_name
from .safety import check_dangerous, blocked_message


_SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_SKILLS_DIR = os.path.join(_SRC_DIR, "assets", "skills").replace("\\", "/")
_KB_RAW_DIR = os.path.join(_SRC_DIR, "assets", "knowledge", "raw").replace("\\", "/")

_REPO_ROOT = os.path.dirname(_SRC_DIR)
_TOOL_BIN_DIRS = [
    os.path.join(_REPO_ROOT, "Tool", d) for d in
    ("exiftool-13.59_64", "sqlmap", "dirsearch", "binwalk-master", "yafu-1.34", "cfr", "ghidra_12.2_PUBLIC")
]


def _tool_env():
    """子进程环境：PYTHONIOENCODING=utf-8 + 把仓库自带工具目录并入 PATH（exiftool 等免配置）。"""
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    extra = [d for d in _TOOL_BIN_DIRS if os.path.isdir(d)]
    if extra:
        env["PATH"] = os.pathsep.join(extra) + os.pathsep + env.get("PATH", "")
    return env

_FLAG_RE = re.compile(r"[A-Za-z0-9_]{2,32}\{[^}\s]{2,100}\}")
_MARKER_RE = re.compile(
    r"[A-Za-z0-9_]{4,}_(?:START|BEGIN)[\s\S]{0,3000}?(?:END|STOP|_END)[A-Za-z0-9_]{0,8}"
)


@dataclass
class Tool:
    name: str
    description: str
    func: object

    def __call__(self, arg):
        return self.func(arg)


def http_get(url, params=None, headers=None, timeout=20, verify=False, retries=3):
    """统一 HTTP GET 客户端：自动禁用 SSL 告警、超时、gzip、重试。返回 requests.Response。

    模型在 run_python 里可直接：from agent.tools import http_get
    避免每次重写 requests 样板，也规避 Windows curl/findstr 的编码/转义坑。
    """
    import requests
    import urllib3
    urllib3.disable_warnings()
    last = None
    for _ in range(retries):
        try:
            return requests.get(url, params=params, headers=headers,
                                timeout=timeout, verify=verify)
        except requests.RequestException as e:  # noqa: BLE001
            last = e
            time.sleep(1)
    raise last


def _smart_compress(text: str, max_chars: int = 4000) -> str:
    """智能压缩观察结果：保留首尾 + 关键信号（flag / 高熵 marker），压缩 HTML 冗余。

    原则：宁可多保留关键信号，也不要粗暴截断导致模型看不到 flag 而重复探测。
    """
    if not text or len(text) <= max_chars:
        return text
    # 超大输出（如 print 了 134MB 的 hex）：直接首尾截断，绝不做全量正则扫描。
    # 教训（2026-12-18 c2）：_MARKER_RE 在超长纯字母数字串上会灾难性回溯，
    # 0.2MB 就能把 CPU 单核跑满数分钟，导致 WebUI 无响应、整轮卡死。
    if len(text) > 20_000:
        half = max_chars // 2
        return (text[:half]
                + "\n[输出过大已截断：共 %d 字符；已跳过关键片段扫描]\n" % len(text)
                + text[-half:])
    head = text[: max_chars // 2]
    tail = text[-max_chars // 2:]
    parts = []
    for m in _FLAG_RE.finditer(text):
        parts.append(m.group(0))
    for m in _MARKER_RE.finditer(text):
        parts.append(m.group(0)[:2000])
    if parts:
        mid = "\n[关键片段]\n" + "\n".join(parts[:20])
        return head + "\n[中间截断]\n" + mid + "\n[中间截断]\n" + tail
    return head + "\n[中间截断，共 %d 字符]\n" % len(text) + tail


def _kill_process_tree(pid):
    """Windows 上强制终止整个进程树（含 cmd 派生的子进程，如 sqlmap）。

    subprocess.run(shell=True, timeout) 在 Windows 上超时后只杀 cmd.exe，
    其派生子进程（如 python sqlmap）会成孤儿继续跑，且持有 stdout 句柄
    导致 communicate 无法返回。用 taskkill /T 强制终止整个树。
    """
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)],
                       capture_output=True, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def _decode_output(data) -> str:
    """Windows 下 cmd 输出多为 GBK：先按 UTF-8 严格解码，失败再退回本地编码(GBK)。"""
    if not data:
        return ""
    if isinstance(data, str):
        return data
    encs = []
    try:
        encs.append(locale.getpreferredencoding(False))
    except Exception:  # noqa: BLE001
        pass
    encs += ["utf-8", "gbk", "mbcs"]
    for enc in encs:
        if not enc:
            continue
        try:
            return data.decode(enc)
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace")


_WINPATH_STR_RE = re.compile(r"""(['"])((?:[^'"\\\n]|\\.)*?[A-Za-z]:\\(?:[^'"\\\n]|\\.)*?)\1""")


def _fix_py_backslashes(code: str) -> str:
    """把 Python 字面量里的 Windows 反斜杠路径改成正斜杠（修 unicodeescape 语法错误）。

    仅在原代码 compile 失败时调用；只改「盘符路径」形式的字符串字面量。
    例：'D:\\RRC-runtime\\1218test\\uploads'（源码里是单反斜杠）→ 'D:/RRC-runtime/1218test/uploads'
    """
    return _WINPATH_STR_RE.sub(
        lambda m: m.group(1) + m.group(2).replace("\\", "/") + m.group(1), code)


_COMPOUND_AFTER_SEMI_RE = re.compile(
    r";\s*(with|for|if|try|def|class|while|elif|else|except|finally)\b")


def _fix_py_compound(code: str) -> str:
    """把分号后接的复合语句（; with / ; for / ; if ...）改为换行。

    小模型常把 `a=1; with open(...) as f: ...` 写成一行；Python 不允许复合语句
    跟在分号后（SyntaxError）。仅在原代码 compile 失败时尝试；普通 `a=1; b=2`
    不受影响。
    """
    return _COMPOUND_AFTER_SEMI_RE.sub(lambda m: "\n" + m.group(1), code)


_INLINE_DEF_RE = re.compile(r"^(\s*)def\s+\w+\s*\([^)]*\)\s*:\s*(.+)$")


def _fix_py_inline_def(code: str) -> str:
    """把「def f(x): 语句; return ...; 后续顶层语句...」拆回顶层。

    小模型常把 def 与后续顶层语句写在同一行（分号连接）。Python 会把 def 行
    冒号后的全部语句都算作函数体，return 之后的顶层代码也被吞进函数 → 顶层
    随后报 NameError（如 opt 未定义）。仅在 compile 失败时尝试：对行内 def
    （含 `;` 且有 return），函数体取到该行第一个 return 语句（含）为止，其余
    语句各拆成一行顶层语句。
    """
    out = []
    changed = False
    for ln in code.split("\n"):
        m = _INLINE_DEF_RE.match(ln)
        if not m or ";" not in m.group(2):
            out.append(ln)
            continue
        indent, body = m.group(1), m.group(2)
        toks = [t.strip() for t in body.split(";") if t.strip()]
        ridx = next((i for i, t in enumerate(toks)
                     if t == "return" or t.startswith("return ")), None)
        if ridx is None or ridx == len(toks) - 1:
            out.append(ln)
            continue
        out.append(ln[:m.start(2)].rstrip())
        out.append(indent + "    " + "; ".join(toks[:ridx + 1]))
        for t in toks[ridx + 1:]:
            out.append(indent + t)
        changed = True
    return "\n".join(out) if changed else code


def _fix_py_literal_newlines(code: str) -> str:
    """模型把换行二次转义成字面 \n / \t（JSON 里写成双反斜杠）时还原成真正换行。"""
    if "\\n" not in code and "\\t" not in code:
        return code
    return code.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", "\t")


def _fix_py_multiline_strings(code: str) -> str:
    """字符串字面量里出现裸换行（模型把多行代码直接塞进单/双引号）→ 转义成 \\n。

    用状态机只处理「单/双引号字符串」内部的换行；三引号字符串允许换行不动，注释跳过。
    """
    if "'" not in code and '"' not in code:
        return code
    out = []
    i, n = 0, len(code)
    quote = None
    while i < n:
        ch = code[i]
        if quote is None:
            if ch == "#":
                j = code.find("\n", i)
                if j < 0:
                    j = n
                out.append(code[i:j])
                i = j
                continue
            if code.startswith('"""', i) or code.startswith("'''", i):
                quote = code[i:i + 3]
                out.append(quote)
                i += 3
                continue
            if ch == '"' or ch == "'":
                quote = ch
                out.append(ch)
                i += 1
                continue
            out.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            out.append(code[i:i + 2])
            i += 2
            continue
        if len(quote) == 1 and ch == "\n":
            out.append("\\n")
            i += 1
            continue
        if code.startswith(quote, i):
            out.append(quote)
            i += len(quote)
            quote = None
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _fix_py_url_escapes(code: str) -> str:
    """把文件名里的 URL 编码（%27 → '、%20 → 空格）还原。

    只处理「路径上下文里的 %27/%20」（盘符路径或 ./ ../ 开头的路径片段），
    避免把 http URL 的查询串误改；同时允许同一段代码里既有 http URL 又有
    本地路径（模型同时写了 http://.../predict 与 dog%27s.png 这类路径时，
    旧版 `"http" in code` 的整段跳过会让 %27 没被还原 → FileNotFoundError）。
    """
    if "%27" not in code and "%20" not in code:
        return code
    if not re.search(
        r"(?:^|[\s'\"(=])[A-Za-z]:[\\/][^'\"\n]*%(?:27|20)"
        r"|(?:^|[\s'\"(=])(?:\.\.?/|/)[^'\"\n]*%(?:27|20)",
        code, re.MULTILINE,
    ):
        return code
    return code.replace("%27", "'").replace("%20", " ")


_PY_SQ_QUOTED_PATH_RE = re.compile(
    r"'([^\n]*?)'(?=[ \t]*(?:[,\)\]\}:;+*#]|(?:and|or|in|is|not|if|else|for)\b|\r?$))",
    re.MULTILINE,
)


def _looks_like_py_path(text: str) -> bool:
    """粗略判断字符串内容像不像路径（含 / 或 \\，或盘符开头）。"""
    if not text:
        return False
    return "/" in text or "\\" in text or bool(re.match(r"^[A-Za-z]:", text))


def _fix_py_singlequote_paths(code: str) -> str:
    """把含未转义撇号的单引号路径字面量改成合法双引号字面量。

    小模型写含撇号的文件路径时常写成：
        open('D:/a b/dog's_toy.png')       Path('D:/a b/x'y.png')
        os.path.exists('D:/a/b'c.txt')     ['D:/a/b'c.txt']
    Python 在撇号处提前结束字符串 → SyntaxError。这里匹配「单引号开头、以单引号
    收尾，且后面紧跟 , ) ] } : ; + * # / 行尾 / and-or-in 等关键字」的片段，
    只改内容像路径（含 /、\\ 或盘符）且内部确有撇号的片段：改写成双引号字面量，
    内部 " 转义；路径里的 Windows 反斜杠顺手转 /（避免 \\t、\\U 等转义 /
    unicodeescape 坑）。普通字符串、合法双引号路径、无撇号路径均原样保留。
    仅在原代码 compile 失败时由 _run_subprocess 的自动修复链调用。
    """
    if "'" not in code:
        return code

    def _repl(m):
        content = m.group(1)
        if "'" not in content:
            return m.group(0)
        content = content.replace("\\'", "'")  # 转义过的撇号 → 真撇号
        if not _looks_like_py_path(content):
            return m.group(0)
        if "\\" in content:
            content = content.replace("\\", "/")
        content = content.replace('"', '\\"')
        return '"' + content + '"'

    return _PY_SQ_QUOTED_PATH_RE.sub(_repl, code)


def _py_compiles(code: str) -> bool:
    """代码能否通过 compile（仅语法检查，不执行）。"""
    try:
        compile(code, "<run_python>", "exec")
        return True
    except SyntaxError:
        return False


def _run_subprocess(body: str, timeout: int, is_python_code: bool = False, cwd: str = None) -> str:
    """执行命令或 Python 代码，返回原始输出（压缩交给上层 _smart_compress）。"""
    try:
        if is_python_code:
            code = body
            fixed_note = ""
            # 模型写 Windows 单反斜杠路径 → SyntaxError(unicodeescape)；自动修成正斜杠重试
            try:
                compile(code, "<run_python>", "exec")
            except SyntaxError:
                fixed = _fix_py_backslashes(code)
                if fixed != code:
                    try:
                        compile(fixed, "<run_python>", "exec")
                        code = fixed
                        fixed_note = "[提示] 代码里的 Windows 路径反斜杠已自动转成 / 后执行（以后请直接写 /）。\n"
                    except SyntaxError:
                        pass
            # 模型把 with/for/if 等复合语句写在分号后 → SyntaxError；自动改换行重试
            try:
                compile(code, "<run_python>", "exec")
            except SyntaxError:
                fixed2 = _fix_py_compound(code)
                inline_note = ""
                inl2 = _fix_py_inline_def(fixed2)
                if inl2 != fixed2 and _py_compiles(inl2):
                    fixed2 = inl2
                    inline_note = "；行内 def 的函数体已按 return 拆分，后续顶层语句已移出函数体"
                if fixed2 != code:
                    try:
                        compile(fixed2, "<run_python>", "exec")
                        code = fixed2
                        fixed_note += ("[提示] 分号后的 with/for/if 等复合语句已自动改为换行后执行"
                                       "（以后请直接多行写代码）" + inline_note + "。\n")
                    except SyntaxError:
                        pass
            # 字面量 \n（模型把 JSON 换行二次转义）→ 还原成真正换行重试
            try:
                compile(code, "<run_python>", "exec")
            except SyntaxError:
                fixed3 = _fix_py_literal_newlines(code)
                if fixed3 != code:
                    try:
                        compile(fixed3, "<run_python>", "exec")
                        code = fixed3
                        fixed_note += "[提示] 代码里的字面量 backslash-n 已自动还原成换行后执行（JSON 里直接写换行即可）。\n"
                    except SyntaxError:
                        pass
            # 单/双引号字符串里的裸换行（模型把多行代码直接塞进 '...'）→ 转义为 \n 重试
            if not _py_compiles(code):
                fixed3b = _fix_py_multiline_strings(code)
                if fixed3b != code and not _py_compiles(fixed3b):
                    fixed3b2 = _fix_py_literal_newlines(fixed3b)
                    if fixed3b2 != fixed3b and _py_compiles(fixed3b2):
                        fixed3b = fixed3b2
                if fixed3b != code and _py_compiles(fixed3b):
                    code = fixed3b
                    fixed_note += ("[提示] 字符串里的裸换行已自动转义为 \\n 后执行"
                                   "（多行代码建议用三引号 \"\"\"...\"\"\" 包起来）。\n")
            # URL 编码文件名（%27/%20）→ 还原重试
            if "%27" in code or "%20" in code:
                fixed4 = _fix_py_url_escapes(code)
                if fixed4 != code:
                    try:
                        compile(fixed4, "<run_python>", "exec")
                        code = fixed4
                        fixed_note += "[提示] 路径里的 %27/%20 已自动还原为 ' 与空格（本地文件名不做 URL 编码）。\n"
                    except SyntaxError:
                        # 还原出的撇号落在单引号字符串里 → SyntaxError；接着走单引号路径修复
                        fixed4q = _fix_py_singlequote_paths(fixed4)
                        if fixed4q != fixed4 and _py_compiles(fixed4q):
                            code = fixed4q
                            fixed_note += ("[提示] 路径里的 %27/%20 已自动还原为 ' 与空格（本地文件名不做 URL 编码）；"
                                           "撇号已自动处理（单引号路径改成双引号字面量后执行），"
                                           "以后路径含撇号请直接写双引号，如 open(\"D:/dir/a'b.png\")。\n")
            # 单引号路径含未转义撇号（open('D:/…/dog's_toy.png')）→ SyntaxError；
            # 改成双引号字面量重试。常与「分号后复合语句 / 其他反斜杠路径」同时出现，
            # 后者也一并兜底尝试（仅接受 compile 通过的候选，不破坏正常字符串）。
            # 另：路径里的撇号/空格若被 URL 编码成 %27/%20，先还原再走同一修复。
            if not _py_compiles(code):
                fixed5 = _fix_py_singlequote_paths(code)
                candidates = []
                if fixed5 != code:
                    candidates.append((fixed5, False))
                urld = _fix_py_url_escapes(code)
                if urld != code:
                    fixed5u = _fix_py_singlequote_paths(urld)
                    if fixed5u != code and fixed5u != fixed5:
                        candidates.append((fixed5u, True))
                chosen = None
                chosen_from_url = False
                chosen_base = None
                for base, from_url in candidates:
                    lbase = _fix_py_literal_newlines(base)
                    for alt in (
                        _fix_py_inline_def(_fix_py_compound(_fix_py_backslashes(base))),
                        _fix_py_compound(_fix_py_inline_def(_fix_py_compound(_fix_py_backslashes(base)))),
                        _fix_py_inline_def(_fix_py_compound(_fix_py_backslashes(lbase))),
                        _fix_py_compound(_fix_py_inline_def(_fix_py_compound(_fix_py_backslashes(lbase)))),
                        base,
                        _fix_py_compound(_fix_py_backslashes(base)),
                        _fix_py_backslashes(base),
                        _fix_py_compound(base),
                        lbase,
                        _fix_py_compound(_fix_py_backslashes(lbase)),
                        _fix_py_backslashes(lbase),
                        _fix_py_compound(lbase),
                    ):
                        if alt != code and _py_compiles(alt):
                            chosen, chosen_from_url, chosen_base = alt, from_url, base
                            break
                    if chosen is not None:
                        break
                if chosen is not None:
                    code = chosen
                    fixed_note += ("[提示] 路径里的撇号已自动处理（单引号路径改成双引号字面量后执行）；"
                                   "以后路径含撇号请直接写双引号，如 open(\"D:/dir/a'b.png\")。\n")
                    if chosen_from_url:
                        fixed_note += "[提示] 路径里的 %27/%20 已自动还原为 ' 与空格（本地文件名不做 URL 编码）。\n"
                    if chosen != chosen_base:
                        fixed_note += ("[提示] 同时自动修正了代码中的其他语法问题"
                                       "（分号后的复合语句换行 / 字面量换行还原 / Windows 反斜杠路径）。\n")
            # 兜底：字面量换行（\\n）+ 单反斜杠路径 / 分号复合语句 的组合（无撇号路径时走不到上面的候选链）
            if not _py_compiles(code):
                _ll = _fix_py_literal_newlines(code)
                for alt in (_ll,
                            _fix_py_inline_def(_fix_py_compound(_fix_py_backslashes(_ll))),
                            _fix_py_compound(_fix_py_inline_def(_fix_py_compound(_fix_py_backslashes(_ll)))),
                            _fix_py_compound(_fix_py_backslashes(_ll)),
                            _fix_py_backslashes(_ll), _fix_py_compound(_ll)):
                    if alt != code and _py_compiles(alt):
                        code = alt
                        fixed_note += "[提示] 字面量换行 / 反斜杠路径 / 分号复合语句已自动修正后执行。\n"
                        break
            # 写到临时文件再执行，避免多行代码在 -c 里的引号/换行问题。
            # 注入 sys.path（指向 src/），让临时脚本能 import 本项目的工具库（awd/ir/traffic）。
            _src_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            bootstrap = f"import sys; sys.path.insert(0, {_src_dir!r})\n"
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False, encoding="utf-8"
            ) as f:
                f.write(bootstrap + code)
                tmp_path = f.name
            try:
                r = subprocess.run(
                    [sys.executable, tmp_path],
                    capture_output=True, timeout=timeout,
                    env=_tool_env(),
                    cwd=cwd,
                )
            finally:
                os.unlink(tmp_path)
            out = _decode_output(r.stdout or b"") + _decode_output(r.stderr or b"")
            if r.returncode != 0:
                out = f"[exit={r.returncode}]\n" + out
            if r.returncode == 0 and not (out or "").strip():
                out = ("[无输出] 代码执行成功但没有 print 出任何内容。"
                       "请在代码里 print(...) 结果再试（或检查选择的对象/路径是否正确）。")
            return fixed_note + out
        # run_cmd：用 Popen + communicate，超时后 taskkill 强杀整个进程树。
        # subprocess.run(shell=True, timeout) 在 Windows 上只杀 cmd.exe，
        # 派生子进程（如 sqlmap）成孤儿继续跑且持有 stdout 句柄，导致超时失效。
        proc = subprocess.Popen(
            body, shell=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            env=_tool_env(),
            cwd=cwd,
        )
        try:
            out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_process_tree(proc.pid)
            return f"[超时 >{timeout}s，已强制终止进程树]"
        out = _decode_output(out)
        if proc.returncode != 0:
            out = f"[exit={proc.returncode}]\n" + (out or "")
        return out or ""
    except subprocess.TimeoutExpired:
        return f"[超时 >{timeout}s，命令被终止]"
    except Exception as e:  # noqa: BLE001
        return f"[执行出错] {e}"


def work_dir_for(task_name):
    """题目临时工作目录（temp_work/<题目名>/），集中管理解题临时产物。"""
    if not task_name:
        return None
    return os.path.join("temp_work", _sanitize_name(task_name))


_TOOL_OUT_DIRNAME = "_tool_out"
_TOOL_OUT_SPOOL_THRESHOLD = 3000        # 落盘阈值上限：min(config.max_output_chars, 3000)
_TOOL_OUT_MAX_BYTES = 3 * 1024 * 1024   # 单个落盘文件上限 3MB（超出只存头尾）
_READ_FILE_MAX_READ_BYTES = 8 * 1024 * 1024  # 超大文本只读前 8MB 统计行号
_LIST_DIR_MAX = 250
_LIST_DIR_DEFAULT_DEPTH = 2
_LIST_DIR_MAX_DEPTH = 8
_READ_FILE_DEFAULT_LINES = 200
_READ_FILE_DEFAULT_MAX_CHARS = 7000
_READ_FILE_MAX_LINES = 2000


def _as_int(value, default, minimum=None, maximum=None):
    """宽松转 int（JSON 里写成字符串/非法值都回退默认），并按上下界夹取。"""
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = default
    if minimum is not None:
        v = max(minimum, v)
    if maximum is not None:
        v = min(maximum, v)
    return v


def _parse_path_tool_arg(arg):
    """解析 list_dir / read_file 参数：路径字符串，或 JSON 对象 / JSON 字符串。

    返回 (dict 参数, 路径字符串)。不是 JSON 就把原串当路径（路径本身可能含 {）。
    """
    if arg is None:
        return {}, ""
    if isinstance(arg, dict):
        return dict(arg), str(arg.get("path") or arg.get("dir") or arg.get("file") or "")
    s = str(arg).strip()
    if not s:
        return {}, ""
    if s[0] == "{":
        try:
            obj = json.loads(s)
        except (ValueError, TypeError):
            obj = None
        if isinstance(obj, dict):
            return obj, str(obj.get("path") or obj.get("dir") or obj.get("file") or "")
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            val = json.loads(s)
            if isinstance(val, str):
                return {}, val
        except (ValueError, TypeError):
            pass
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return {}, s[1:-1]
    return {}, s


def _resolve_user_path(path, work_dir=None):
    """把用户给的路径解析成绝对路径：相对路径相对 work_dir（缺省 cwd）。"""
    p = str(path or "").strip()
    if len(p) >= 2 and p[0] == p[-1] and p[0] in ("'", '"'):
        p = p[1:-1]
    p = os.path.expanduser(p)
    if not os.path.isabs(p):
        base = os.path.abspath(work_dir) if work_dir else os.getcwd()
        p = os.path.join(base, p)
    return os.path.abspath(p)


def _dir_entry_is_dir(entry) -> bool:
    """DirEntry 是否为真目录（符号链接/ junction 不跟随，避免递归成环）。"""
    try:
        return entry.is_dir(follow_symlinks=False)
    except OSError:
        return False


def _list_dir_impl(arg, work_dir=None) -> str:
    """list_dir 实现：BFS 递归列目录，默认 depth=2、最多 250 项，目录在前。"""
    obj, path = _parse_path_tool_arg(arg)
    if not path and obj:
        path = obj.get("path") or obj.get("dir") or ""
    depth = _as_int(
        obj.get("depth", _LIST_DIR_DEFAULT_DEPTH) if obj else _LIST_DIR_DEFAULT_DEPTH,
        _LIST_DIR_DEFAULT_DEPTH, 1, _LIST_DIR_MAX_DEPTH,
    )
    if str(path).strip():
        root = _resolve_user_path(path, work_dir)
    else:
        root = os.path.abspath(work_dir) if work_dir else os.getcwd()
    if not os.path.exists(root):
        _hint = ""
        if str(path).strip().startswith("/") or str(path).strip().lower().startswith("http"):
            _hint = (" 提示：这像是网页路径/URL，不是本地目录——网页内容请用 run_cmd 的 curl -s <URL> -o <文件名> 保存到 work_dir，"
                     "或 run_python requests 直接请求分析。")
        return ("[错误] 目录不存在：%s。请确认路径（相对路径相对 work_dir）；"
                "可先对上级目录调用 list_dir，或直接 list_dir(\"\") 看 work_dir。%s" % (root, _hint))
    if not os.path.isdir(root):
        return ("[错误] 不是目录：%s（这是文件）。读内容请用 read_file；"
                "看它所在目录请对上级目录调用 list_dir。" % root)
    dirs, files, errors = [], [], []
    truncated = False
    used = 0
    queue = [(root, 1)]
    while queue and not truncated:
        cur, level = queue.pop(0)
        try:
            with os.scandir(cur) as it:
                entries = list(it)
        except OSError as e:
            errors.append((cur, str(e)))
            continue
        sub_dirs = sorted([e for e in entries if _dir_entry_is_dir(e)],
                          key=lambda e: e.name.lower())
        plain_files = sorted([e for e in entries if not _dir_entry_is_dir(e)],
                             key=lambda e: e.name.lower())
        for e in sub_dirs:
            if used >= _LIST_DIR_MAX:
                truncated = True
                break
            ap = os.path.abspath(e.path)
            dirs.append(ap)
            used += 1
            if level < depth:
                queue.append((ap, level + 1))
        for e in plain_files:
            if used >= _LIST_DIR_MAX:
                truncated = True
                break
            ap = os.path.abspath(e.path)
            try:
                size = e.stat(follow_symlinks=False).st_size
            except OSError:
                size = None
            files.append((ap, size))
            used += 1
    lines = ["目录：%s（depth=%d，最多 %d 项）" % (root, depth, _LIST_DIR_MAX)]
    if not dirs and not files and not errors:
        lines.append("（空目录）")
    lines.extend("[D] " + d for d in dirs)
    for fp, size in files:
        lines.append("[F] %s (%s B)" % (fp, size) if size is not None
                     else "[F] %s (大小未知)" % fp)
    for ep, err in errors:
        lines.append("[!] 无法读取：%s（%s）" % (ep, err))
    if truncated:
        lines.append("[已截断] 超过 %d 项，仅显示前 %d 项；"
                     "可对子目录单独 list_dir（或减小 depth）继续看。"
                     % (_LIST_DIR_MAX, _LIST_DIR_MAX))
    elif files:
        lines.append("提示：文本文件（.py/.md/.txt 等）用 read_file 分段阅读；二进制文件用 run_python 处理。")
    return "\n".join(lines)


def _read_file_impl(arg, work_dir=None) -> str:
    """read_file 实现：UTF-8 文本按行号分段读；二进制/非 UTF-8 提示改用 run_python。"""
    obj, path = _parse_path_tool_arg(arg)
    if obj and not path:
        path = obj.get("path") or obj.get("file") or ""
    if not str(path).strip():
        return ("[错误] read_file 需要文件路径。用法：read_file(\"temp_work/<题>/hint.py\") 或 "
                "read_file('{\"path\":\"...\",\"start\":1,\"lines\":200}')；不确定文件名请先 list_dir。")
    start = _as_int(obj.get("start", 1) if obj else 1, 1, 1, None)
    line_count = _as_int(obj.get("lines", _READ_FILE_DEFAULT_LINES) if obj else _READ_FILE_DEFAULT_LINES,
                         _READ_FILE_DEFAULT_LINES, 1, _READ_FILE_MAX_LINES)
    max_chars = _as_int(obj.get("max_chars", _READ_FILE_DEFAULT_MAX_CHARS) if obj
                        else _READ_FILE_DEFAULT_MAX_CHARS,
                        _READ_FILE_DEFAULT_MAX_CHARS, 200, 50000)
    path = _resolve_user_path(path, work_dir)
    # 兼容模型常见的「路径:起-止」「路径:行」写法（v4 独立测验里模型 5 次把
    # SKILL.md:122-148 直接当路径传给 read_file，导致「文件不存在」空转）。
    # 仅当解析出的 path 不存在、且去掉行号后缀后文件真实存在时才自动转换。
    if not obj and not os.path.exists(path):
        _mm = re.match(r"^(.*?)[:：](\d+)\s*(?:[-–—~]\s*(\d+))?$", path)
        if _mm and os.path.exists(_mm.group(1)):
            path = _mm.group(1)
            start = max(1, int(_mm.group(2)))
            if _mm.group(3):
                line_count = max(1, int(_mm.group(3)) - start + 1)
            else:
                line_count = 1
    if not os.path.exists(path):
        _hint = ""
        _np = str(path).replace("\\", "/")
        if ("/static/" in _np or _np.lower().endswith((".js", ".css", ".html")) or
                (not obj and str(path).strip().lower().startswith(("http://", "https://")))):
            _hint = (" 提示：如果这是网页路径/URL（如 /static/main.js），它不是本地文件"
                     "——请先用 run_cmd 抓取并保存到 work_dir（如 curl -s \"http://<host>/static/main.js\" -o main.js），"
                     "再 read_file(\"main.js\") 分段读；也可用 run_python requests 读。")
        return ("[错误] 文件不存在：%s。请先用 list_dir 查看目录，确认文件名"
                "（空格/中文/撇号等需原样保留）。%s" % (path, _hint))
    if os.path.isdir(path):
        return ("[错误] 这是目录不是文件：%s。请用 list_dir 查看目录内容，"
                "再对它下面的文件调用 read_file。" % path)
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            data = f.read(_READ_FILE_MAX_READ_BYTES + 1)
    except OSError as e:
        return "[错误] 读取失败：%s（%s）" % (path, e)
    clipped = len(data) > _READ_FILE_MAX_READ_BYTES
    if clipped:
        data = data[:_READ_FILE_MAX_READ_BYTES]
    if b"\x00" in data:
        return ("[二进制文件] %s（%d 字节，含 NUL 字节），不是文本，未按行显示。"
                "请用 run_python 以二进制方式读取/解析（如 open(path,'rb').read()、struct、hexdump）。"
                % (path, size))
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        if not clipped:
            return ("[二进制/非 UTF-8 文件] %s（%d 字节，UTF-8 解码失败），未按行显示。"
                    "二进制请用 run_python 读取（open(path,'rb').read()）；若是 GBK/GB18030 文本，"
                    "可 run_python 里 open(path, encoding='gbk').read()。" % (path, size))
        text = data.decode("utf-8-sig", errors="replace")  # 大文件切在多字节字符中间
    all_lines = text.splitlines()
    total = len(all_lines)
    if clipped:
        header = ("文件：%s（共至少 %d 行（仅读取前 %dMB 统计），%d 字节）"
                  % (path, total, _READ_FILE_MAX_READ_BYTES // (1024 * 1024), size))
    else:
        header = "文件：%s（共 %d 行，%d 字节）" % (path, total, size)
    if total == 0:
        return header + "\n（空文件，没有内容）"
    if start > total:
        return (header + "\n[超出范围] start=%d 超出文件末尾（共 %d 行）；请从 start=1 重新读取。"
                % (start, total))
    lines_out = [header]
    shown = 0
    used_chars = 0
    last_ln = start - 1
    end = min(total, start - 1 + line_count)
    i = start - 1
    while i < end:
        ln = i + 1
        raw = all_lines[i]
        prefix = "%d | " % ln
        room = max_chars - used_chars - len(prefix)
        if shown > 0 and room < 24:
            break
        avail = max(room, 24)
        cut = False
        if len(raw) > avail:
            raw = raw[:avail] + (" …[本行过长已截断（原 %d 字符）；可加大 max_chars 或只用 run_python 读这一行]"
                                 % len(all_lines[i]))
            cut = True
        line_text = prefix + raw
        lines_out.append(line_text)
        used_chars += len(line_text) + 1
        shown += 1
        last_ln = ln
        i += 1
        if cut:
            break
    a = start
    b = last_ln if shown else start - 1
    if b < total:
        nxt = b + 1
        cont = json.dumps({"path": path.replace("\\", "/"), "start": nxt},
                          ensure_ascii=False, separators=(",", ":"))
        lines_out.append("共 %d 行，已显示 %d-%d 行；继续读：%s" % (total, a, b, cont))
    else:
        # 已读到文件末尾：不再给「继续读」参数（否则模型会按提示去读超出范围的行，白耗步数）
        lines_out.append("共 %d 行，已显示 %d-%d 行（已到文件末尾，无需再读）。" % (total, a, b))
    return "\n".join(lines_out)


def _next_spool_file(out_dir, tool):
    """在 out_dir 下按「已有最大序号 + 1」独占创建 <seq>_<tool>.txt。"""
    os.makedirs(out_dir, exist_ok=True)
    seq = 0
    try:
        for name in os.listdir(out_dir):
            m = re.match(r"^(\d+)_", name)
            if m:
                seq = max(seq, int(m.group(1)))
    except OSError:
        pass
    for _ in range(100000):
        seq += 1
        path = os.path.join(out_dir, "%d_%s.txt" % (seq, tool))
        try:
            return path, open(path, "x", encoding="utf-8", errors="replace", newline="\n")
        except FileExistsError:
            continue
    raise OSError("无法在 %s 分配新的输出序号" % out_dir)


def _write_tool_output(out, tool, work_dir=None):
    """把完整输出写入 <work_dir or cwd>/_tool_out/<seq>_<tool>.txt。

    单文件上限 3MB：超出只存头尾并在文件中间注明。返回 (绝对路径, 是否截断)。
    """
    base = os.path.abspath(work_dir) if work_dir else os.getcwd()
    out_dir = os.path.join(base, _TOOL_OUT_DIRNAME)
    data = out.encode("utf-8", "replace")
    clipped = len(data) > _TOOL_OUT_MAX_BYTES
    if clipped:
        note = ("\n[输出超过单文件 %dMB 上限（共 %d 字符 / %d 字节）：仅保留头尾，中间部分未落盘]\n"
                % (_TOOL_OUT_MAX_BYTES // (1024 * 1024), len(out), len(data)))
        budget = max(1024, _TOOL_OUT_MAX_BYTES - len(note.encode("utf-8")) - 16)
        half = budget // 2
        text = (data[:half].decode("utf-8", errors="ignore") + note
                + data[-half:].decode("utf-8", errors="ignore"))
    else:
        text = out
    path, fh = _next_spool_file(out_dir, tool)
    with fh:
        fh.write(text)
    return os.path.abspath(path), clipped


def _finish_tool_output(out, config, tool, work_dir=None) -> str:
    """run_cmd / run_python 统一出口：小输出只压缩；超过阈值则完整落盘 + 返回路径指针。"""
    out = out or ""
    max_chars = int(getattr(config, "max_output_chars", 4000) or 4000)
    threshold = min(max_chars, _TOOL_OUT_SPOOL_THRESHOLD)
    if len(out) <= threshold:
        return _smart_compress(out, max_chars)
    compressed = _smart_compress(out, max_chars)
    try:
        path, clipped = _write_tool_output(out, tool, work_dir)
    except Exception:  # noqa: BLE001
        try:
            path, clipped = _write_tool_output(out, tool, tempfile.gettempdir())
        except Exception as e:  # noqa: BLE001
            return compressed + ("\n[输出过长：完整输出 %d 字符落盘失败（%s）；"
                                 "请把结果过滤/分页后只打印关键部分，不要重复打印大对象]" % (len(out), e))
    msg = compressed + ("\n[输出过长：完整输出 %d 字符已存到 %s；"
                        "可用 read_file 分段查看，不要重复打印大对象]" % (len(out), path))
    if clipped:
        msg += ("\n[注意：输出超过单文件 %dMB 上限，%s 仅保留头尾，中间部分未落盘；"
                "请用 run_python 过滤/切片后只打印需要的片段]"
                % (_TOOL_OUT_MAX_BYTES // (1024 * 1024), path))
    return msg


def make_tools(config, work_dir=None) -> dict:
    flags: list = []

    def run_cmd(cmd: str) -> str:
        if getattr(config, "safety_guard", True):
            reason = check_dangerous(cmd, "cmd")
            if reason:
                return blocked_message(reason)
        out = _run_subprocess(cmd, config.cmd_timeout, cwd=work_dir)
        return _finish_tool_output(out, config, "run_cmd", work_dir)

    def run_python(code: str) -> str:
        if getattr(config, "safety_guard", True):
            reason = check_dangerous(code, "python")
            if reason:
                return blocked_message(reason)
        out = _run_subprocess(code, config.cmd_timeout, is_python_code=True, cwd=work_dir)
        return _finish_tool_output(out, config, "run_python", work_dir)

    def list_dir(arg: str = "") -> str:
        return _list_dir_impl(arg, work_dir)

    def read_file(arg: str = "") -> str:
        return _read_file_impl(arg, work_dir)

    def search_knowledge(query: str) -> str:
        try:
            from .knowledge_search import search as _search
            results = _search(query, top_k=8)
        except Exception as e:  # noqa: BLE001
            return f"[知识库检索出错] {e}"
        if not results:
            return ("知识库未命中「" + query + "」。可换关键词重试（CVE 编号 / 产品名 / 漏洞类型），"
                    "或用 run_cmd findstr 兜底。")
        lines = ["知识库检索「%s」命中 %d 条（按相关度排序）：" % (query, len(results))]
        for i, r in enumerate(results, 1):
            cve = ("  " + r["cve"]) if r["cve"] else ""
            lines.append("%d. [%s] %s%s" % (i, r["cat"], r["title"], cve))
            lines.append("   路径: " + _KB_RAW_DIR + "/" + r["path"])
        lines.append("读命中文件全文（先读前 60 行，按需深读）——用 run_python（路径含空格/中文时别用 cmd type）：")
        lines.append("from pathlib import Path; print(Path(r'" + _KB_RAW_DIR + "/<路径>').read_text(encoding='utf-8')[:3000])")
        return "\n".join(lines)

    def search_skill(query: str) -> str:
        try:
            from .skill_search import search as _search
            results = _search(query, top_k=4)
        except Exception as e:  # noqa: BLE001
            return f"[技能库检索出错] {e}"
        if not results:
            return ("技能库未命中「" + query + "」。可换技术关键词（如 SQL注入/SSTI/ROP/堆利用/隐写/Coppersmith）。")
        # 12-20：直接返回命中章节的正文原文（保留代码块），模型不用再 read_file 一遍。
        # 实测大典/技能单节中位数 182 字、p90 865 字 → 一般 1–3 节就够；再长按预算截断。
        max_total, max_one = 5200, 2400
        lines = ["技能库检索「%s」命中 %d 个章节（已附正文，按相关度排序）：" % (query, len(results))]
        used = 0
        for i, r in enumerate(results, 1):
            body = (r.get("text") or r.get("snippet") or "").strip()
            lines.append("%d. [%s] %s → %s（第%d-%d行）" % (
                i, r["cat"], r["file"], r["section"], r["line_start"], r["line_end"]))
            budget = min(max_one, max(400, max_total - used))
            cut = len(body) > budget
            shown = body[:budget]
            if cut:
                rest = len(body) - budget
                shown += "\n…（本节还有 %d 字未显示；看全文：read_file %s）" % (rest, json.dumps({
                    "path": _SKILLS_DIR.replace("\\", "/") + "/" + r["path"],
                    "start": r["line_start"],
                    "lines": r["line_end"] - r["line_start"] + 1,
                }, ensure_ascii=False, separators=(",", ":")))
            lines.append(shown)
            used += len(shown)
            if used >= max_total:
                if i < len(results):
                    lines.append("（已达输出上限，余下 %d 个结果未展开；可换更精准关键词再搜）" % (len(results) - i))
                break
        lines.append("提示：正文已直接给出——照它做，别重复检索同一 query；按「判定/步骤」自己写代码并 run_python 验证。")
        lines.append("read_file 参数请用 JSON 对象（{\"path\":\"...\",\"start\":N,\"lines\":M}）；也支持「路径:起-止」简写。")
        return "\n".join(lines)

    def search_wp(query: str) -> str:
        try:
            from .search_wp import search as _search
            results = _search(query, top_k=6)
        except Exception as e:  # noqa: BLE001
            return f"[WP库检索出错] {e}"
        if not results:
            return ("WP库未命中「" + query + "」。可换漏洞类型/技术标签（如 SQL注入/反序列化/RSA/文件包含/隐写/CRC）。")
        lines = ["WP库检索「%s」命中 %d 条（历年大赛 WriteUp/脚本，按相关度排序）：" % (query, len(results))]
        for i, r in enumerate(results, 1):
            if r["kind"] == "wp":
                head = "[%s] %s（%s）" % (r["vuln_type"][0] if r["vuln_type"] else "wp",
                                          r["title"], r["contest"])
            else:
                head = "[脚本] %s" % r["title"]
            lines.append("%d. %s" % (i, head))
            if r.get("one_liner"):
                lines.append("   一句话: " + r["one_liner"][:90])
            lines.append("   路径: reference/Des-CTF-Knowledge-main/" + r["path"])
        lines.append("读命中文件：run_python 执行（替换 <路径>）：")
        lines.append("from pathlib import Path; print(Path(r'D:/Rapid Response Collective Agent/reference/Des-CTF-Knowledge-main/<路径>').read_text(encoding='utf-8')[:3000])")
        return "\n".join(lines)

    def search_cases(query: str) -> str:
        try:
            from .case_search import search as _search
            results = _search(query, top_k=5)
        except Exception as e:  # noqa: BLE001
            return f"[案例库检索出错] {e}"
        if not results:
            return ("案例库未命中「" + query + "」。可换产品名/端口/漏洞类型（如 Ollama/11434、达梦/5236、SM4）。")
        lines = ["案例库检索「%s」命中 %d 条（AI/信创已验证打法）：" % (query, len(results))]
        for i, r in enumerate(results, 1):
            lines.append("%d. [%s] %s" % (i, r["domain"], r["title"]))
            lines.append("   特征: " + "；".join(r.get("features", [])[:4]))
            lines.append("   首步: " + "；".join(r.get("first_steps", [])[:2]))
            lines.append("   命令: " + "；".join(r.get("commands", [])[:2]))
            lines.append("   坑: " + "；".join(r.get("pitfalls", [])[:2]))
        return "\n".join(lines)

    def submit_flag(flag: str) -> str:
        flag = flag.strip()
        # 轻量「顾问审查」：校验 flag 基本结构（任意前缀{内容}，如 flag{}/ctf{}/TSGCTF{}）。
        # 只拦完全不像 flag 的输入，不强制修改前缀——比赛 flag 前缀多样，篡改会提交失败。
        if not re.match(r"^[A-Za-z0-9_]{1,32}\{[^\s}]+\}$", flag):
            return (
                f"[警告] flag 格式可疑：{flag!r}。常见格式为 前缀{{内容}}"
                "（如 flag{...}、ctf{...}、TSGCTF{...}），请核对后重新提交。"
            )
        with open(config.flag_file, "a", encoding="utf-8") as f:
            f.write(flag + "\n")
        flags.append(flag)
        msg = f"flag 已记录：{flag}（累计 {len(flags)} 个）"

        # 提交接口插件（可选）：配置了 FLAG_SUBMIT_URL 则自动 POST 提交。
        # 失败只提示不阻塞——flag 已落本地，赛后人工兜底。
        if config.flag_submit_url:
            import json as _json
            import urllib.request

            req = urllib.request.Request(
                config.flag_submit_url,
                data=_json.dumps({"flag": flag}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=15) as resp:
                    body = resp.read(300).decode("utf-8", "ignore")
                    msg += f"；提交接口响应 {resp.status}：{body[:150]}"
            except Exception as e:  # noqa: BLE001
                msg += f"；[提交接口错误] {e}（flag 已本地记录，可赛后人工提交）"
        return msg

    return {
        "run_cmd": Tool(
            "run_cmd",
            "执行 shell 命令并返回输出（cmd 语法）。找不到附件先 list_dir 定位，文本源码用 read_file 读。"
            "输出过长时只把压缩后的摘要返回给你，"
            "完整输出会自动落盘到 _tool_out/<序号>_run_cmd.txt 并返回路径指针——"
            "不要重复打印大对象，用 read_file 分段看落盘文件，或让命令自己过滤/head 后只输出关键部分。",
            run_cmd,
        ),
        "run_python": Tool(
            "run_python",
            "执行一段完整 Python 代码并返回 stdout/stderr。找不到附件或源码时先 list_dir，"
            "纯文本（.py/.md/.txt）用 read_file 读；二进制/非 UTF-8 用 run_python 处理。"
            "输出过长时只返回摘要，完整输出自动落盘到 _tool_out/<序号>_run_python.txt 并返回路径指针——"
            "不要重复打印大对象，用 read_file 分段看落盘文件，或只 print 需要的片段。",
            run_python,
        ),
        "list_dir": Tool(
            "list_dir",
            "list_dir：第一步列目录找附件/题目文件。参数 arg 可为空（默认列当前 work_dir），"
            "或路径字符串（相对路径相对 work_dir，也支持绝对路径），"
            "或 JSON 字符串 {\"path\":\"...\",\"depth\":2} 控制递归深度。"
            "目录在前([D])、文件在后([F] 带字节大小)，默认 depth=2、最多 250 项，超出会提示截断。"
            "看完后：文本文件用 read_file 读，二进制文件用 run_python 处理。",
            list_dir,
        ),
        "read_file": Tool(
            "read_file",
            "read_file：按行号分段读文本文件（返回「行号 | 内容」）。arg 为路径字符串（相对 work_dir），"
            "或 JSON 字符串 {\"path\":\"...\",\"start\":1,\"lines\":200,\"max_chars\":7000} 深读/分页；"
            "结尾会提示总行数和「继续读」参数。二进制文件（含 NUL 或非 UTF-8）会提示改用 run_python；"
            "读不到时先 list_dir 确认文件名（空格/中文/撇号需原样保留）。"
            "run_cmd/run_python 的超长输出已落盘到 _tool_out/，用本工具分段查看。",
            read_file,
        ),
        "search_knowledge": Tool("search_knowledge", "在本地漏洞情报库检索 CVE/漏洞文档，返回相关文档路径", search_knowledge),
        "search_skill": Tool("search_skill", "在解题方法论库检索技术点章节，返回文件+章节+行号", search_skill),
        "search_wp": Tool("search_wp", "在历年大赛 WriteUp 库检索同类题思路与现成脚本，返回文件路径", search_wp),
        "search_cases": Tool("search_cases", "在 AI/信创案例库检索已验证打法（特征/首步/命令/坑）", search_cases),
        "submit_flag": Tool("submit_flag", "提交 flag", submit_flag),
    }
