# 国密 SM2 / SM3 / SM9 / ZUC

## 适用特征

- 题目涉及国密算法：SM2 签名/加密、SM3 哈希、SM4 分组、SM9 标识密码、ZUC 流密码。
- 可能是协议/证书/签名/逆向题。
- SM4 逆向见 `03-sm4-reverse.md`；本文覆盖其余。

## 前置检查

1. 确认算法/模式/参数（曲线、ID、IV、密钥）。
2. 确认数据格式：hex/base64/原始 bytes。
3. 先跑标准库，再对照题目实现。
4. 仅授权靶场。

## SM3

```python
from gmssl import sm3, func
print(sm3.sm3_hash(func.bytes_to_list(b"abc")))
```

- 256 位哈希；注意输入编码/是否 hex。
- 长度扩展攻击：SM3 与 SHA-256 结构类似，但实现需处理填充。

## SM2

```python
from gmssl import sm2
# 仅示例：实际参数/ID/密文格式按题目
private_key = "00" * 32
public_key = "04" + "00" * 64
c = sm2.CryptSM2(private_key=private_key, public_key=public_key)
data = b"abc"
ct = c.encrypt(data)
print(ct.hex())
print(c.decrypt(ct))
```

- 曲线参数：sm2p256v1；签名含 user ID（默认 `1234567812345678`）。
- 注意 ASN.1/DER、C1C2C3 vs C1C3C2、压缩/未压缩公钥。
- 签名验证/重放/随机数复用是常见考点。

## SM9

- 标识密码（IBE/IBS）；需要 GmSSL/Tongsuo 或专门库。
- 检查：主密钥/用户私钥/标识/封装。
- Python 生态弱；优先 GmSSL CLI/Tongsuo。

## ZUC

- 流密码；3GPP 使用；需要专门实现/库。
- 检查：密钥/IV/比特流/字序。

## 工具

| 算法 | 工具 |
|---|---|
| SM2/SM3/SM4 | Python `gmssl`、GmSSL CLI |
| SM9/ZUC | GmSSL/Tongsuo（C 库） |
| 证书/TLS | GmSSL/Tongsuo、OpenSSL（SM3） |

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 标准库能解 | 直接拿明文/flag |
| 解出乱码 | 查格式/字节序/ID/模式 |
| 签名验证失败 | 查 user ID/曲线/编码 |
| 只有密文 | 找 key/IV/已知明文 |
| 协议题 | 抓包/证书/握手 |

## 常见坑

- hex 字符串误当 bytes。
- SM2 密文顺序/ASN.1 编码。
- SM2 签名 user ID 默认值不一定是题目用的。
- ZUC/SM9 不要自己手写，优先成熟库。

## 参考

- `reference/XinChuang/GmSSL/`
- `src/assets/knowledge/raw/xinchuang/索引-国密SM4.md`
- `src/assets/skills/xinchuang/SKILL.md`
