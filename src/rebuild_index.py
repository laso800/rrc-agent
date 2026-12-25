"""重建知识库索引（knowledge + skills）。

用法：python rebuild_index.py

当 assets/knowledge/raw/ 或 assets/skills/ 下新增/修改了 md 文件后运行，
刷新对应的 index.json，让 search_knowledge / search_skill 检索到最新内容。

索引是惰性构建的（首次 search 时自动 build），此脚本用于「手动强制重建」场景：
- 新增了漏洞文档 / 解题技巧后想立即生效
- 索引文件损坏需要重生成
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from agent.knowledge_search import build_index as build_knowledge
from agent.skill_search import build_index as build_skill


def main():
    n1, p1 = build_knowledge()
    print(f"[knowledge] {n1} 条 → {p1}")
    n2, _, p2 = build_skill()
    print(f"[skills] {n2} 个章节 → {p2}")
    print("重建完成。")


if __name__ == "__main__":
    main()
