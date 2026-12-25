# 信创 Go / JNI / Java 逆向

## 适用特征

- 附件是 Go 二进制、Java jar/class、APK、含 JNI 的 so/dll。
- 题目要求找校验逻辑、密钥、flag、绕过 license/密码。
- 信创样本常见 Go Web、Java 中间件、JNI 校验。

## 前置检查

1. 确认文件类型：`file`、`7z l`、`unzip -l`、`strings`。
2. Go：`go version -m`（若安装 Go）或看 `.gopclntab`/字符串。
3. Java：`jar tf`、`javap -c -p`；APK 用 jadx。
4. JNI：找 `System.loadLibrary`、`native` 方法、对应 `.so`/`.dll`。
5. 在沙箱/副本中分析，不要直接运行未知样本。

## Go 逆向

```bash
strings -n 6 sample | head -100
strings sample | grep -Ei 'flag|pass|key|admin|/api|route|secret'
go version -m sample 2>/dev/null || true
```

- Ghidra 12.2：`Tool\ghidra_12.2_PUBLIC\ghidra_12.2_PUBLIC\ghidraRun.bat`
- 关注：`main.main`、路由注册、`crypto/*`、`encoding/base64`、比较函数。
- Go 字符串常去重/拼接；用交叉引用找使用点。

## Java 逆向

```bash
jar tf app.jar | head -50
javap -classpath app.jar -c -p com.example.Main
```

- 反编译：CFR/Procyon（需安装）或 Ghidra。
- 关注：`main`、`verify`、`check`、`decrypt`、`Base64`、`MessageDigest`、`Cipher`。
- 资源文件：`META-INF`、`application.properties`、`*.xml`、`*.json`。

## JNI / Native

```bash
# 找 native 方法
javap -classpath app.jar -p com.example.Main | grep native
# 找 so/dll
7z l app.apk | findstr /i "\.so"
```

- JNI 函数名：`Java_包名_类名_方法名`。
- 关注：`JNIEnv`、`GetStringUTFChars`、`NewStringUTF`、比较/异或/哈希。
- 先用 Ghidra 找导出符号，再跟调用链。

## 预期输出

- 找到校验函数/密钥/flag；或绕过条件（改返回值/打补丁）。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| Go 符号被 strip | 用字符串/路由/常量定位 |
| Java 混淆 | CFR/Procyon 反编译，找字符串/反射 |
| JNI 校验 | 找 `.so` 导出函数，跟比较逻辑 |
| 有网络请求 | 抓包/看 URL/参数/加密 |
| 有资源加密 | 找解密 key/IV/算法 |

## 常见坑

- 不要直接运行未知样本；用沙箱。
- Go 版本/架构不同，Ghidra 恢复效果不同。
- Java 反射/动态代理会隐藏调用点。
- JNI 参数顺序/签名易错；对照 `javap -s`。

## 参考

- `reference/AI-Security/writeups/数字中国攻防赛-WriteUp.html`（Go/JNI 样题）
- `src/assets/skills/xinchuang/SKILL.md`
- `Tool/ghidra_12.2_PUBLIC/`
