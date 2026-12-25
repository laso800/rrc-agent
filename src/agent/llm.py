"""LLM 调用封装：OpenAI 兼容接口。

DeepSeek / Qwen / Kimi / 本地 Ollama 都走 OpenAI 兼容协议，
切换供应商只需改 base_url + model，业务代码零改动。
"""
import os

from openai import OpenAI

from .config import Config


class LLM:
    def __init__(self, config: Config):
        self.client = OpenAI(api_key=config.api_key, base_url=config.base_url)
        self.base_url = config.base_url
        self.model = config.model
        self.temperature = config.temperature
        self.timeout = config.llm_timeout
        self.max_tokens = config.max_tokens

    def chat(self, messages, temperature=None) -> str:
        import time

        last_err = None
        use_json = True  # 首选 json_object（输出稳定）；一旦空响应立即降级普通文本，不再回头试
        for attempt in range(5):
            try:
                kw = {"response_format": {"type": "json_object"}} if use_json else {}
                # I03：本地 Ollama 走 /v1 时用 reasoning_effort=none 关闭 qwen3 思维链（零下载离线路线）
                # 仅本地 Ollama 才加 reasoning_effort=none；云端 API 不认这个字段，设了反而可能 400。
                _local_llm = any(h in (self.base_url or "") for h in ("127.0.0.1", "localhost", "11434"))
                if _local_llm and os.getenv("LLM_NO_THINK", "").strip().lower() in ("1", "true", "yes", "on"):
                    kw["extra_body"] = {"reasoning_effort": "none"}
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=self.temperature if temperature is None else temperature,
                    timeout=self.timeout,
                    max_tokens=self.max_tokens,
                    **kw,
                )
                content = resp.choices[0].message.content or ""
                if content.strip():
                    return content
                # 空/纯空白响应：DeepSeek json_object 模式偶发——当模型输出无法被识别为 JSON 时，
                # API 会把非 JSON 内容替换成空格（finish_reason 仍可能是 stop）。官方已知问题。
                # 降级：后续全部用普通文本模式（普通模式不替换，parser 有 DSML 兜底能解析非 JSON）。
                last_err = "空响应（json_object 模式偶发）" if use_json else "空响应（普通文本模式也空）"
                use_json = False
                time.sleep(2 * (attempt + 1))
                continue
            except Exception as e:  # noqa: BLE001
                last_err = e
                # 余额不足/Key 无效类错误重试无意义，直接放弃
                if any(k in str(e) for k in ("402", "401", "Insufficient", "Invalid API key", "Authentication")):
                    break
                # response_format 不被支持（旧模型/代理）时，降级为普通文本
                if "response_format" in str(e) or "json_object" in str(e):
                    use_json = False
                time.sleep(2 * (attempt + 1))
        return f"[LLM 调用失败] {last_err}"
