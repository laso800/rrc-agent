# Rapid Response Collective Agent — 交付 / 复现代码库（v0 骨架）

> 本地部署的 CTF / AI 安全 / 信创安全 / 渗透 解题 Agent：WebUI + CLI + 知识库 / 题型卡 / 提示词集 / Playbooks。

本目录是从工作区整理出的「可搬移交付版」骨架（2026-12-26 建立）。
目标：**拷到另一台 Windows 电脑 → 改一处路径 → 能跑。**


## 0. 仓库与模型

- 代码（GitHub，默认分支 `main`）：<https://github.com/laso800/rrc-agent>
- 模型（ModelScope）：<https://www.modelscope.cn/models/laso666/rrc-ctf-agent-lora>
  - 基座 `Qwen/Qwen3-8B`；4 个 LoRA adapter 均为「参考·实验（未达启用标准）」，**暂无最终版**（`final/` 为空）。
- 原 Gitee 私有仓（历史归档）：<https://gitee.com/laso800/ctf_-agent>

---

## 0.1 资料库索引 `catalog/`

`reference/` 全量 5.65 GB 原始资料**未上传**（太大）；`catalog/` 里有它的**目录结构 + 全量文件清单**（`reference_manifest_20261226.tsv.gz`，1.15 MB，131,878 行）和集合说明，见 `catalog/README.md`。实际可用的精选知识库在 `src/assets/`。

## 1. 快速开始（另一台电脑）

前提：Windows 10/11 + Python 3.11；想跑本地模型还需装 Ollama（[下载](https://ollama.com/download/windows)）。

1. 把整个 `RRC-deliverable` 文件夹拷到本机任意位置。
2. 把 `src\.env.example` 复制成 `src\.env`，然后**只改一处路径**：
   - `RUNTIME_DIR=` 改成你本机放运行数据的目录（如 `D:\RRC-runtime`）；
   - 其余一般不用动（模型默认走本地 Ollama `qwen3-8k:latest`）。
   - 想用云端 API：参考 `src\.env.cloud.example`（填 key / base_url / model）。
3. 知识库索引（`knowledge/index.json`、`skills/index.json`）体积大、未入 git；首次检索会自动惰性重建，想手动重建：`cd src && ..\.venv\Scripts\python.exe rebuild_index.py`。
4. 安装依赖（在交付目录根下）：
   ```
   python -m venv .venv
   .venv\Scripts\python -m pip install -r src\requirements.txt
   ```
5. 准备本地模型（可选；不用本地模型可跳过，走云端 API）：
   ```
   ollama pull qwen3:8b
   ollama create qwen3-8k -f scripts\Modelfile.qwen3-8k
   ```
6. 启动 WebUI：
   ```
   cd src
   ..\.venv\Scripts\python.exe -X utf8 webui.py
   ```
   浏览器打开 **http://127.0.0.1:18080**。
7. 也可命令行：`cd src && ..\.venv\Scripts\python.exe -X utf8 main.py --file examples\demo_base64.md`。

> 端口默认 18080（可用 `src\.env` 的 `WEBUI_PORT` 改）。

## 2. 移植时要改的路径（hardcode 清单，v0 待整理）

| 位置 | 值 | 说明 |
|---|---|---|
| `src\.env` 的 `RUNTIME_DIR` | `D:\RRC-runtime` | **必改**：运行数据根目录 |
| `src\.env.local` 的 `RUNTIME_DIR` | 同上 | 仅 WebUI 模式开关（本地预设）用；若不用可忽略 |
| 其他 | — | 源码里仍有历史绝对路径引用，v0 暂不改代码，按需自改（见 `docs\` 待补的移植说明） |

## 3. 目录

```
RRC-deliverable\
├── README.md              ← 本文件（快速开始 / 移植说明）
├── docs\                  ← 给人看的文档（待写：使用手册、提示词说明…）
└── src\                   ← 核心代码 + 资料库（64MB）
    ├── webui.py           ← Web 工作台（单文件，~3400 行）
    ├── main.py            ← CLI
    ├── agent\             ← agent 核心（agent.py / tools.py / llm.py / profiles*.py / type_hints.py / context.py / timebox.py …）
    ├── evidence\          ← 证据链（capture / writeup / …）
    ├── assets\            ← 资料库：knowledge（知识库 + 两大典）、skills、playbooks、type_hints（35 张题型卡）、cases、payloads
    ├── sandbox\  examples\  selftest.py  rebuild_index.py  requirements.txt
    └── .env.example  .env.cloud.example
```

## 4. 当前状态（v0 骨架，2026-12-26）

- ✅ 已清理旧附件 / 旧备份 / 旧日志 / 旧 `docs/`；`OllamaSetup.exe` 已移出（在 `Tool\`）。
- ✅ 已复制干净的 `src\`（去掉本机 `.env`、`__pycache__`）；4 个 LoRA 适配器已发布到 ModelScope（见 §0），本地镜像 `D:\RRC-models`。
- ⏳ 待补：docs 现行文档、tests 集合、scripts（启动/Modelfile 等）、requirements 核对、`RUNTIME_DIR` 可搬移化说明、人读过程报告。
