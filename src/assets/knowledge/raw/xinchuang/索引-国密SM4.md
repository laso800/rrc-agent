# 国密 SM4 逆向 解密 SM2 SM3 GmSSL 字节序 S盒

> 来源：GmSSL 官方文档、数字中国攻防赛 writeup（SM4 逆向题）。
> 本地资产：`reference/XinChuang/GmSSL/`；`reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`

## 算法识别

- SM4：128 位分组、128 位密钥、32 轮；S 盒、轮函数、固定常量（如 `0x3a`）。
- 关注字节序：大端/小端、密文字节顺序、IV 顺序。
- 模式：ECB/CBC/CTR；先确认是否带 IV/Padding。

## Python gmssl

```python
from gmssl import sm3, sm4, func

# SM3
print(sm3.sm3_hash(func.bytes_to_list(b"abc")))

# SM4-ECB
key = b"0123456789abcdef"
data = b"0123456789abcdef"
c = sm4.CryptSM4()
c.set_key(key, sm4.SM4_ENCRYPT)
ct = c.crypt_ecb(data)
print(ct.hex())

# SM4-CBC
c = sm4.CryptSM4()
c.set_key(key, sm4.SM4_DECRYPT)
pt = c.crypt_cbc(b"0123456789abcdef", ct)
print(pt)
```

- SM2：`gmssl.sm2.CryptSM2`；SM9/ZUC：GmSSL/Tongsuo。
- 逆向时先用已知明文/密文对验证 S 盒、轮密钥、字节序，再写解密。

## 常见坑

- 密文/密钥是 hex 字符串还是原始 bytes。
- 是否做了 PKCS#7 padding。
- 是否先压缩/编码（base64/hex）。
- 轮密钥顺序（加密/解密）。
- 自定义 S 盒/魔改轮函数。

## 参考

- `reference/XinChuang/GmSSL/`
- `reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（ezSM4）
