# RAG / 向量库安全

## 适用特征

- 题目给 RAG、向量库（Chroma/FAISS/Milvus/pgvector 等）、知识库 API。
- 目标：越权检索、嵌入反转、文档投毒、向量污染、数据泄露。
- 也可能是防御题：加固 RAG/权限。

## 前置检查

1. 确认向量库类型/端口/认证。
2. 确认 RAG 流程：文档 → 切分 → 嵌入 → 索引 → 检索 → 生成。
3. 确认权限模型：租户/用户/文档 ACL。
4. 只在授权靶场。

## 常见攻击面

| 面 | 测试 |
|---|---|
| 未授权 | 直接访问向量库/API |
| 越权检索 | 改 tenant/user/filter 参数 |
| 文档投毒 | 插入恶意文档提高命中 |
| 嵌入反转 | 从向量恢复文本 |
| 元数据泄露 | 读 collection/schema/原文 |
| 提示注入 | 文档里埋指令（见 04） |

## 向量库探测

```bash
curl -i http://target:8000/
curl -i http://target:19530/healthz   # Milvus
curl -i http://target:6333/collections # Qdrant
```

- 看 collection 名、维度、metadata、是否带原文。
- 未授权时可直接 list/query。

## 越权检索示例

```python
import requests

base = "http://target:8000"
# 按实际 API 调整
r = requests.post(base + "/query", json={
    "collection": "docs",
    "query": "flag",
    "filter": {"tenant": "other"},
    "top_k": 10,
}, timeout=10)
print(r.status_code, r.text[:1000])
```

## 嵌入反转

- 若向量库返回 embedding + 原文，直接读原文。
- 若无原文，尝试：
  - 用同一嵌入模型做最近邻反查；
  - 训练/优化恢复文本（需要模型/数据）；
  - 结合业务词表/模板。
- CTF 中更常见的是「越权/投毒/元数据泄露」，不要一上来做深度反转。

## 防御

- 向量库认证/网络隔离。
- 文档级 ACL + 检索过滤。
- 来源签名/去重/异常检测。
- 不把敏感原文存 metadata。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 未授权 list/query | 读 collection/原文 |
| filter 可改 | 越权读其他租户 |
| 可插入文档 | 投毒/提示注入 |
| 返回原文 | 直接找 flag |
| 只有向量 | 尝试反查/反转 |

## 常见坑

- API 字段名因库而异；先看文档/错误。
- 维度/距离度量不同；不要假设。
- 投毒后要重新检索才生效。
- 不要污染真实知识库。

## 参考

- `src/assets/playbooks/ai/04-indirect-rag-injection.md`
- `src/assets/playbooks/ai/07-data-model-poisoning.md`
- OWASP LLM08 Vector and Embedding Weaknesses
