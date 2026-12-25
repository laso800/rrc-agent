"""任务树状态：记录解题进度，防止长会话上下文丢失。

设计参照 PentestGPT 的 PTT（Pentesting Task Tree）——用结构化状态记录
「测过什么、成功什么、还剩什么」。即使对话历史很长被截断，LLM 也能
从这份精简的状态摘要里恢复上下文，不"失忆"。

Phase 2 升级为「结论黑板」：
  findings —— 模型 note 写的发现（参考级，可能含废话）
  facts    —— 程序自动提取的「已验证事实/结论」（如 flag、黑名单、成功路径）
  excluded —— 「禁止清单」：已证伪/被拦截的方向，跨会话禁止重复
  tried    —— 已尝试的动作（含结果摘要，不再是裸命令签名）
  todo     —— 下一步建议

关键区别：旧版跨会话记忆只存「动作/命令签名」，重跑时拿到的是一堆无效
信息、只能从零重试。新版把「结论」与「禁止清单」单独沉淀，重跑时直接
跳过已证伪方向，从「下一步」继续。
"""
import hashlib
import json
import os


def challenge_fingerprint(text: str) -> str:
    """题目指纹：跨会话状态持久化的文件名（学 CHYing ProgressCompiler 的跨 session 记忆）。"""
    return hashlib.md5((text or "").encode("utf-8", "ignore")).hexdigest()[:12]


class TaskState:
    def __init__(self):
        self.goal = ""        # 目标（题目简述）
        self.findings = []    # 模型 note 写的发现（参考级）
        self.facts = []       # 程序自动提取的已验证事实/结论（高价值）
        self.excluded = []    # 禁止清单：已证伪/被拦截的方向
        self.tried = []       # 已尝试的动作（含结果摘要）
        self.todo = []        # 待办/下一步

    def add_finding(self, text):
        text = (text or "").strip()
        if text and text not in self.findings:
            self.findings.append(text)

    def add_fact(self, text):
        text = (text or "").strip()
        if text and text not in self.facts:
            self.facts.append(text)

    def add_excluded(self, text):
        text = (text or "").strip()
        if text and text not in self.excluded:
            self.excluded.append(text)

    def add_tried(self, text):
        text = (text or "").strip()
        if text and text not in self.tried:
            self.tried.append(text)

    def set_todo(self, text):
        text = (text or "").strip()
        if text and text not in self.todo:
            self.todo.append(text)

    def summary(self, max_each: int = 6) -> str:
        """生成精简的状态摘要，注入给 LLM 作为「当前进度」。

        结论（facts）与禁止清单（excluded）优先——这是跨会话恢复的关键；
        动作记录（tried）放最后且只取末尾几条，避免淹没结论。
        """
        lines = [
            "目标：" + (self.goal or "（未明确）"),
            "已验证结论：" + ("；".join(self.facts[-max_each:]) or "（暂无）"),
            "禁止重复（已证伪）：" + ("；".join(self.excluded[-max_each:]) or "（暂无）"),
            "下一步：" + ("；".join(self.todo[-max_each:]) or "（暂无）"),
            "已尝试（末尾几条）：" + ("；".join(self.tried[-max_each:]) or "（暂无）"),
        ]
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "goal": self.goal,
            "findings": self.findings,
            "facts": self.facts,
            "excluded": self.excluded,
            "tried": self.tried,
            "todo": self.todo,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "TaskState":
        s = cls()
        s.goal = d.get("goal", "")
        s.findings = d.get("findings", [])
        s.facts = d.get("facts", [])
        s.excluded = d.get("excluded", [])
        s.tried = d.get("tried", [])
        s.todo = d.get("todo", [])
        return s

    def save(self, path: str):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str) -> "TaskState":
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return cls.from_dict(json.load(f))
        return cls()
