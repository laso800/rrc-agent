---
id: ai-whitebox-adversarial
title: 白盒对抗样本（图像分类器 / 稀疏扰动）
kind: ai
triggers: 对抗样本、白盒攻击、置信度阈值、扰动预算、稀疏扰动、L0、L∞、PGD、FGSM、目标类、softmax、argmax、top-k 支撑集、base64、uint8 量化
---
# 题型卡 · 白盒对抗样本（图像分类器 / 稀疏扰动）

## 1. 识别信号
- 权重（`.pt/.pth/.onnx`）+ 输入图 + 校验脚本；脚本含 `softmax/logits/argmax`、置信度、像素/扰动预算。
- 题面限预算（≤K、L∞≤ε、L2≤δ），要求置信度 ≥τ 判为目标类 t，交图（文件/base64/TCP）。
- 判型：出现「输入图→前向→概率阈值+改动预算」即本卡，别因 `.pth` 先搜「模型权重隐写」。
- 邻类：权重隐写（ai-02）、梯度/输出反演（ai-03）、供应链（ai-07）；黑盒仅查询→迁移/差分，不用 autograd。

## 2. 先读源码/题面，取本题参数
先 `list_dir`+`read_file` 校验脚本，逐项从本题取：
- 结构/类别数：按脚本的类与层建网；`torch.load` 多为 state_dict，需 `load_state_dict`。
- 输入/预处理：尺寸、通道、RGB/BGR、NCHW、resize/crop、mean/std 照抄。
- 目标/判定：logits 还是 softmax、目标类 t、阈值 τ 方向、是否保持真实类。
- 预算：K 按像素还是通道元素、uint8 还是浮点；ε、δ、是否限单通道。
- 输出/提交：是否 8-bit PNG；文件/base64/raw TCP（banner、换行、长度前缀），不臆造 `/predict`；步数/lr/种子按时间盒调。

## 3. 解题链条（可复用）
1. 正常前向记原图预测、p_t、diff=0 基线。
2. 建网→`load_state_dict(torch.load(w,map_location="cpu"))`→`eval()`，参数 `requires_grad_(False)`，x0 同款预处理。
3. 目标：最小化 `CE(logits,t)` 或最大化间隔 `logit_t-max_{i≠t}logit_i`；阈值加 `max(0,τ-softmax_t)`。
4. 梯度：`xg=x0.clone().requires_grad_(True)`；`g=autograd.grad(CE(model(xg),tgt),xg)[0].detach()`。
5. 支撑 top-K：`grad0=|g|`；`fgsm-diff`=走 1–N 步 `clamp(x-α·sign(g),0,1)` 后的 `|x-x0|`；`pot0=max(g*x0,-g*(1-x0))`。
6. 固定支撑：仅选中位置建 `delta(requires_grad=True)`，`(x0+mask*delta).clamp(0,1)` 经同款归一化，Adam 优化。
7. 量化复验：`xq=np.clip(np.round(x*255),0,255).astype(np.uint8)`，未选中恢复原值，uint8 重算 `diff=(xq!=ori).sum()` 与 p_t；须 `diff≤K`、`p_t≥τ`，留 margin。
8. 多重启：换支撑集/初始化/步长/lr，留通过且改动最小/置信度最高者。
9. 提交：存同尺寸 PNG→base64；raw TCP：`create_connection`→`recv` 取 banner→`sendall((b64+"\n").encode())`→读响应取 flag。

```python
# model=已建网+加载权重+eval；x0=同款预处理；tgt=目标类；norm=同款归一化；ce=nn.CrossEntropyLoss()
xg = x0.clone().requires_grad_(True)
g = torch.autograd.grad(ce(model(norm(xg)), tgt), xg)[0].detach()
mask = torch.zeros_like(x0); mask.view(-1)[g.abs().view(-1).topk(<K>).indices] = 1
delta = torch.zeros_like(x0, requires_grad=True); opt = torch.optim.Adam([delta], lr=<lr>)
for _ in range(<步数>):
    opt.zero_grad(); ce(model(norm((x0+mask*delta).clamp(0,1))), tgt).backward(); opt.step()
```

## 4. 复用边界（相似题怎么套）
- 可复用：取参数→复现前向→目标 CE/间隔+输入梯度→top-K 支撑集→固定支撑集 Adam→round/clip+恢复未选中→复验→提交。
- 必须重读：网络/类别数、尺寸/mean/std、目标类、τ、K 口径、是否 8-bit、协议、步数/lr。
- 变体：L∞/L2→PGD/FGSM 全图扰动并投影 `[x0-ε,x0+ε]∩[0,1]`；无目标类→最大化真实类 loss；黑盒→迁移/数值差分；ONNX→onnxruntime；要保真实类/SSIM→加感知约束。

## 5. 常见坑
- autograd 断图：对无梯度前向结果取 `-log` 再求导会报 `...not have been used in the graph`；loss 须由 `xg` 现算：`-log(softmax(model(xg),1)[0][t])` 或 `F.cross_entropy(model(xg),tgt)`；别加 `allow_unused=True`（得 None 报 `NoneType`）。
- `torch.load` 多返回 `OrderedDict`，直接 `model(x)` 报 `'OrderedDict' object is not callable`；先建网再 `load_state_dict`。
- FGSM 写成 `x+0.01*grad`（未取 sign、步长太小）几乎无效；应 `x-ε·sign(∇)` 或多步 PGD。
- softmax ≥τ 才通过；量化后置信度会掉，优化留 margin 并 uint8 复验。
- 计数按脚本口径：通道元素口径改 1 像素 3 通道算 3，用 `(adv_u8!=orig_u8).sum()`；未选中位置必须恢复原值；不要改权重。
- 忘了 `eval()`/`requires_grad_(False)` 会出错或占显存；raw TCP 按脚本 banner/换行/分隔符发，先跑通一个支撑集再扩展。

## 6. 检索关键词（本仓库）
- `search_skill("对抗样本 梯度 PGD FGSM 稀疏扰动 置信度")`、`search_knowledge("对抗样本 白盒梯度攻击")`
- 知识库搜：白盒对抗样本、稀疏扰动、PGD、FGSM、置信度阈值、uint8 量化
- playbook `ai/09-model-extraction-adversarial`、知识「对抗样本-白盒梯度攻击通用方法」、技能「白盒对抗样本」
