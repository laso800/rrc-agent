---
id: xc-guomi-sm4
title: 国密算法（SM4/SM2/SM3）逆向与加解密
kind: xinchuang
triggers: 国密、SM4、SM2、SM3、S 盒、32 轮、0x3a、gmssl、CryptSM4、CryptSM2、sm3_hash、GmSSL、Tongsuo、CBC、ECB、GCM、CTR、密钥复用、国密 TLS
---
# 题型卡 · 国密算法（SM4/SM2/SM3）逆向与加解密

## 1. 识别信号
- 线索：SM4/SM2/SM3、国密、GmSSL、Tongsuo、gmssl、CryptSM4、CryptSM2、sm3_hash、GM/T、TLCP、SM9/ZUC。
- SM4 特征：16 字节分组/密钥、32 轮、S 盒首字节常见 0xD6、固定常量 0x3a、FK/CK；ECB/CBC/CTR/GCM 与 IV/padding。
- SM2：sm2p256v1、hex 公私钥、签名/加密，注意用户标识、签名 DER、密文拼接顺序/点压缩；SM3：256 位哈希、长度扩展。
- 邻类：AES 看 10/12/14 轮与 AES S 盒；RSA 看模数/指数/共模；SHA-256 与 SM3 常量结构不同；纯 XOR/流密码先找国密常量或库调用。
- 多数不考破算法：找参数、还原魔改、修模式/填充/字节序、nonce/IV 复用；先与标准实现比对再决定是否逆轮函数。

## 2. 先读源码/题面，取本题参数
- 算法/库：题面、源码 import、二进制字符串/常量确认 SM4/SM2/SM3 与 gmssl/GmSSL/Tongsuo/OpenSSL 版本。
- 参数/编码：密钥、IV/nonce、盐、密文取自题面/数据段并记 hex/base64 大小写；确认 hex、base64、UTF-8、是否 gzip/zlib 二次包装。
- 模式/格式：ECB/CBC/CTR/GCM、IV 长度、PKCS#7 或无填充、AAD/Tag；SM2 用户 ID、点压缩格式、密文 DER 或拼接；SM3 是否 HMAC/加盐/迭代、输入是否 hex 解码后字节。
- 魔改/判据：比对标准 S 盒/轮数/常量/密钥扩展，用题面已知明文-密文对验证；输出目标与验证方式、沙箱只读副本与输出路径。

## 3. 解题链条（可复用）
1. 盘点：复制副本 file/sha256sum；源码 grep -RInE 'sm4|sm2|sm3|gmssl|Crypt'；二进制 strings -n 6、readelf/objdump/Ghidra 看导入与常量；隔离环境运行。
2. 判标准或自实现：源码直接调 gmssl.sm4/CryptSM2/sm3_hash 先复现参数；内联 S 盒/轮函数走第 4 步；魔改也先试标准 gmssl，能解则仅外层编码。
3. 编码归一：hex/base64 解 bytes，注意空白/URL-safe；"6162" 不是 b"6162"；查 gzip/zlib/Base64 二次包装与魔术字节，打印每层长度、首尾。
4. 标准 SM4：from gmssl import sm4; key/iv 16 字节 fromhex；
    cipher=sm4.CryptSM4(); cipher.set_key(key, sm4.SM4_DECRYPT); pt=cipher.crypt_cbc(iv,ct)（ECB 用 crypt_ecb）；
    核是否自动 padding；加密改 SM4_ENCRYPT 验证 crypt_cbc(iv,pt)==ct。
5. 逆魔改 SM4：Ghidra 搜 0x3a、S 盒首字节 0xD6 或 256 字节查表；找 32 次循环、4 个 32 位字、异或/循环移位/查表与轮密钥扩展；核对 S 盒/轮数/常量/密钥扩展/字节序，必要时调试器或 Frida dump。
6. 重写验证：轮函数与密钥扩展转 Python/C，先用已知明文-密文逐轮比对中间值再解真密文；标准 S 盒+32 轮通常回 gmssl，自定义才保留自实现。
7. 模式：ECB 逐 16 字节看重复块；CBC 核 IV 固定/随机前置/派生；CTR/GCM 同 key+nonce 复用密钥流，两段密文对齐异或消去密钥流，已知一段明文推出另一段；查计数器初值/宽度/字节序/帧边界；GCM 另核 Tag/AAD。
8. 流复用：n=min(len(a),len(b),len(known)); mixed=bytes(x^y for x,y in zip(ct_left[:n],ct_right[:n])); recovered=bytes(x^y for x,y in zip(mixed,known_plain[:n]))；长度不等或帧边界/计数器不同不能整段异或。
9. SM2：from gmssl import sm2; crypt=sm2.CryptSM2(private_key=PRIV_HEX, public_key=PUB_HEX)；
    按源码核 encrypt/decrypt/mode/asn1；核点格式（压缩/前缀）、用户标识（库默认未必等于题目）、密文 DER/拼接、签名 (r,s) 编码、随机数复用；验签用题目公钥。
10. SM3：sm3.sm3_hash(func.bytes_to_list(data)) 输入是字节列表，不把 hex 串或带换行文本当原始消息；确认 HMAC/加盐/迭代、是否对 hex 解码后字节哈希；长度扩展按 SM3 分组填充与 Merkle–Damgård 重算状态。
11. SM9/ZUC/TLCP：用 GmSSL/Tongsuo/支持国密的 OpenSSL；保留主密钥/用户私钥/标识/封装参数、ZUC 的 key/IV/比特流顺序；TLS 优先用题面会话密钥、随机数、私钥或密钥日志，不硬算未给材料的握手。
12. 验证交付：结果查 flag/JSON/压缩包魔术字节，重加密/哈希/验签闭环，保存脚本、参数来源、已知向量与证据；仍乱码按 编码→模式/IV→padding→字节序→魔改 逐层排除。

## 4. 复用边界（相似题怎么套）
- 可复用：识别库/常量→编码归一→标准 gmssl 验证→模式/IV/字节序修正→魔改轮函数逆向后回代→重加密/验签验证。
- 按本题重读：密钥/IV/密文来源与编码、模式与 padding、S 盒/轮数/常量是否魔改、SM2 用户 ID/点格式/密文拼接、SM3 输入字节与 HMAC、多层压缩编码。

## 5. 常见坑
- hex 字符串直接传库：须 bytes.fromhex，并确认无 zlib 二次包装；密钥/IV 非 16 字节先查 ASCII 口令/KDF，不静默补齐。
- set_key 模式弄反：解密用 SM4_DECRYPT，轮密钥逆序由库处理；用已知明文-密文对验证。
- 字序/字节序与小端存储不一致；魔改 S 盒只换表不查轮数/FK/CK/轮密钥顺序仍乱码。
- SM2 默认用户 ID 与题目不一致会验签失败；DER 与原始拼接、点压缩、新老密文顺序混用会解密报错；不复用签名随机数。

## 6. 检索关键词（本仓库）
- search_skill("国密 SM4 SM2 SM3 逆向 加解密 gmssl")、search_knowledge("SM4 逆向 S 盒 0x3a gmssl")、search_knowledge("SM2 SM3 gmssl CryptSM2")
- 知识台搜「国密 SM4 ECB CBC」「SM2 用户标识 密文顺序 DER」；playbook xinchuang/03-sm4-reverse.md、11-guomi-sm2-sm3-sm9.md
