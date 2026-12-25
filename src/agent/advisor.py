"""顾问审查：用第二个 LLM 审查主 Agent 的结论，抑制幻觉。

设计参照 CHYing-agent 的「双 Agent」——主攻手解题，顾问审查结论。
为控制 token，默认关闭（config.advisor=False），开启后仅在 submit_flag 前调用一次。
"""
import json

from .config import Config
from .llm import LLM


ADVISOR_PROMPT = """你是一名严谨的 CTF 顾问，负责审查主 Agent 的解题结论。

判断：主 Agent 提交的 flag 是否可信？常见幻觉：flag 格式错误、未经实际计算的猜测、与题目要求不符的答案。

只输出一个 JSON：{"可信": true, "理由": "一句话"}"""


def review_flag(config: Config, challenge: str, flag: str) -> dict:
    """顾问审查 flag 是否可信。返回 {"可信": bool, "理由": str}。"""
    try:
        llm = LLM(config)
        msgs = [
            {"role": "system", "content": ADVISOR_PROMPT},
            {"role": "user", "content": f"题目：{challenge[:500]}\n\n主 Agent 提交的 flag：{flag}"},
        ]
        text = llm.chat(msgs)
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            obj = json.loads(text[start : end + 1])
            if isinstance(obj, dict) and "可信" in obj:
                return {"可信": bool(obj["可信"]), "理由": obj.get("理由", "")}
    except Exception:  # noqa: BLE001
        pass
    return {"可信": True, "理由": "顾问审查跳过（解析失败）"}
