---
id: ai-weight-stego
title: 模型权重隐写（参数分析 / 邻接矩阵 DFS）
kind: ai
triggers: 模型权重隐写、模型参数分析、邻接矩阵、DFS、简单路径、候选字符表、state_dict、data.pkl、float32、LSB、位模式、异常常数、safetensors、pth、pickle、bitstream、权重矩阵图论
---
# 题型卡 · 模型权重隐写（参数分析 / 邻接矩阵 DFS）

## 1. 识别信号
- 附件为模型文件 `.pth/.pt/.pkl/.safetensors/.onnx/.h5`，多为 `torch.save` zip（`archive/data.pkl`、`data/0..N`）。
- 提示脚本（`hint.py`）给候选字符表 `flagset`、`len(flag)==L`、前缀提示；无「输入图→阈值/预算」。
- 权重矩阵 `N×N`（N=字符集大小）且取值 0/1 → 邻接矩阵；或异常常数/重复值/LSB/位模式藏 bitstream。
- 邻类：ai-07 恶意 pickle（加载执行）；ai-01 白盒对抗（阈值+预算）；ai-03 梯度反演；纯 misc 隐写先排除。

## 2. 先读源码/题面，取本题参数
先 `list_dir`+`read_file` 读题面/脚本/模型定义，逐项抄参数：
- 候选字符表 `<cs>` 与顺序（长度 N）：原样抄，它是字符表不是 flag。
- 长度 L：`len(flag)==L` 含不含前缀/花括号，决定 DFS 深度。
- 起点/终点：按 flag 格式与字符表换算（`{` 后首字符、`}` 下标；表无 `{}` 按题面换算）。
- 矩阵位置/形状/dtype：`data/N` 字节数（float32 元素=字节/4，N×N 占 `4*N*N`），与源码层核对。
- 邻接方向（`A[i][j]==1` 是 i→j 还是无向，必要时转置）、路径约束（简单/唯一/最短/字典序）。
- 位模式参数：位（符号/指数/尾数/LSB）、展平顺序、起始偏移、位序；提交是否补前缀。

## 3. 解题链条（可复用）
1. 判格式：`is_zipfile(p)`+`namelist()` 看布局；`.pth` 可能是 zip/legacy pickle。
2. 读提示脚本：抄 `<cs>`、`L`、前缀、起终点线索；字符表 ≠ flag。
3. 解权重：`torch.load(p, map_location="cpu", weights_only=True)`；或 `ZipFile(p).read("archive/data/<i>")`；`pickletools.dis` 解析。
4. 数值普查：各 tensor 的 key/shape/dtype/唯一值数；找 `N×N` 取值 `{0,1}` 的矩阵；没有转备选。
5. 建矩阵：`A = np.frombuffer(raw, "<f4").reshape(N,N)`（raw=归档 `data/i` 字节），`A>0.5`；`A[i][j]==1` 即字符 i→j 有边。
6. DFS 简单路径：visited 回溯，长度 L 落在终点，记所有候选；可剪枝（剩余长度/可达性/度数）。
7. 校验：长度、字符集、前缀/花括号、错误 flag 提示；多解按题面筛（唯一/最短/字典序），按协议提交。
8. 走不通转备选（位模式/异常常数/排序映射），别死磕错矩阵。

```python
cs = "<候选字符表>"; N, L = len(cs), <目标长度>
A = np.frombuffer(raw, "<f4").reshape(N, N)  # raw=归档 data/i 字节; A[i][j]=1 即 i→j
st, en = <起点>, <终点>; sols = []
def dfs(u, path, seen):
    if len(path) == L:
        if u == en: sols.append("".join(cs[i] for i in path))
        return
    for v in np.flatnonzero(A[u]):  # 只看邻点
        if v not in seen:
            seen.add(v); dfs(v, path + [int(v)], seen); seen.remove(v)
dfs(st, [st], {st}); print(sols[:20])  # 拼前缀/校验后提交
```

**备选方向**
- 位模式/LSB：`struct.unpack("<I", struct.pack("<f", float(x)))[0]` 取符号/指数/尾数/LSB，8 bit 组字节；爆破偏移 0–7、位序、固定间隔。
- 异常常数/排序映射：`np.unique(arr, return_counts=True)` 找高频值（ASCII/索引）；按权重排序映射字符表；bitstream 搜 `flag{...}`、`PK`、PNG 头。

## 4. 复用边界（相似题怎么套）
- 可复用：读脚本取 cs/L→解包→找 N×N 的 0/1 矩阵→DFS 简单路径→映射校验；及 zip/`pickletools.dis`/位模式骨架。
- 必须重读：字符表与顺序、L、起终点、矩阵在哪个 `data/N`、邻接方向、路径约束、前缀、dtype、展平顺序。
- 变体：bitstream/LSB 权重→位模式、异常常数、排序映射；字符表无 `{}`→起终点按题面换算；无向/多解→去重按题面筛，图大→剪枝/迭代加深；safetensors/onnx→对应 API；恶意模型→ai-07；梯度→ai-03。

## 5. 常见坑
- 归档 `data/N` 是 raw float32 字节，别对它 `ZipFile`（`BadZipFile`）。
- 字符表 ≠ flag；表中常含 `{}` 等符号。
- `pickle.loads(data.pkl)` 缺自定义类→`pickletools.dis` 或按 numpy 读 `data/N`。
- `torch.load` 默认随版本变化，不可信模型用 `weights_only=True`/隔离环境。
- dtype 非 float32 别按字节/4 推元素数；state_dict key 顺序与 `data/N` 顺序可能不同，都试。
- 0/1 矩阵可能不在 `data/0`，也可能在 bias/下一层：按元素数与层结构核对。
- DFS 的 `seen` 记得回溯；长度含不含前缀与 L 对齐；递归深改迭代/显式栈。
- 路径含单引号/空格用双引号包；二进制用 Python 读；核对错误 flag 提示。

## 6. 检索关键词（本仓库）
- `search_skill("模型权重隐写 邻接矩阵 DFS 简单路径")`、`search_skill("state_dict float32 LSB 位模式")`、`search_knowledge("模型权重隐写 邻接矩阵")`
- 知识库：模型权重隐写、邻接矩阵 DFS、float32 LSB、state_dict、data.pkl、hint.py
- playbook `ai/02-model-supply-chain`；知识「AI-模型权重隐写-权重图论与参数分析」；技能「模型权重隐写」
