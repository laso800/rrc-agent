"""流量分析工具：封装 tshark + 纯 Python 降级。

设计参照 AWD-H1M-PRO 的「流量监控 / 全文检索」模块。优先用 tshark（如已安装），
否则降级为纯 Python 从抓包文本提取可疑 payload（复用 ir 的异常检测 + IOC）。

仅用于授权的攻防演练与安全教学。
"""
import shutil
import subprocess

from .ir import detect_log_anomalies, extract_iocs


def tshark_available() -> bool:
    """检测 tshark 是否可用。"""
    return shutil.which("tshark") is not None


def analyze_pcap(pcap_path: str, display_filter: str = "http", max_chars: int = 4000) -> str:
    """用 tshark 分析 pcap，提取指定过滤器下的关键字段。

    tshark 不可用时返回提示（可改用 extract_suspicious_from_text 分析抓包文本）。
    """
    if not tshark_available():
        return "[tshark 不可用] 请安装 tshark，或改用 extract_suspicious_from_text 分析抓包文本。"
    try:
        r = subprocess.run(
            ["tshark", "-r", pcap_path, "-Y", display_filter,
             "-T", "fields", "-e", "ip.src", "-e", "ip.dst",
             "-e", "http.request.uri", "-e", "http.host"],
            capture_output=True, text=True, timeout=60,
            encoding="utf-8", errors="replace",
        )
        out = (r.stdout or "").strip()
        return (out or "（无匹配记录）")[:max_chars]
    except Exception as e:  # noqa: BLE001
        return f"[tshark 执行出错] {e}"


def extract_suspicious_from_text(text: str) -> dict:
    """纯 Python：从抓包/流量文本提取可疑特征（异常 + IOC）。"""
    return {
        "anomalies": detect_log_anomalies(text),
        "iocs": extract_iocs(text),
    }
