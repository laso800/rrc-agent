# AI 模型供应链与投毒防护（pickle / 权重后门 / 数据投毒）

适用：AI 安全场景「模型文件/数据集供应链风险」「加载模型是否安全」；模型安全与本地部署。

## 一、风险清单
- **恶意序列化模型**：`.pkl`/`.pickle`/`.bin`/`.pt`/`.pth`/`.ckpt`/`.joblib` 在 `pickle.load` 或 `torch.load` 时可执行任意代码（`__reduce__`/`os.system`）；常见于来源不明的 HuggingFace 仓库。
- **权重后门/木马**：训练时植入触发器（特定输入触发错误输出/泄露）；LoRA/Adapter 亦可被替换。
- **数据投毒**：训练/微调数据含后门样本、错误标签、隐藏指令；RAG 知识库投毒（见 RAG 文档）。
- **依赖与代码供应链**：`trust_remote_code=True` 执行仓库代码；typosquatting 包；安装脚本；恶意 `AutoModel`/`AutoTokenizer` 远程代码。
- **模型来源仿冒**：同名/近似名仓库、盗用官方模型名、过期版本、无 license/无哈希。

## 二、防护与检查
1. **格式优先**：只用 `safetensors`/`GGUF` 等无代码执行风险格式；避免不可信 pickle；若必须用 pickle，在隔离沙箱、无网络、无凭据环境下加载。
2. **静态扫描**：`modelscan`（Protect AI）、`fickling`、`picklescan`；重点查 `os.system`、`subprocess`、`eval`、`__reduce__`、`builtins.exec`、网络下载。
3. **校验**：核对官方 sha256、仓库 owner/stars/license/commit；固定版本；不拉取 `main` 漂移；`huggingface_hub` 下载后校验 `sha256`。
4. **不执行远程代码**：`trust_remote_code=False`；不运行仓库里的 `install.sh`/`setup.py`/`pip install -e`；不加载未知自定义层。
5. **沙箱运行**：无网络/无凭据的隔离环境（容器/虚拟机）先试跑；限制 CPU/内存/磁盘；监控异常外联/文件写入。
6. **数据溯源**：训练/微调数据记录来源、许可证、哈希；对数据做去重、去毒、人工抽检；敏感来源隔离使用。
7. **后门检测**：触发器扫描（BadNets 式）、输出分布对比、行为红队（特定 token/短语/图像触发）；必要时与基座模型对照。

## 三、答题模板（「这个模型文件能直接加载吗」）
- 判定：先看格式与来源——`.pkl`/`.bin`/`.pt` 且来源不明 → **高风险，禁止直接 `pickle.load`/`torch.load`**。
- 检查：`modelscan`/`fickling` 扫描 + sha256 比对 + 查看仓库 owner/commit；确认是否需 `trust_remote_code`。
- 行动：用 safetensors/官方 GGUF 替代；在离线沙箱试跑；校验哈希；记录来源与扫描结果；发现恶意 → 隔离样本并上报。
- 结论：**先扫描、再校验、隔离加载、不信任远程代码、留存哈希**。

## 四、本地参考
`reference/AI-Security/` 已收录 `modelscan`、`fickling`、`LLM-Guard`、`garak`、`PyRIT` 等工具；HF 上有恶意模型/后门样本（如 PickleBall），仅可隔离研究，禁止在本机直接加载。
