"""日志分析器：从解题日志自动提取问题摘要，避免全文阅读。

用法：python analyze_logs.py [logs目录]（默认 logs）
输出：每个日志文件的问题摘要（缺库/超时/报错/停损/LLM失败/解析失败）。
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

PROBLEM_PATTERNS = {
    "缺库/缺模块": r"No module named|ModuleNotFoundError|不是内部或外部命令|command not found|'[^']*' is not recognized",
    "超时": r"超时|Timeout|timed out",
    "报错": r"Traceback|SyntaxError|\[exit=[1-9]",
    "停损": r"停损提示|相同调用",
    "LLM失败": r"LLM 调用失败|余额不足|Key 无效",
    "解析失败": r"无法解析|不是合法 JSON|连续.*解析失败",
}


def analyze_log(path: str) -> list:
    """分析单个日志，返回问题摘要列表。"""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return ["[无法读取]"]

    problems = []
    for name, pat in PROBLEM_PATTERNS.items():
        matches = re.findall(pat, text)
        if matches:
            m = re.search(pat, text)
            ctx = text[max(0, m.start() - 30):m.end() + 40].replace("\n", " ")
            problems.append(f"{name}（{len(matches)} 次）→ {ctx}")
    return problems


def main():
    log_dir = sys.argv[1] if len(sys.argv) > 1 else "logs"
    if not os.path.isdir(log_dir):
        print(f"目录不存在：{log_dir}")
        return

    total = 0
    for root, _, files in os.walk(log_dir):
        for fn in sorted(files):
            if not fn.endswith(".log"):
                continue
            path = os.path.join(root, fn)
            problems = analyze_log(path)
            if problems:
                total += 1
                print(f"\n=== {os.path.relpath(path, log_dir)} ===")
                for p in problems:
                    print(f"  - {p}")
    print(f"\n共 {total} 个日志有问题（其余无异常）。")


if __name__ == "__main__":
    main()
