---
id: xc-guomi-sm2-sm3
title: 国密 SM2 / SM3 / ZUC 专题（签名验签 / 长度扩展 / 流密码）
kind: xinchuang
triggers: SM2、SM3、ZUC、祖冲之、EEA3、EIA3、国密签名、验签、ZA、长度扩展、sm3_cf、gmssl、CryptSM2、sm3_hash、流密码、SM2 签名恢复、nonce 复用
---
# 题型卡 · 国密 SM2 / SM3 / ZUC 专题（签名验签 / 长度扩展 / 流密码）

## 1. 识别信号

- 题面给 (r,s) 签名、公钥、消息或摘要、用户 ID，要求验签/伪造/恢复私钥 → SM2 签名题。
- 给 hash 和 secret 长度，要求算 `hash(secret || msg)` 或伪造续写 → SM3 长度扩展。
- 给 key/iv 或密钥流片段、密文流、MAC → ZUC（EEA3 加密 / EIA3 认证）。
- 给分组密码、轮函数、S 盒或密钥流复用 → SM4，转 xc-05。

## 2. 先读源码/题面，取本题参数

- 先认实现：GmSSL 的 Python 绑定（`from gmssl import sm2, sm3`）、BouncyCastle/Java、题目手写轮函数，还是某个魔改库；实现决定 API 与编码。
- 取参数：曲线参数 a、b、p、n、Gx、Gy；用户 ID（默认 `1234567812345678`）；验签方用的是 ZA 还是直接给 e；签名是 raw 64 字节 `r||s` 还是 ASN.1 DER；密文顺序 C1C2C3 / C1C3C2；hex 还是 bytes、大端还是小端。
- 本机库能力先探明：`.venv\Scripts\python.exe -c "import gmssl, inspect; print(inspect.signature(gmssl.sm2.CryptSM2.__init__)); print(inspect.signature(gmssl.sm3.sm3_cf))"`。本机实测：`CryptSM2(private_key, public_key, ecc_table=..., mode=0, asn1=False)`，方法 `sign/verify/sign_with_sm3/verify_with_sm3`；`gmssl.sm3` 暴露 `sm3_cf(v_i, b_i)`、`sm3_hash`、`IV`、`T_j`。
- 先跑标准向量或题面样例：验签不过先查 ID/编码，再怀疑算法。

## 3. 解题链条（可复用）

1. SM2 验签：`ZA = SM3(ENTLA || ID || a || b || xG || yG || xA || yA)`，`e = SM3(ZA || M)`；默认 ID 16 字节时 `ENTLA=0x0080`。验：`t = (r+s) mod n`，算 `[s]G + [t]P` 取 x1，判 `(e + x1) mod n == r`。gmssl 的 `_sm3_z` 硬编码默认 ID：自定义 ID 时自算 ZA，把 e 当摘要调 `verify`（或自写验签）；直接 `verify_with_sm3` 必错。
2. 私钥恢复：已知合法 (r,s,e) 且泄露 k：`d = (k - s) * inv(s + r) mod n`；同一 k 两次签名：`d = (s1 - s2) * inv(r2 - r1 - s1 + s2) mod n`。签名式 `r = (e + x1) mod n`、`s = (1+d)^-1 * (k - r*d) mod n`，x1 为 `[k]G` 的横坐标。
3. SM3 长度扩展：已知 `h = SM3(secret || msg)` 与 msg，secret 长度未知则按题面范围或验证接口枚举 L。令 `glue = 0x80 || 0x00* || (L*8).to_bytes(8,'big')`，把 glue 补到 64 字节整数倍边界；`state` 取 h 的 8 个 32 位大端字，对 `(glue + suffix)` 每个 64 字节块调用 `sm3_cf(state, block)`，最后 8 字大端拼接即新摘要。注意 `sm3_hash` 会原地 append 修改传入 list，复用先 copy。
4. ZUC 流密码：确认 128bit key/IV、32 位字大端、初始化 32 轮丢弃输出、每轮产出 32 位密钥流字；EEA3 做加密、EIA3 做 MAC，先分清。优先用题面实现/现成库并对标准向量，再取密钥流与密文 XOR。同 key+IV 复用：两段密文异或 = 两段明文异或，可 crib-drag。给输出字求内部状态时再按题面给的 S0/S1/LFSR/F 逆推，不硬编。
5. SM4 相关（ECB/CBC/CTR、S 盒 `0xD6`/`0x3A`、32 轮、密钥流复用）直接转 xc-05。

## 4. 复用边界（相似题怎么套）

- 只给签名与已知 k → 第 2 步；给的是 e 不是 M → 跳过 ZA 直接对 e 校验；DER 签名先拆成 (r,s)。
- 给的是自写哈希/魔改 SM3 → 按源码实现，不硬套 `gmssl.sm3`；只改 IV/轮常量的题按源码复现。
- 只给公钥要「伪造签名」→ 先找验签方是否跳过 e/r 校验、k 可预测、ID 可控或公钥可替换，不是所有伪造都要私钥。
- ZUC 题若只给一段密钥流和位置 → 先对齐字序与已丢弃的初始化轮数，再谈状态恢复。

## 5. 常见坑（真实踩过）

- 自定义用户 ID 仍直接调 `verify_with_sm3`/`sign_with_sm3` → 必失败；ID 是 hex 串还是 bytes、`ENTLA` 按比特数算别算错。
- SM2 签名输入是 32 字节摘要 e（或走 sm3_z 的消息），不是任意长度消息；hex 与 bytes 混淆会静默出错。
- 密文 `mode=0` 为 C1C2C3、`mode=1` 为 C1C3C2；公钥/密文带不带 `04` 前缀各实现不同，先小样例对齐。
- 长度扩展补 `0x80`、若干 `0x00`、64 位大端比特长度，不是字节长度；secret 长度枚举要含边界。
- `sm3_hash(list)` 会修改传入 list；hash 是 8 个 32 位字，别按 16 字节/AES 思路切。
- ZUC 初始化 32 轮输出丢弃、字序大端、模 2^31-1 运算里 0 映射为 2^31-1；同 key+IV 绝不复用。
- 先分清楚是 `gmssl` Python 包、GmSSL CLI 还是 BouncyCastle，API 不通用。

## 6. 检索关键词

`search_knowledge("SM2 签名 验签 ZA SM3 长度扩展 sm3_cf ZUC EEA3 EIA3 gmssl")`；`search_skill("国密 SM2 SM3 SM4 ZUC")`；playbook：`xinchuang/11-guomi-sm2-sm3-sm9.md`；旧卡：xc-05 国密 SM4。
