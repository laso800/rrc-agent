# AWD/CTF 解题沙箱基础镜像
# 用途：为 Agent 提供隔离的解题环境（参照 verialabs/ctf-agent 的 Docker 沙箱）。
# 仅用于授权环境。
#
# 构建：docker build -t ctf-sandbox:base sandbox/
# 六题型按需在基础镜像上扩展（见 README.md 的工具清单）。

FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

# 国内加速：apt 换清华源（非国内环境可删除本行）
RUN sed -i 's@http://archive.ubuntu.com@http://mirrors.tuna.tsinghua.edu.cn@g; s@http://security.ubuntu.com@http://mirrors.tuna.tsinghua.edu.cn@g' /etc/apt/sources.list.d/ubuntu.sources

# 基础工具 + Python
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    python3 python3-pip \
    curl wget git \
    nmap netcat-openbsd \
    binutils file gdb \
    && rm -rf /var/lib/apt/lists/*

# Python 常用 CTF 库
RUN pip3 install --no-cache-dir --break-system-packages -i https://pypi.tuna.tsinghua.edu.cn/simple \
    pwntools pycryptodome requests z3-solver

WORKDIR /workspace

CMD ["/bin/bash"]
