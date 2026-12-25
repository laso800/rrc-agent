# AI 模型权重隐写：模型参数分析、权重矩阵图论与邻接矩阵 DFS

## 适用场景

题目附件是 `.pkl` / `.pth` / `.pt` / `.safetensors` / `.onnx` 模型文件，或 `torch.save` 产出的 zip 包（`archive/data.pkl`、`archive/data/0..N`、`archive/version`），并常伴随 `hint.py`（给候选字符表、flag 长度断言）、`run.py` 等文件。常见于 AI 安全赛的「模型权重隐写 / 模型参数分析」题型。

> 通用原则：长度、字符表、矩阵形状、文件布局都以本题 `hint.py`/`run.py`/模型定义为准，下面用 `N`、`L` 等符号表示，**不要照搬任何固定常量**。

## 快速判定

1. 用 `read_file` 读 `hint.py` / `run.py`：找 `assert len(flag)==L` 之类的长度断言与 `flagset = ...` 候选字符表（字符集里通常包含 `{`、`}` 等符号）。
2. 看 `archive/data/N` 大小：若某个数组元素个数 = 字符集长度 `N` 的平方（字节数 = `4*N*N`，float32），且数值只有 0/1 → 很可能是**邻接矩阵**。
3. `pickle.loads(data.pkl)` 报找不到自定义类时不要硬刚：直接按 zip 的 `archive/data/N` 原始 float32 读（`numpy.frombuffer(raw, dtype='<f4')`）即可。

## 解法（邻接矩阵 + DFS）

1. 候选字符表 `cs` 从 `hint.py` 的字符串里原样取出（保持顺序、长度 `N`）；注意它是候选字符表，不是 flag 本身。
2. `A = np.frombuffer(raw, dtype='<f4').reshape(N, N)`；阈值化 `A > 0.5` 得到 0/1 邻接矩阵，`A[i][j]==1` 表示字符 i→j 有边。
3. 起点/终点由 flag 格式与题面确定：常见是前缀 `{` 后的首字符与结尾 `}` 对应的下标（`cs.index('{')+1`、`cs.index('}')`，若字符表包含前缀）；路径长度 `L` 由 `len(flag)` 断言换算（含/不含前缀取决于起点怎么选）。
4. 递归 DFS（visited 回溯）+ 剪枝：找从起点到终点的简单路径；每条路径按字符表映射回字符串，即候选 flag；再按题面要求的前缀/格式提交。
5. 若无向图/多条路径，验证答案唯一或最短；提交前核对长度、字符集与题目给出的「错误 flag」提示。

## 其他权重隐写方向（备选）

- LSB / float 位模式取 bit（符号位、指数尾数、LSB），按参数展平顺序或固定间隔重组 bitstream 找 flag/压缩包/图片头。
- 异常常数、重复值、高频值、初始化为固定值的行/列。
- 权重统计 ↔ 字符编码（如按权重排序映射到字符）。

## 工具与命令

- numpy（必有）、zipfile、pickletools、struct；torch 可选（CPU，`weights_only=True`）。
- 读取：`zipfile.ZipFile(p).read('archive/data/0')`；不要用 cmd `type` 反复读二进制（乱码/无意义）。
- 先 `os.path.getsize` 看大小，再按 `dtype='<f4'` 反推元素个数与矩阵形状；`data/1...` 可能是 bias / 下一层权重，结合源码里的模型结构判断是否参与。

## 相关

- 关键词：模型权重隐写、模型参数分析、邻接矩阵 DFS、权重矩阵图论、state_dict、data.pkl、hint.py、float32。
