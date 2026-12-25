"""配置加载：API Key、模型、base_url。

设计参照：PentestGPT 的 registry.py —— 把「模型/供应商」做成单一配置入口，
后续切换 DeepSeek / Qwen / Kimi / 本地 Ollama 只需改配置，不动业务代码。
"""
import os
from dataclasses import dataclass


def _env_int(name: str, default: int) -> int:
    """读整数环境变量：空值/非法值一律回退默认（防 .env 被清空后 int('') 崩溃）。"""
    try:
        v = os.getenv(name, "")
        return int(v) if str(v).strip() else default
    except (TypeError, ValueError):
        return default


@dataclass
class Config:
    api_key: str
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-chat"
    max_steps: int = 50
    temperature: float = 0.2
    cmd_timeout: int = 180
    llm_timeout: int = 120
    max_output_chars: int = 4000
    max_tokens: int = 2000  # 单次 LLM 输出上限，防模型一次吐多段 JSON（多步预演）拖慢解题
    log_dir: str = "logs"
    flag_file: str = "flags.txt"
    profile: str = "ctf"  # 赛制：ctf / awd / ir
    advisor: bool = False  # 顾问审查开关（默认关，省 token）
    stall_limit: int = 3  # 停损阈值：同一动作重复达到该次数后强制换方向（学 CHYing ABANDON）
    flag_submit_url: str = ""  # flag 提交接口 URL（空=只写本地 flags.txt）
    flag_mode: str = "auto"  # flag 自动兜底：auto=提交并中断 / record=记录但不中断(长线多flag) / off=不自动提交
    runtime_dir: str = ""  # 运行数据根目录（空=旧模式，写 src/ 下）
    runtime_contest: str = ""  # 当前比赛名（RUNTIME_DIR 下的子目录）
    safety_guard: bool = True  # 危险动作阀门（只拦灾难性命令；LLM_SAFETY_GUARD=0 关闭）
    task_timeout: int = 600  # T6 时间盒：单题 wall-clock 上限秒数（0=不限时；TASK_TIMEOUT_S）
    max_attempts: int = 3  # T6 时间盒：同题最大尝试次数（含首次；MAX_ATTEMPTS）

    @classmethod
    def from_env(cls) -> "Config":
        # 先尝试从 .env 文件加载（可选依赖，未安装则跳过）。
        # 关键：override=True + 显式 .env 绝对路径。
        # 原因：webui.py 是长期驻留进程，load_dotenv 默认 override=False，
        # 首次加载会把旧值写进 os.environ，之后改 .env 因环境变量已存在而被忽略，
        # 导致 MAX_STEPS 等配置改后不刷新（曾出现「改 20 轮仍 15 轮停」的 Bug）。
        try:
            from dotenv import load_dotenv
            _env_path = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"
            )
            load_dotenv(_env_path, override=True)
        except ImportError:
            pass

        api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY") or ""
        if not api_key:
            raise RuntimeError(
                "未找到 API Key。请设置环境变量 DEEPSEEK_API_KEY，"
                "或把 src/.env.example 复制为 src/.env 并填入 Key。"
            )

        return cls(
            api_key=api_key,
            base_url=os.getenv("LLM_BASE_URL", "https://api.deepseek.com"),
            model=os.getenv("LLM_MODEL", "deepseek-chat"),
            max_steps=_env_int("MAX_STEPS", 50),
            max_tokens=_env_int("MAX_TOKENS", 2000),
            profile=os.getenv("AGENT_PROFILE", "ctf"),
            advisor=os.getenv("ADVISOR", "").lower() in ("1", "true", "yes"),
            stall_limit=_env_int("STALL_LIMIT", 3),
            task_timeout=_env_int("TASK_TIMEOUT_S", 600),
            max_attempts=_env_int("MAX_ATTEMPTS", 3),
            flag_submit_url=os.getenv("FLAG_SUBMIT_URL", ""),
            flag_mode=os.getenv("FLAG_MODE", "auto"),
            runtime_dir=os.getenv("RUNTIME_DIR", ""),
            runtime_contest=os.getenv("RUNTIME_CONTEST", ""),
            safety_guard=os.getenv("LLM_SAFETY_GUARD", "1").strip().lower()
            not in ("0", "false", "no", "off"),
        )
