---
id: ai-model-supply-chain
title: 模型供应链（pickle/pth 反序列化与文件取证）
kind: ai
triggers: 模型供应链、pickle、pth、ckpt、反序列化、恶意模型、modelscan、fickling、opcode、GLOBAL、REDUCE、__reduce__、os.system、config.json、trust_remote_code、HuggingFace checkpoint、Keras Lambda、ONNX、safetensors、文件取证
---
# 题型卡 · 模型供应链（pickle/pth 反序列化与文件取证）

## 1. 识别信号
- 附件为模型/序列化文件：`.pkl`/`.pickle`/`.bin`/`.pt`/`.pth`/`.ckpt`/`.joblib`/`.h5`，或 HF 目录（`config.json`、`*.py`、`requirements.txt`）、ONNX/Keras。
- 题面问：能否直接加载？找恶意代码/opcode/隐藏数据/flag；加载触发什么；`config.json` 引用了什么外部仓库/代码。
- 邻类：ai-02 权重隐写（数值藏 flag，文件不恶意）；ai-03 梯度反演；ai-08 网络服务；一般 misc 反序列化。

## 2. 先读源码/题面，取本题参数
先 `list_dir`+`read_file` 读题面与加载脚本，不急着执行。
- 文件格式：`is_zipfile`、magic；`.pth` 可能 zip 或 legacy pickle；safetensors 是 JSON 头+张量。
- 加载入口/版本：`torch.load`/`pickle.load`/`from_pretrained(trust_remote_code=?)` 及 `requirements.txt`。
- 目标：flag/隐藏文件、恶意 opcode/命令、RCE、外部配置引用；输出/回连地址。
- 可疑符号：`GLOBAL`/`INST`/`REDUCE`/`BUILD`；`os.system`/`subprocess`/`eval`/`exec`/`runpy`/`pty.spawn`；`__reduce__`。
- 隔离环境：能否执行、有无沙箱、联网、命令写哪或回连哪。
- 元数据：`ZipInfo` 时间戳、注释、额外文件、`config.json` 非标字段。

## 3. 解题链条（可复用）
1. 判格式：`is_zipfile(<文件>)`→`ZipFile(...).namelist()` 看条目（`archive/data.pkl`、`archive/data/0..N`、`version`、`config.json`、`*.py`）；否则按 legacy pickle 看头字节。
2. 静态扫描（不执行）：`modelscan`/`fickling --check-safety`/`picklescan`，或 `pickletools.dis`/`genops` 看 `GLOBAL`/`INST`/`REDUCE`/`BUILD` 与可疑 callable；也可 `agent.ai_security.scan_model_file`（只读不执行）。
3. 读配置/源码：`config.json` 的 `auto_map`/外部仓库、`*.py`/安装脚本是否可疑；`trust_remote_code`；Keras 的 `Lambda`/自定义对象。
4. 提取载荷/隐藏数据：`__reduce__` 的 `(callable, args)` 读命令串/URL/路径/flag；也看非权重条目、`data.pkl` 字符串、`config.json` 额外字段、附加尾、注释、时间戳。
5. 动态验证（仅隔离沙箱、无网络凭据、只读挂载）：安全加载用 `torch.load(..., map_location="cpu", weights_only=True)`；只验证安全性时不执行完整链。
6. 构造恶意 pickle：`class X: def __reduce__(self): return (os.system, ("<命令>",))` 后 `pickle.dump`；或 `fickling --inject "<命令>" <原配置.pkl> > <输出.pkl>`；需 dict 类型就用 dict 子类。
7. 取证与提交：记 opcode/行号、可执行符号、配置引用、sha256；动态看命令执行/写文件/回连；从命令参数、回连内容、附加文件、配置找 flag。

## 4. 复用边界（相似题怎么套）
- 可复用：判格式/列归档→静态 opcode 扫描→配置/源码检查→提取载荷与隐藏数据→隔离环境验证→取证提交。
- 必须重读：加载入口与库版本、zip 或 legacy pickle、恶意命令/flag 位置、输出协议、执行环境与回连地址。
- 不适用/翻车：ai-02 权重隐写、ai-03 梯度反演、ai-08 服务端 pickle 加载接口；Keras Lambda/ONNX 自定义算子/safetensors 外部引用→按加载链逐层看；纯防御题→加固（safetensors/GGUF、静态扫描、sha256、`trust_remote_code=False`、沙箱、最小权限）；无扫描器→`pickletools`/`zipfile` 足够。

## 5. 常见坑
- `.pth` 或 zip 或 legacy pickle；safetensors 无 pickle 但也能藏数据。
- `torch.load` 默认随版本变，不可信文件不宿主机直载。
- `archive/data/N` 是 raw tensor 字节，对其 `ZipFile` 会 `BadZipFile`。
- `pickle.loads(data.pkl)` 找不到自定义类：用 `pickletools`/`genops`，或自定义 `Unpickler.find_class` 返回桩类。
- 不用 `cmd type` 读二进制；Python 读字节再 `pickletools`。
- 恶意命令可能编码/拼接/分片：看完整 opcode 与参数，必要时 base64/hex 解码。
- `fickling --inject` 改写字节码：备份原文件、输出另存。
- 依赖版本不对：按 `requirements.txt`，别死磕。
- 静态扫描不报≠安全（新 gadget/自定义类）；动态只在隔离环境。

## 6. 检索关键词（本仓库）
- `search_skill("模型供应链 pickle 反序列化 weights_only __reduce__")`
- `search_knowledge("模型供应链 投毒 pickle 反序列化")`、`search_knowledge("Huggingface checkpoint 反序列化")`
- playbook `ai/02-model-supply-chain`；知识「AI-模型供应链与投毒防护」、CVE-2024-3568、`keras-model-deserialization-rce-and-gadget-hunting`；工具 `ai_security.py::scan_model_file`、`modelscan`/`fickling`/`pickletools`/`zipfile`
