# 国密 SM4 识别 / 逆向 / 解密

## 适用特征

- 题目给二进制/Java/Go 程序 + 密文，要求还原明文/flag。
- 代码里出现 128 位分组、32 轮、S 盒、固定常量（如 `0x3a`）。
- 可能是标准 SM4，也可能是魔改 S 盒/轮函数/字节序。

## 前置检查

1. 确认输入/输出格式：hex、base64、原始 bytes。
2. 确认模式：ECB/CBC/CTR；是否有 IV/Padding。
3. 找已知明文/密文对（题目常给）。
4. 确认字节序/端序；先跑标准库验证，再逆魔改。

## Python gmssl（标准 SM4）

```python
from gmssl import sm3, sm4, func

# SM3
print("SM3:", sm3.sm3_hash(func.bytes_to_list(b"abc")))

key = b"0123456789abcdef"   # 16 bytes
data = b"0123456789abcdef"  # 16 bytes

# ECB
c = sm4.CryptSM4()
c.set_key(key, sm4.SM4_ENCRYPT)
ct = c.crypt_ecb(data)
print("ECB ct:", ct.hex())

c = sm4.CryptSM4()
c.set_key(key, sm4.SM4_DECRYPT)
print("ECB pt:", c.crypt_ecb(ct))

# CBC（iv 16 bytes）
iv = b"fedcba9876543210"
c = sm4.CryptSM4()
c.set_key(key, sm4.SM4_ENCRYPT)
ct = c.crypt_cbc(iv, data)
print("CBC ct:", ct.hex())

c = sm4.CryptSM4()
c.set_key(key, sm4.SM4_DECRYPT)
print("CBC pt:", c.crypt_cbc(iv, ct))
```

## 十六进制/Base64 处理

```python
import base64

ct_hex = "0123456789abcdef0123456789abcdef"
ct = bytes.fromhex(ct_hex)

ct_b64 = "MDEyMzQ1Njc4OWFiY2RlZg=="
ct = base64.b64decode(ct_b64)
```

## 逆向识别清单

- S 盒：256 字节表；标准 SM4 S 盒开头 `d6 90 e9 fe cc e1 3d b7 16 b6 14 c2 28 fb 2c 05`。
- 固定常量：`FK = a3b1bac6 56aa3350 677d9197 b27022dc`。
- 轮函数：32 轮，`X4 = X0 ^ T(X1 ^ X2 ^ X3 ^ rk)`。
- 密钥扩展：`K4 = K0 ^ T'(K1^K2^K3^CK)`，`CK` 固定。
- 字节序：大端/小端、密文字节顺序、IV 顺序。
- 模式：ECB/CBC/CTR；是否 PKCS#7 padding。
- 魔改：S 盒替换、轮数变化、常量变化、轮密钥顺序。

## Ghidra/逆向提示

1. 搜索 S 盒常量/`0x3a`/`0xd6` 特征。
2. 找 32 次循环、4 个 32-bit 字、异或/循环移位。
3. 确认输入输出参数顺序（key, data, out）。
4. 先用标准库加密一条已知数据，对比程序输出；一致则标准，不一致则找魔改点。
5. 若是 Java/Go，找类/函数名、常量表；JNI 注意 native 层。

## 预期输出

- 标准 SM4 解密出可读明文/flag。
- 魔改 SM4 需要还原 S 盒/常量后写出解密脚本。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 标准库能解 | 直接拿明文/flag |
| 标准库解出乱码 | 检查模式/IV/padding/字节序 |
| 密钥长度不对 | 确认 hex 解码后的 16 bytes |
| 程序输出与标准库不同 | 找 S 盒/常量/轮函数魔改 |
| 密文长度非 16 倍数 | 可能 CTR/流式/padding 前截断 |

## 常见坑

- 把 hex 字符串直接当 bytes 用（长度 32 而不是 16）。
- CBC 的 IV 顺序/是否包含在密文前。
- 解密后还有一层 base64/压缩。
- 程序里 key 可能被拆成 4 个 32-bit 字，注意拼接顺序。

## 参考

- `reference/XinChuang/GmSSL/`（GmSSL 源码/文档）
- `reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（ezSM4）
- `src/assets/knowledge/raw/xinchuang/索引-国密SM4.md`
- `src/assets/skills/xinchuang/SKILL.md`
