---
id: xc-go-java-reverse
title: 数字中国 初赛 Go / JNI / Java 逆向
kind: xinchuang
triggers: Go 逆向、Java 逆向、JNI、APK、JAR、class、.so、Ghidra、go version -m、gopclntab、main.main、javap、CFR、Procyon、jadx、native 方法、Java_、RegisterNatives、GoReSym
---
# 题型卡 · 数字中国 初赛 Go / JNI / Java 逆向

## 1. 识别信号
- Go 线索：file 显示 Go BuildID/静态链接、go version -m、.gopclntab、go1.、runtime.、main.main、goroutine/panic。
- Java 线索：.jar/.class/.war/APK、jar tf 见 META-INF/MANIFEST.MF、BOOT-INF、WEB-INF/classes，main/check/verify/decrypt、Base64、MessageDigest、Cipher、反射。
- JNI 线索：lib/<abi>/*.so、native 方法、System.loadLibrary、Java_ 符号、JNI_OnLoad 中 RegisterNatives 动态注册。
- 邻类：Go/Java Web 利用走 Web/TongWeb 卡；国密参数走 SM4/SM2/SM3 卡；C/C++ pwn 按实际；Python 直接读源码。

## 2. 先读源码/题面，取本题参数
- 样本/架构/入口：file、7z l/jar tf/unzip -l、运行环境(OS/架构/JDK/Android)、入口类与 main 方法。
- 校验点/目标值：读输入→变换→与目标比较→成功/失败分支；MANIFEST Main-Class、classpath、加载的 .so 与 JNI 符号。
- 算法/常量线索：源码/常量/字符串里的密钥、S 盒、异或表、编码、字节序；保护/混淆/反调试(ptrace、模拟器检测)。
- 动态/证据：隔离运行环境、调试器/Frida/模拟器、目标输出与验证向量、保存脚本与证据路径 $OUT。

## 3. 解题链条（可复用）
1. 盘点：sha256sum/file "$SAMPLE"；strings -a -n 6、strings -el；7z l "$APK" 或 jar tf "$JAR" | head -100；只复制副本、隔离运行。
2. 找入口与成功路径：main/main.main、MANIFEST Main-Class、成功/失败字符串交叉引用；读输入→变换→比较目标→输出；记 check/verify/decrypt/validate。
3. Go 元信息：go version -m "$BIN"；go tool nm "$BIN" | grep -Ei ' main\.|check|verify|encrypt|decrypt|base64' | head -80；记 Go 版本/模块/三方库；
    strip 仍看 .gopclntab，用 GoReSym 或 Ghidra 12.2（Tool\ghidra_12.2_PUBLIC\ghidra_12.2_PUBLIC\ghidraRun.bat）。
4. Go 定位校验：在 main.main 跟进 os.Args/flag/Scanner/fmt.Scan、encoding/base64|hex、crypto/sha256|AES|SM；注意字符串拼接、切片长度容量、闭包/goroutine。
5. Go 验证：Python/Go 重写变换，用已知输入-输出对验证；隔离环境用调试器断点/Trace 确认参数顺序；不把反编译结果当答案。
6. Java 反编译：javap -classpath "$JAR" -p -s "$MAIN_CLASS"；javap -classpath "$JAR" -p -c "$MAIN_CLASS" | head -200；
    java -jar "$CFR_JAR" "$JAR" --outputdir "$OUT/cfr"（或 Procyon/jadx）；解包看 BOOT-INF/classes、嵌套 jar。
7. Java 混淆/动态加载：从入口、字符串引用、Class.forName/Method.invoke、异常信息建调用图；查静态初始化、解码方法、嵌套 jar/资源；隔离运行，调试器/Frida/自写 agent 记录参数。
8. JNI 接口：javap -classpath "$APK_OR_CLASSES" -p -s "$CLASS" | grep -B2 -A6 -i native；7z l "$APK" | grep -Ei 'classes.*dex|lib/.*\.so'；
    nm -D "$SO" | grep 'Java_' | head -80；无符号查 JNI_OnLoad/RegisterNatives。
9. .so 分析：file "$SO" 确认 ABI（ARM64/x86 可能不同），Ghidra 载入定位 Java_* 或 JNI_OnLoad；JNIEnv* 首参，GetStringUTFChars/GetByteArrayElements/NewStringUTF；跟踪比较/哈希/异或/解密表，必要时 Frida hook。
10. 重建与验证：干净脚本/补丁，验 transform(input)==target 还是求逆；格式校验/校验和/长度；保存复现步骤与验证命令。
11. 证据：样本哈希、架构/版本、关键函数地址/类名、常量、输入输出、脚本、验证命令；结果写 $OUT。

## 4. 复用边界（相似题怎么套）
- 按本题重读：架构/语言/版本、入口/校验函数、输入格式、常量/密钥/字节序、混淆反调试、目标值、动态工具。
- 变体：纯 C/C++ 按编译器/调用约定，不套 Go 运行时；Java 反序列化/Web 走 Web 卡；APK 纯 Java 校验不一定在 .so；pwn 看内存保护/漏洞原语；只还原算法也要给中间函数、参数、验证向量。

## 5. 常见坑
- 见 flag 字符串就提交（decoy/编码/错误分支）；Go strip 仍留 .gopclntab，混淆/字符串加密隐藏关键字。
- Java 混淆名与逻辑无关，从入口/反射/字符串交叉引用追；嵌套 jar/BOOT-INF/lib 先解包；native 可由 RegisterNatives 动态注册，grep Java_ 为空不代表无 JNI。
- JNI 名含下划线/重载签名，参数类型以 javap -s 为准；APK 多 ABI 行为可能不同。
- 不在本机运行未知样本、不附加非实验进程；dump/hook 要结合静态逻辑并重放验证；反调试拦截先静态定位或隔离模拟，不硬绕过生产保护。
- Ghidra 路径以材料实际为准；工具失败换 GoReSym/javap/CFR，不声称没运行过的输出。

## 6. 检索关键词（本仓库）
- search_skill("Go Java JNI 逆向 Ghidra javap CFR APK .so")、search_skill("Go 二进制 go version -m gopclntab main.main")、search_knowledge("Go 逆向 Ghidra gopclntab")
- search_knowledge("JNI 逆向 javap RegisterNatives")、search_knowledge("Java 反编译 CFR jadx 混淆")、playbook xinchuang/04-go-jni-java-reverse.md；
    skill reverse/SKILL.md、crypto/SKILL.md。
