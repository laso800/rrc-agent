"""多题并行编排：把多道题分发给多个 Agent 并行求解。

设计参照 verialabs/ctf-agent 的 coordinator 思想（Phase 2 简化版）：
用线程池并行跑多题；Phase 3 再升级为「多模型赛马 + 消息总线共享发现」。
"""
import concurrent.futures
import dataclasses
import os
import threading

from .agent import Agent
from .config import Config


def solve_many(challenges: dict, config: Config, max_workers: int = 3, on_done=None) -> dict:
    """challenges: {题目名: 题目文本}。返回 {题目名: 结果}。

    on_done(name, result, log_path)：每完成一题即回调，用于实时把结果/日志路径
    写回外部（如 challenges.json），实现「每道题独立日志、即时反馈」，而非等全部跑完。
    """
    results = {}

    def _run(item):
        name, spec = item
        if isinstance(spec, dict):
            text = spec.get("text", "")
            mode = spec.get("flag_mode")
            paths = {
                "work_dir": spec.get("work_dir"),
                "log_dir": spec.get("log_dir"),
                "state_path": spec.get("state_path"),
            }
        else:
            text = spec
            mode = None
            paths = {}
        cfg = dataclasses.replace(config, flag_mode=mode) if mode else config
        agent = Agent(cfg, task_name=name, **paths)
        res = agent.solve(text)
        return name, res, agent.session.log_path

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_run, (n, t)) for n, t in challenges.items()]
        for fut in concurrent.futures.as_completed(futures):
            name, res, log_path = fut.result()
            results[name] = res
            print(f"[{name}] {'完成' if res['ok'] else '未完成'}（{res['steps']} 步）")
            if on_done:
                try:
                    on_done(name, res, log_path)
                except Exception as e:  # noqa: BLE001
                    print(f"[警告] on_done 回调失败：{e}")

    return results


def solve_one_racing(challenge: str, config: Config, models: list, task_name: str = None,
                     flag_mode: str = None, agent_paths: dict = None) -> list:
    """单题赛马：一道题多个模型并行解，谁先出 flag 谁赢。

    增强（C023）：省钱赛马——某模型先解出（ok）即通过 stop_check 停掉其余模型，
    避免昂贵模型（如 v4-pro）继续烧满轮数。被停模型返回 ok=False，不参与胜出判定。
    models 如 ["deepseek-flash", "deepseek-v4-pro"]。
    返回 [(模型, 结果), ...]，按完成顺序。
    """
    results = []
    stop_events = {m: threading.Event() for m in models}

    def _run(model):
        cfg = dataclasses.replace(config, model=model)
        if flag_mode:
            cfg.flag_mode = flag_mode
        agent = Agent(cfg, task_name=task_name,
                      stop_check=lambda: stop_events[model].is_set(),
                      **(agent_paths or {}))
        return model, agent.solve(challenge)

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(models)) as pool:
        futures = [pool.submit(_run, m) for m in models]
        for fut in concurrent.futures.as_completed(futures):
            model, res = fut.result()
            results.append((model, res))
            print(f"[{model}] {'完成' if res['ok'] else '未完成'}（{res['steps']} 步）")
            if res.get("ok"):
                # 有模型解出：停止其余模型，避免继续烧钱
                for m in models:
                    if m != model:
                        stop_events[m].set()

    return results


def load_challenges_from_dir(directory: str) -> dict:
    """从目录加载多道题：每个 .md / .txt 文件是一道题。"""
    challenges = {}
    for fn in sorted(os.listdir(directory)):
        if fn.endswith((".md", ".txt")):
            with open(os.path.join(directory, fn), encoding="utf-8") as f:
                challenges[fn] = f.read()
    return challenges
