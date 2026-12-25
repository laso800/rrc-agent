# AI 模型供应链 / 权重隐写

## 适用特征

- 题目给 `.pth`、`.pt`、`.safetensors`、`.onnx`、`.h5`、HuggingFace 目录、`config.json`。
- 可能要求：找隐藏 flag、检查恶意 pickle、分析权重异常、绕过模型加载。
- 也可能是一个「模型文件本身是恶意」的安全题。

## 前置检查

1. 先看文件类型/大小：`file`、`7z l`、`unzip -l`、`python -c "import zipfile..."`。
2. **不要直接 `torch.load` 不可信文件**；先静态扫描。
3. 在 Docker 沙箱/隔离目录操作；不要宿主机直跑未知模型。
4. 确认题目是否允许执行模型代码。

### 依赖（可选安装到 venv）

```bat
:: 只装 CPU 版 torch，避免大包
.venv\Scripts\python.exe -m pip install torch --index-url https://download.pytorch.org/whl/cpu
:: 模型扫描器（可选）
.venv\Scripts\python.exe -m pip install modelscan fickling
```

## 静态扫描

```bat
:: 在项目 venv 中（如已安装）
.venv\Scripts\modelscan.exe -p "challenge\model.pth"
.venv\Scripts\fickling.exe --check-safety -p "challenge\model.pth"
```

如果命令不在 PATH，用完整路径 `.venv\Scripts\modelscan.exe`。`fickling --trace file.pkl` 可看执行轨迹。

如果扫描器没装，先用 Python 标准库看 zip/pickle：

```python
import zipfile
import pickletools
import io

path = r"challenge\model.pth"

# .pth 通常是 zip
if zipfile.is_zipfile(path):
    with zipfile.ZipFile(path) as z:
        print(z.namelist()[:20])
        # 找 data.pkl
        for n in z.namelist():
            if n.endswith("data.pkl"):
                data = z.read(n)
                print("pickle size", len(data))
                pickletools.dis(io.BytesIO(data))
```

关注 opcode：`GLOBAL`、`REDUCE`、`BUILD`、`INST`、`OBJ`，以及 `os.system`、`subprocess`、`eval`、`exec`。

## 安全加载权重

```python
import torch

# 只加载 tensor，不执行任意 pickle（PyTorch 2.6+ 默认 weights_only=True）
state = torch.load(r"challenge\model.pth", map_location="cpu", weights_only=True)
print(type(state), len(state))
for k, v in list(state.items())[:5]:
    print(k, getattr(v, "shape", None), getattr(v, "dtype", None))
```

如果版本不支持 `weights_only`，先在沙箱里加载，或只用 numpy/zip 解析。

## 权重隐写：异常常数

```python
import numpy as np
import torch

state = torch.load(r"challenge\model.pth", map_location="cpu", weights_only=True)

# 统计每个 tensor 里出现次数异常多的值
for k, v in state.items():
    if not hasattr(v, "detach"):
        continue
    arr = v.detach().cpu().numpy()
    vals, counts = np.unique(arr, return_counts=True)
    idx = counts.argsort()[-3:][::-1]
    for i in idx:
        if counts[i] > 10:
            print(k, arr.shape, vals[i], counts[i])
```

## 权重隐写：float32 位/ LSB

```python
import numpy as np
import struct

def float_bits(x):
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]

# 把所有参数展平，取 LSB 组 bit
bits = []
for k, v in state.items():
    if not hasattr(v, "detach"):
        continue
    arr = v.detach().cpu().numpy().astype(np.float32).ravel()
    for x in arr:
        bits.append(float_bits(x) & 1)

# 按 8 bit 组装字节
out = bytearray()
for i in range(0, len(bits) - 7, 8):
    byte = 0
    for b in bits[i:i+8]:
        byte = (byte << 1) | int(b)
    out.append(byte)

print(out[:64])
print(out[:200].decode("latin1", "ignore"))
```

若没看到 flag：
- 试不同起始偏移（0-7）、位序（MSB/LSB）、字节序（大端/小端）。
- 试指数/尾数位、符号位、相邻差值、固定间隔。
- 试按参数名排序/原始顺序展平。

## 模型配置/供应链

- 检查 `config.json` 是否引用外部仓库、自定义代码、`trust_remote_code`。
- 检查 `tokenizer_config.json`、`*.py`、`requirements.txt`。
- 关注 HuggingFace Transformers `config.json` RCE、Datasets pickle 反序列化。
- 参考：`src/assets/knowledge/raw/ai/`（AI CVE）。

## 预期输出

- 扫描器报告 unsafe opcode/恶意代码。
- 权重里提取出 flag、压缩包头（PK）、图片头（PNG/JPEG）或可读字符串。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 扫描器报 `os.system`/`REDUCE` | 沙箱分析，不要宿主机加载 |
| 权重有异常常数 | 提取该值附近/按位分析 |
| LSB bitstream 乱码 | 换偏移/位序/展平顺序 |
| `config.json` 引用外部 | 检查是否可 RCE/SSRF |
| 加载报错 | 版本/依赖/自定义类；用 zip/pickle 静态看 |

## 常见坑

- `.pth` 可能是 zip，也可能是 legacy pickle；先判断。
- `torch.load` 默认行为随版本变化；不要假设安全。
- float32 的 LSB 可能被量化/压缩破坏；先看原始 dtype。
- safetensors 不含 pickle，但仍可能藏 bitstream。
- 不要在宿主机执行未知模型代码。

## 参考

- `reference/AI-Security/modelscan/`、`fickling/`
- `reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（模型权重隐写）
- `src/assets/skills/ai/SKILL.md`
