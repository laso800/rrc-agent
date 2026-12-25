"""证据与合规工具包（海河工匠杯 2026 决赛）。

- capture：截图取证（全屏/区域）+ index.json
- snapshot：审计快照导出（会话历史/工具轨迹/文件树/截图 → zip + manifest）
- poc：信创赛道 POC docx 生成（AI 披露、复现步骤、截图、20MB 上限）
"""
from . import capture  # noqa: F401
from . import poc  # noqa: F401
from . import snapshot  # noqa: F401

__all__ = ["capture", "snapshot", "poc"]
__version__ = "0.1.0"
