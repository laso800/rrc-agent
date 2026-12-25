# pwn 题型镜像：base 已有 pwntools/gdb，补充调试辅助工具
FROM ctf-sandbox:base

RUN apt-get update && apt-get install -y --no-install-recommends \
    patchelf strace ltrace \
    && pip3 install --no-cache-dir --break-system-packages -i https://pypi.tuna.tsinghua.edu.cn/simple ropper \
    && rm -rf /var/lib/apt/lists/*
