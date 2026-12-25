# 自定义流量 / 协议还原

## 适用特征

- 题目给 pcap/pcapng，协议不是标准 HTTP/DNS，或要求还原自定义 VM/加密流量。
- 信创题常见：AES-CTR 密钥流复用、私有协议、USB、Go/Java 服务流量。

## 前置检查

1. `tshark -r x.pcap -q -z io,phs` 看协议分层。
2. 看端口、长度、方向、会话数量。
3. 找明文/固定头/长度字段/opcode。
4. 不要一次导出全部；先抽样。

## 常用 tshark

```bash
tshark -r x.pcap -q -z io,phs
tshark -r x.pcap -Y "tcp" -T fields -e ip.src -e ip.dst -e tcp.srcport -e tcp.dstport | head
tshark -r x.pcap -Y "http" -T fields -e http.request.method -e http.host -e http.request.uri | head
tshark -r x.pcap -Y "http" --export-objects http,out
tshark -r x.pcap -T fields -e data.data | head
```

## 自定义协议还原

1. 找固定 magic/版本/长度/opcode。
2. 按长度字段切包；注意大端/小端。
3. 画状态机：握手 → 认证 → 请求 → 响应。
4. 用 Python 解析字段，打印结构化结果。

```python
import struct

data = bytes.fromhex("00112233445566778899aabbccddeeff")
magic, ver, length = struct.unpack(">HBB", data[:4])
print(hex(magic), ver, length)
```

## AES-CTR 密钥流复用

- 同一 key/nonce 下：`C1 xor C2 = P1 xor P2`。
- 若已知一段明文，可恢复密钥流：
  ```python
  ks = bytes(a ^ b for a, b in zip(c1, p1))
  p2 = bytes(a ^ b for a, b in zip(c2, ks))
  ```
- 注意 CTR 计数器/字节序/分段。

## 自定义 VM

- 找 opcode 表/分发循环/栈/寄存器。
- 用 Python 模拟指令；先打印 opcode 序列。
- 关注：加载/存储、算术、跳转、系统调用、输出。

## 预期输出

- 还原请求/响应/文件/flag；或解出加密流量明文。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| 全是二进制 | 找长度/opcode/magic |
| 有 HTTP | 先导出对象/看请求 |
| 加密流量 | 找 key/IV/nonce/已知明文 |
| 分片/压缩 | 先重组/解压 |
| 无头绪 | 看端口/时序/长度分布 |

## 常见坑

- 字节序/长度字段含不含头。
- TCP 重组/分片；tshark 已处理，但自己解析要注意。
- 压缩/编码多层；先识别 magic。
- 不要只看 payload，忽略握手/认证。

## 参考

- `src/assets/skills/xinchuang/SKILL.md`
- `reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（自定义 VM 流量）
- `Tool` 下 tshark（系统安装）
