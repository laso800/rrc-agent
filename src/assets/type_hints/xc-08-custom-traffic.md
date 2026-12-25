---
id: xc-custom-traffic
title: 数字中国 复赛/决赛 自定义加密流量与协议还原
kind: xinchuang
triggers: pcap、pcapng、自定义协议、加密流量、tshark、Wireshark、TCP 流、magic、opcode、长度字段、AES-CTR、密钥流复用、nonce 复用、自定义 VM、协议逆向、流量还原
---
# 题型卡 · 数字中国 复赛/决赛 自定义加密流量与协议还原

## 1. 识别信号
- 线索：.pcap/.pcapng、流量分析/协议还原/自定义协议/加密通信/会话密钥/密钥流复用/自定义 VM/从流量取 flag。
- 特征：非标准端口/二进制载荷、magic/版本、长度字段、opcode、请求响应帧、握手后高熵载荷、网络虚拟执行器。
- 考点：TCP 重组/多流筛选、自定义头切帧、大小端/长度字段、握手密钥交换、AES-CTR 同 key+nonce 复用、异或流密码、zlib/base64、VM opcode 模拟。
- 邻类：标准 HTTP/FTP/SMB 先 Wireshark 导出对象；TLS 有 keylog/私钥才解密；纯密码题无 pcap 走 xc-guomi-sm4；隐写/文件题别把二进制都当协议。
- tshark -z io,phs 里大量 data 常是非默认端口自定义协议。

## 2. 先读源码/题面，取本题参数
- PCAP 路径/格式/规模：capinfos 包数/链路类型/截断；目标流/端口/会话（stream id 与方向）；输出与证据目录 $OUT。
- 头部布局：magic/长度/类型/校验和，读源码/样本，不写死；字节序/字段宽度用多帧验证；长度是否含头/载荷。
- 密钥/nonce/IV/KDF：题面/握手/配置/源码，不猜；模式（AES-CTR/CBC/GCM/XOR）与计数器规则（每帧重置或连续、偏移）。
- 自定义 VM/状态机：opcode/寄存器栈/PC 更新/输出；明文目标格式（文件头/JSON/文本/校验和/flag 占位）。

## 3. 解题链条（可复用）
1. 全貌：capinfos "$PCAP"；tshark -r "$PCAP" -q -z io,phs；tshark -r "$PCAP" -q -z conv,tcp（UDP 用 conv,udp）；记端点/协议层级/截断。
2. 筛会话：tshark -r "$PCAP" -T fields -e tcp.stream -e ip.src -e ip.dst | sort -u | head -80；
    题面端口/IP 加 -Y 'tcp.port==$PORT'；按握手/时序/载荷 magic 区分控制流与数据流。
3. 重组：tshark -r "$PCAP" -q -z follow,tcp,raw,"$STREAM" > "$OUT/stream.hex"；
    或 -Y 'tcp.stream==$STREAM' -T fields -e tcp.payload 后逐段 bytes.fromhex；HTTP 可 --export-objects http,"$OUT/objects"。
4. 帧边界：找 magic/版本/msg_type/长度/序号/校验，多帧核对长度字段语义；
    示例：buf=bytes.fromhex(raw_hex); off=0; while off+8<=len(buf): magic,ver,msg_type,body_len=struct.unpack_from(">4sBBH",buf,off); if body_len>len(buf)-off-8: break; body=buf[off+8:off+8+body_len]; off+=8+body_len；跨多段先重组，失败打印偏移与候选长度。
5. 分未加密/加密：控制帧与数据帧分开打印 hex+ascii；高熵/固定分块/题面提示 AES-CTR 查同 key+nonce 流复用；TLS 用 tshark -r "$PCAP" -o tls.keylog_file:"$KEYLOG" -Y tls（keylog 需匹配连接）。
6. 密钥流复用：同流密码两段同一 keystream 时两密文异或=两明文异或；n=min(len(ct_left),len(ct_right),len(known_plain)); mixed=bytes(a^b for a,b in zip(ct_left[:n],ct_right[:n])); recovered=bytes(x^y for x,y in zip(mixed,known_plain[:n]))；先验是否真复用（跨帧连续、每帧重置或带序号会偏移）。
7. 其他密码：AES-CBC 需 key+IV 核 padding；ECB 看重复块；GCM 注意 Tag/AAD；确认字节序、key 流偏移、zlib/gzip 再包装，逐层剥 base64/hex。
8. 自定义 VM：定位 opcode 分发（switch/跳转表）、寄存器/栈、PC 更新、输入输出指令；提取字节流按题面 ISA 写解释器，逐条打印 PC/栈/寄存器；先用小样例验语义再跑目标。
9. 验证：输出写 $OUT，file 查 PNG/JPEG/ZIP/ELF 魔数，文本查 JSON/flag 结构，核长度/校验和/魔数；失败按 流选择→重组→头长度/端序→密码/nonce→编码→VM 语义 排查。
10. 证据：保留 tshark 命令、stream id、帧偏移、密钥参数来源（脱敏）、解析脚本与校验输出；报告写假设与判据。

## 4. 复用边界（相似题怎么套）
- 可复用：会话统计→目标流筛选→重组导出→magic/头解析→密码或 VM 还原→文件/文本校验。
- 按本题重读：端口/stream、头布局/字节序、长度语义、密钥/nonce/计数器、握手、压缩编码层、VM 指令集、输出格式。
- 变体：标准 HTTP 直接导对象；纯 TLS 无 keylog/私钥先找材料；无加密 JSON/Protobuf 按格式解析不套 AES-CTR；只给若干加密帧与密钥时按 编码→模式还原→验证，不假设流复用。

## 5. 常见坑
- 只看首个 TCP 流/端口；不 TCP 重组直接读 tcp.payload（重传/乱序/分段会切错帧）。
- 长度字段含头与否/端序/宽度错全错位；计数器每帧重置或连续、nonce 前缀或随机、偏移 0/1 须从题面/源码确认。
- VM opcode 表可能加密/偏移，PC 自增单位不一定是指令数；先静态分发点定位与小样例验证。
- TLS 需匹配 keylog/私钥；tshark 字段/选项差异看 -v/-G fields；导出文件查截断/尾部多余/CRC。
- 复用时两段长度不等或帧边界不同不能整段异或；已知明文不足先找协议固定字段。

## 6. 检索关键词（本仓库）
- search_skill("自定义协议 加密流量 tshark Wireshark pcap AES-CTR 密钥流复用")、search_skill("流量分析 协议逆向 自定义 VM")、search_knowledge("自定义流量 tshark AES-CTR 密钥复用")
- 知识台搜「自定义 VM 流量」「AES-CTR 复用」；playbook xinchuang/06-custom-traffic.md；skill crypto/SKILL.md、forensics/SKILL.md、misc/SKILL.md。
