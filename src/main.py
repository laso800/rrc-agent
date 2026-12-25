"""入口：加载配置，读取题目，运行 Agent（单题 或 多题并行）。

用法：
    python main.py "题目描述文本"
    python main.py --file examples/demo_base64.md
    python main.py --dir examples             # 并行解目录下所有题
    python main.py --file x.md --steps 30
"""
import os
import sys

# 保证无论从哪个目录运行，都能 import 到 agent 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import argparse  # noqa: E402

from agent.config import Config  # noqa: E402
from agent.agent import Agent  # noqa: E402
from agent.coordinator import solve_many, solve_one_racing, load_challenges_from_dir  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="最小 ReAct CTF 解题 Agent")
    ap.add_argument("challenge", nargs="?", help="题目描述文本")
    ap.add_argument("--file", help="从文件读取题目")
    ap.add_argument("--dir", help="从目录加载多道题并行求解")
    ap.add_argument("--workers", type=int, default=3, help="并行数（配合 --dir）")
    ap.add_argument("--steps", type=int, help="最大步数（覆盖 .env 的 MAX_STEPS）")
    ap.add_argument("--race", action="store_true", help="单题赛马：多模型并行解同一题")
    ap.add_argument("--models", default="deepseek-flash,deepseek-chat", help="赛马模型列表（逗号分隔，配合 --race）")
    ap.add_argument("--name", help="题目命名（日志存到 logs/<名称>/ 子文件夹）")
    args = ap.parse_args()

    config = Config.from_env()
    if args.steps:
        config.max_steps = args.steps

    # ---- 多题并行 ----
    if args.dir:
        challenges = load_challenges_from_dir(args.dir)
        if not challenges:
            print(f"目录 {args.dir} 下没有 .md/.txt 题目文件。")
            return
        print(f"模型：{config.model} | 并行解 {len(challenges)} 道题 | 并发 {args.workers}")
        print("=" * 60)
        results = solve_many(challenges, config, max_workers=args.workers)
        print("=" * 60)
        solved = sum(1 for r in results.values() if r["ok"])
        print(f"汇总：{solved}/{len(results)} 完成")
        for name, r in results.items():
            mark = "OK " if r["ok"] else "FAIL"
            print(f"  [{mark}] {name}（{r['steps']} 步）{r.get('thought', '')}")
        return

    # ---- 单题 ----
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            challenge = f.read()
    elif args.challenge:
        challenge = args.challenge
    else:
        print("输入题目描述（以 Ctrl+D / Ctrl+Z 结束）：")
        challenge = sys.stdin.read()

    if not challenge.strip():
        print("题目为空，退出。")
        return

    # 确定题目名（日志子文件夹）：--name 优先，其次 --file 文件名
    task_name = args.name
    if not task_name and args.file:
        task_name = os.path.splitext(os.path.basename(args.file))[0]

    # ---- 单题赛马 ----
    if args.race:
        models = [m.strip() for m in args.models.split(",") if m.strip()]
        print(f"单题赛马：{len(models)} 个模型并行解 | 最大步数：{config.max_steps}")
        print("=" * 60)
        results = solve_one_racing(challenge, config, models, task_name=task_name)
        print("=" * 60)
        winners = [(m, r) for m, r in results if r["ok"]]
        if winners:
            m, r = winners[0]
            print(f"胜出：{m}（{r['steps']} 步）{r.get('thought', '')}")
            if r.get("findings"):
                print(f"发现：{'; '.join(r['findings'])}")
        else:
            print("无模型解出。")
        return

    print(f"模型：{config.model} | 最大步数：{config.max_steps}")
    print("=" * 60)

    agent = Agent(config, task_name=task_name)
    result = agent.solve(challenge)

    print("=" * 60)
    print(f"结果：{'完成' if result['ok'] else '未完成'}，步数：{result['steps']}")
    if result.get("thought"):
        print(f"结论：{result['thought']}")
    if result.get("findings"):
        print(f"发现：{'; '.join(result['findings'])}")
    print(f"日志：{agent.session.log_path}")


if __name__ == "__main__":
    main()
