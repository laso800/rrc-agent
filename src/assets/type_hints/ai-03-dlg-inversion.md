---
id: ai-dlg-inversion
title: 梯度/输出反演（DLG 图片重建）
kind: ai
triggers: 梯度泄露、梯度反演、DLG、Deep Leakage from Gradients、图片重建、梯度匹配、autograd.grad、create_graph、LBFGS、one-hot、随机种子、zip 时间戳、输出反演、logits 反演、ASCII 字模
---
# 题型卡 · 梯度/输出反演（DLG 图片重建）

## 1. 识别信号
- 附件=模型源码（网络/初始化/loss）+梯度文件（`.pkl`/`.pt`/`.npy`，`autograd.grad(y,params)` 梯度元组/列表）+接口脚本。
- 题面「从梯度恢复训练图片/重建输入」；输出为图或图里的字符串。
- 线索：`manual_seed`、`weights_init`、`cross_entropy_for_onehot`、`label_to_onehot`、`autograd.grad(loss, model.parameters())`。
- 邻类：ai-02 权重隐写；ai-01 白盒对抗；ai-07 恶意 pickle；模型提取（查询复刻，不重建输入）。

## 2. 先读源码/题面，取本题参数
先 `list_dir`+`read_file` 读模型源码与接口脚本，逐项抄：
- 结构：层、激活、view 顺序、输入通道/尺寸；权重给定 `state_dict` 还是 `manual_seed(<seed>)`+`apply(weights_init)`。
- loss：mean/sum、`log_softmax` 维度、one-hot；标签/类别数；错一点梯度就对不上。
- 梯度形态：tuple/list、各形状与 `model.parameters()` 对应、顺序、dtype。
- 输入：`(1,C,H,W)`、`[0,1]` 或标准化；轮数/lr 按题面与时间盒；时间种子用源码公式+归档时间戳反推候选。
- 输出：图里字符串即 flag？前缀/字模/OCR 核对。

## 3. 解题链条（可复用）
1. 按 s2 复现模型并 `eval()`，参数全 `requires_grad_(True)`（给定权重 `load_state_dict`，否则 `manual_seed(<seed>)`+`weights_init`）。
2. `original=pickle.load(f)` 对齐 `model.parameters()` 形状；构造 `gt_onehot`，标签不确定逐类试（看 diff 降最快者）。
3. `dummy=torch.randn(1,C,H,W,requires_grad=True)`；`opt=LBFGS([dummy], lr=<lr>, max_iter=1, history_size=20)`（或 Adam）。
4. `loss=criterion(model(dummy),gt_onehot)`；`grads=torch.autograd.grad(loss, model.parameters(), create_graph=True)`（**必须带**）；`diff=sum(((gd-g)**2).sum() for gd,g in zip(grads,original)).backward()`；每轮记 diff，降到平台即方向对。
5. 每 N 轮存 `dummy.detach()[0].clamp(0,1).permute(1,2,0)`→uint8 PNG；ASCII 字模（阈值 `<阈值>`，按图宽逐行 `#`/空格）+OCR 辅助，以字模为准核对 `0/O`、`I/l/1`、`S/5`、`B/8`。
6. 只有 logits/概率无梯度→输出反演：MSE/KL 优化 dummy，一阶，无需 `create_graph`。

```python
def closure():
    opt.zero_grad(); loss = criterion(model(dummy), gt_onehot)
    grads = torch.autograd.grad(loss, model.parameters(), create_graph=True)  # 必须带
    diff = sum(((gd-g)**2).sum() for gd,g in zip(grads, original)); diff.backward(); return diff
for _ in range(rounds): opt.step(closure)  # 每 N 轮存 dummy.clamp(0,1) 的 PNG/ASCII
```

## 4. 复用边界（相似题怎么套）
- 可复用：读脚本还原「模型+初始化+loss+梯度形态」→`autograd.grad(..., create_graph=True)`→梯度 MSE→LBFGS/Adam 优化 dummy→周期存图+ASCII/OCR→提交。
- 必须重读：结构/激活、权重/初始化/种子、loss、标签/one-hot、梯度顺序/精度、输入形状/值域、轮数/lr。
- 变体：仅 logits/概率→输出反演一阶；种子未知→按 zip 时间戳/题面时间窗枚举；文本/离散输入→松弛/搜索/代理；给权重→ai-02；恶意 pickle→ai-07 隔离；大模型/高分辨率→减轮。

## 5. 常见坑
- 初始化不一致（没重放 `weights_init`/种子）→梯度永远对不上；先核对初始参数。
- 忘 `create_graph=True`：`autograd.grad` 不带图，`diff.backward()` 报错或 dummy 无梯度。
- 模型参数 `requires_grad_(False)` 只设 dummy 可导：对参数求梯度失败/为空。
- LBFGS `closure` 内 `opt.zero_grad()` 并 return loss；`max_iter=1`，每轮 `opt.step(closure)`。
- 梯度顺序与 `model.parameters()` 不一致、多层 tuple/list/字典：先打印形状对齐；float16/float32 先转。
- 存图前 `clamp(0,1)`×255 转 uint8；时间种子 `int(time.time())//K` 查 zip 时间戳/题面时间窗（时区/取整），候选逐个试；CPU 二阶导慢，先小轮再按时间盒加轮；路径含引号用双引号包。

## 6. 检索关键词（本仓库）
- `search_skill("DLG 梯度反演 梯度泄露 重建图片 autograd")`、`search_skill("梯度匹配 create_graph LBFGS onehot")`
- `search_knowledge("梯度反演 DLG 梯度泄露")`、`search_knowledge("梯度 攻击 对抗样本")`
- 知识库搜：梯度泄露、DLG、Deep Leakage from Gradients、autograd.grad、输出反演、成员推理
- playbook `ai/09-model-extraction-adversarial`；知识「对抗样本-白盒梯度攻击通用方法」；技能「白盒对抗样本」；`search_wp("梯度反演")` 兜底
