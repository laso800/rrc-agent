"""故障排查工具库：系统/网络诊断。

偏「运维侧」——服务起不来、网络不通、日志报错，对口《网络与信息安全管理员》
三级标准的「故障排查」考点。与 ir.py（安全侧取证）互补。

仅用于授权的安全教学与竞赛环境。
"""
import re
import socket
import subprocess


# ---------------------------------------------------------------------------
# 日志错误提取
# ---------------------------------------------------------------------------
_ERROR_PATTERNS = [
    r"error", r"fail(ed|ure)?", r"exception", r"fatal", r"critical",
    r"timeout", r"denied", r"refused", r"not\s+found", r"unable",
]
_ERROR_RE = re.compile("|".join(_ERROR_PATTERNS), re.IGNORECASE)


def extract_log_errors(text: str) -> list:
    """从日志文本提取含错误/异常关键词的行。"""
    lines = []
    for line in (text or "").splitlines():
        if _ERROR_RE.search(line):
            lines.append(line.strip())
    return lines


# ---------------------------------------------------------------------------
# 网络连通性诊断
# ---------------------------------------------------------------------------
def ping_host(host: str, count: int = 2, timeout: int = 3) -> str:
    """ping 主机，返回结果摘要（Windows ping）。"""
    try:
        r = subprocess.run(
            ["ping", "-n", str(count), "-w", str(timeout * 1000), host],
            capture_output=True, text=True, timeout=timeout * count + 5,
            encoding="utf-8", errors="replace",
        )
        return (r.stdout or r.stderr)[:1000]
    except Exception as e:  # noqa: BLE001
        return f"[ping 出错] {e}"


def check_port(host: str, port: int, timeout: float = 2.0) -> bool:
    """检查单个端口是否开放（TCP 连接测试）。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        return s.connect_ex((host, port)) == 0
    finally:
        s.close()


def check_common_ports(host: str = "127.0.0.1", ports=None) -> dict:
    """检查端口是否开放，返回 {端口: 是否开放}。默认常见服务端口。"""
    if ports is None:
        ports = [22, 80, 443, 3306, 3389, 8080, 8000]
    return {p: check_port(host, p) for p in ports}


# ---------------------------------------------------------------------------
# 服务状态检查（Windows）
# ---------------------------------------------------------------------------
def check_windows_service(name: str) -> str:
    """查询 Windows 服务状态（sc query）。"""
    try:
        r = subprocess.run(
            ["sc", "query", name], capture_output=True, text=True, timeout=10,
            encoding="utf-8", errors="replace",
        )
        out = r.stdout or r.stderr or ""
        if "RUNNING" in out:
            return f"服务 {name}：运行中"
        if "STOPPED" in out:
            return f"服务 {name}：已停止"
        return (out[:300] or f"服务 {name}：未找到")
    except Exception as e:  # noqa: BLE001
        return f"[查询出错] {e}"
