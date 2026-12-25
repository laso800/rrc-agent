# Docker 沙箱说明（基础镜像已构建，六题型镜像已写好）

> 为 Agent 提供隔离的解题环境。**需要先安装 Docker Desktop**（见 `docs/06`），本机装好 Docker 后构建启用。

## 为什么需要沙箱

并行解题时，每题一个独立容器，文件/进程/网络互不污染；且可按题型预装工具。这是 dlongx / verialabs 的成熟做法。

## 构建基础镜像

```bash
cd src
docker build -t ctf-sandbox:base sandbox/
```

## 六题型镜像（已写好 Dockerfile，需时构建）

| 镜像 | 文件 | 补充工具 |
|---|---|---|
| ctf-sandbox:web | `Dockerfile.web` | ffuf、gobuster、sqlmap、nikto、wfuzz、dirb |
| ctf-sandbox:pwn | `Dockerfile.pwn` | patchelf、strace、ltrace、ropper |
| ctf-sandbox:crypto | `Dockerfile.crypto` | sympy、gmpy2（SageMath 太大按需） |
| ctf-sandbox:reverse | `Dockerfile.reverse` | radare2、upx |
| ctf-sandbox:forensics | `Dockerfile.forensics` | binwalk、foremost、sleuthkit、volatility3 |
| ctf-sandbox:misc | `Dockerfile.misc` | steghide、pngcheck、zbar-tools、ffmpeg、imagemagick |

构建（先建 base，再建题型）：
```bash
cd src
docker build -t ctf-sandbox:base sandbox/
docker build -t ctf-sandbox:web -f sandbox/Dockerfile.web sandbox/
# 其余题型同理，把 web 换成 pwn/crypto/reverse/forensics/misc
```

## 如何接入 Agent

两种方式（推荐方式一，符合「少即是多」）：

1. **工具库方式（当前已支持）**：Agent 通过 `run_python` 调用 `agent/awd.py`、`agent/ir.py` 等工具库，无需容器。
2. **沙箱方式（Phase 3 启用）**：把 `run_cmd` 的执行环境切到 Docker 容器内，实现隔离 + 预装工具。

## 国内构建加速（可选）

构建慢时，给 `pip3 install` 和 `apt-get` 加国内镜像：

```dockerfile
RUN pip3 install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple \
    pwntools pycryptodome requests z3-solver
```
