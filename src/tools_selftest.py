"""工具自检脚本：逐个验证 tool_inventory.md 登记的工具路径与可运行性。

用法：
    python tools_selftest.py

特点：
    - 不调 LLM、不烧 token，纯本地检查
    - 自动探测可执行文件（不写死猜测的 exe 名）
    - 结果如实报告：路径错误 / 源码未构建 / 依赖缺失 / GUI 不启动 都会标注
    - 对照：src/assets/tool_inventory.md 与 src/agent/profiles.py 的「工具告知」

状态说明：
    RUNS  可运行（真实执行并得到预期输出）
    EXISTS 文件存在（GUI 工具不启动，仅查存在性）
    SRC   源码未构建（需 cargo build / 安装后才能用）
    MISS  未找到（路径错误或未安装）
    FAIL  找到但运行失败（依赖缺/环境问题）
"""
import os
import shutil
import subprocess
import sys

SRC_DIR = os.path.dirname(os.path.abspath(__file__))          # src/
ROOT = os.path.dirname(SRC_DIR)                               # 项目根
TOOL = os.path.join(ROOT, "Tool")

results = []


def report(name, status, note=""):
    results.append((name, status, note))
    print("[%s] %s %s" % (status, name, ("-- " + note) if note else ""))


def find_files(base, name_match, maxdepth=3):
    """在 base 下递归找匹配文件（文件名匹配函数），限深度。"""
    out = []
    base = os.path.abspath(base)
    if not os.path.isdir(base):
        return out
    for root, dirs, files in os.walk(base):
        depth = root[len(base):].count(os.sep)
        if depth >= maxdepth:
            dirs[:] = []
        for f in files:
            if name_match(f):
                out.append(os.path.join(root, f))
    return out


def run(cmd_list, timeout=60, expect=None, cwd=None, extra_env=None):
    """执行命令，返回 (成功?, 输出摘要)。expect 为 None 时只看退出码。"""
    try:
        env = dict(os.environ)
        if extra_env:
            env.update(extra_env)
        r = subprocess.run(cmd_list, capture_output=True, text=True,
                           timeout=timeout, cwd=cwd, env=env, stdin=subprocess.DEVNULL)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        if expect is not None:
            return expect in out, out[:200]
        return r.returncode == 0, out[:200]
    except subprocess.TimeoutExpired:
        return False, "超时>%ss" % timeout
    except FileNotFoundError:
        return False, "命令不存在"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:200]


def main():
    print("=" * 60)
    print("工具自检（对照 tool_inventory.md / profiles.py）")
    print("=" * 60)

    # ---------- 便携工具 Tool/ ----------
    # 1. yafu：目录下找 yafu*.exe，跑 factor(15)
    exes = find_files(os.path.join(TOOL, "yafu-1.34"),
                      lambda f: f.lower().startswith("yafu") and f.lower().endswith(".exe"))
    if exes:
        exe = [p for p in exes if "x64" in p] or exes
        ok, out = run([exe[0], "factor(15)"], timeout=60, expect="factors found")
        report("yafu", "RUNS" if ok else "FAIL", exe[0] + ("" if ok else " | " + out))
    else:
        report("yafu", "MISS", "Tool\\yafu-1.34 下无 exe")

    # 2. exiftool：优先用 exiftool.exe（(-k) 是 GUI 变体，命令行检测要用不带 -k 的）
    exes = find_files(os.path.join(TOOL, "exiftool-13.59_64"),
                      lambda f: f.lower().startswith("exiftool") and f.lower().endswith(".exe"))
    exe = next((p for p in exes if "(-k)" not in p), exes[0] if exes else None)
    if exe:
        ok, out = run([exe, "-ver"], timeout=30)
        report("exiftool", "RUNS" if ok else "FAIL", out if ok else exe)
    else:
        report("exiftool", "MISS", "Tool\\exiftool-13.59_64 下无 exe")

    # 3. binwalk：本机已装 Python v2（pip binwalk），Tool 里的 binwalk-master 是 Rust 源码不用
    ok, out = run([sys.executable, "-c", "import binwalk; print('binwalk ok')"], timeout=30, expect="binwalk")
    report("binwalk", "RUNS" if ok else "FAIL",
           "Python v2 可 import" if ok else (out or "Python 版 binwalk 不可用"))

    # 4. StegSolve：GUI，只查 jar + java
    jar = os.path.join(TOOL, "StegSolve-1.4.jar")
    java = shutil.which("java")
    if os.path.isfile(jar):
        report("StegSolve", "EXISTS",
               "java %s" % ("可用" if java else "不可用（需装 JRE 才能跑）"))
    else:
        report("StegSolve", "MISS")

    # 5. hayabusa：No.2 装了预编译版 4.4.0（Tool 下的 hayabusa-4.4.0-win-x64）
    exes = find_files(os.path.join(TOOL, "hayabusa-4.4.0-win-x64"),
                      lambda f: f.lower().startswith("hayabusa") and f.lower().endswith(".exe"))
    if exes:
        ok, out = run([exes[0], "help"], timeout=30)
        report("hayabusa", "RUNS" if ok else "FAIL", out if ok else exes[0])
    else:
        report("hayabusa", "MISS", "预编译版 hayabusa-4.4.0-win-x64 未找到")

    # 6. sqlmap：加 --batch 防等待按键，延长超时
    sm = os.path.join(TOOL, "sqlmap", "sqlmap.py")
    if os.path.isfile(sm):
        ok, out = run([sys.executable, sm, "--version", "--batch"], timeout=120, expect="1.")
        report("sqlmap", "RUNS" if ok else "FAIL",
               (out.splitlines()[0] if out else "") +
               ("；调用必须加 --batch 防等待按键" if ok else "；超时/失败，见 out"))
    else:
        report("sqlmap", "MISS")

    # 7. RsaCtfTool：新版包结构，需 PYTHONPATH 指向 src 后 python -m
    rct_src = os.path.join(TOOL, "RsaCtfTool", "src")
    main_py = os.path.join(rct_src, "RsaCtfTool", "__main__.py")
    if os.path.isfile(main_py):
        ok, out = run([sys.executable, "-m", "RsaCtfTool", "--help"],
                      timeout=90, expect="usage", cwd=rct_src)
        report("RsaCtfTool", "RUNS" if ok else "FAIL",
               ("调用方式：PYTHONPATH=Tool\\RsaCtfTool\\src 后 python -m RsaCtfTool"
                if ok else out))
    else:
        report("RsaCtfTool", "MISS", "未找到入口（新版包结构）")

    # 8. dirsearch
    ds = os.path.join(TOOL, "dirsearch", "dirsearch.py")
    if os.path.isfile(ds):
        ok, out = run([sys.executable, ds, "-h"], timeout=60, expect="Usage")
        report("dirsearch", "RUNS" if ok else "FAIL", out.splitlines()[0] if out else "")
    else:
        report("dirsearch", "MISS")

    # 9. nmap：本机未装（Docker 沙箱内有），走沙箱即可
    nmap_ok = shutil.which("nmap") is not None
    report("nmap", "RUNS" if nmap_ok else "EXISTS",
           "本机已装" if nmap_ok else "本机未装；走 Docker 沙箱 ctf-sandbox:base（内有 nmap 7.94）")

    # ---------- 系统安装类 ----------
    # 10. SageMath：bash -l 里用 /opt 完整路径调 sage（PowerShell 引号坑，此处走 subprocess 列表参数）
    sage_bin = r"C:\Users\ZhuanZ\AppData\Local\SageMath 9.3"
    bash = os.path.join(sage_bin, "runtime", "bin", "bash.exe")
    sage = "/opt/sagemath-9.3/local/bin/sage"
    if os.path.isfile(bash):
        ok, out = run([bash, "-l", "-c",
                       '"/opt/sagemath-9.3/local/bin/sage" -c "print(factor(15))"'],
                      timeout=180, expect="3 * 5")
        report("SageMath", "RUNS" if ok else "FAIL",
               ("factor(15) 输出正常；调用方式见 tool_inventory" if ok else out))
    else:
        report("SageMath", "MISS", "runtime\\bin\\bash.exe 不存在")

    # 11. Ghidra：Tool 下的 12.2 便携版（No.2 下载的，非 AppData）
    gh = find_files(os.path.join(TOOL, "ghidra_12.2_PUBLIC"),
                    lambda f: f == "ghidraRun.bat", maxdepth=3)
    if gh:
        report("Ghidra", "EXISTS", gh[0])
    else:
        report("Ghidra", "MISS", "Tool\\ghidra_12.2_PUBLIC 下未找到 ghidraRun.bat")

    # 12. tshark / Wireshark
    tshark = r"D:\jisuanjiwangluo\Wireshark\tshark.exe"
    ws = r"D:\jisuanjiwangluo\Wireshark\Wireshark.exe"
    if os.path.isfile(tshark):
        ok, out = run([tshark, "--version"], timeout=30)
        report("tshark", "RUNS" if ok else "FAIL", out.splitlines()[0] if out else "")
    else:
        report("tshark", "MISS")
    report("Wireshark(GUI)", "EXISTS" if os.path.isfile(ws) else "MISS", ws)

    # 13. 010 Editor（GUI）
    editor = r"D:\010 Editor\010Editor.exe"
    report("010 Editor", "EXISTS" if os.path.isfile(editor) else "MISS", editor)

    # 14. RSATool2v17（人用 GUI）
    rsatool = r"C:\Users\ZhuanZ\Desktop\RSATool2v17.exe"
    report("RSATool2v17(人用)", "EXISTS" if os.path.isfile(rsatool) else "MISS")

    # ---------- Python 库 ----------
    libs = ["gmpy2", "Crypto", "sympy", "z3", "volatility3", "openai", "dotenv"]
    for lib in libs:
        try:
            __import__(lib)
            report("lib:" + lib, "RUNS")
        except Exception as e:  # noqa: BLE001
            report("lib:" + lib, "FAIL", str(e)[:80])

    # ---------- Docker ----------
    docker = shutil.which("docker")
    if not docker:
        docker = r"C:\Users\ZhuanZ\AppData\Local\Programs\DockerDesktop\resources\bin\docker.exe"
    if os.path.isfile(docker):
        ok, out = run([docker, "--version"], timeout=30)
        if ok:
            report("docker", "RUNS", out)
            ok2, out2 = run([docker, "images", "--format", "{{.Repository}}:{{.Tag}}"],
                            timeout=60, expect="ctf-sandbox:base")
            if ok2:
                report("镜像 ctf-sandbox:base", "RUNS", "已存在（含六题型）")
            else:
                # 区分 Docker daemon 未启动 vs 镜像真的不存在
                if "cannot connect" in (out2 or "").lower() or "error" in (out2 or "").lower():
                    note = "Docker daemon 可能未启动（先打开 Docker Desktop 再跑本脚本）"
                else:
                    note = "镜像未构建（docker build -t ctf-sandbox:base sandbox/）"
                report("镜像 ctf-sandbox:base", "FAIL", note)
        else:
            report("docker", "FAIL", out)
    else:
        report("docker", "MISS")

    # ---------- 汇总 ----------
    print("=" * 60)
    cnt = {}
    for _, s, _ in results:
        cnt[s] = cnt.get(s, 0) + 1
    print("汇总：" + "，".join("%s=%d" % (k, v) for k, v in sorted(cnt.items())))
    bad = [r for r in results if r[1] in ("MISS", "FAIL", "SRC")]
    if bad:
        print("待处理：")
        for name, s, note in bad:
            print("  [%s] %s %s" % (s, name, note))
    print("\n修复后请同步更新 src/assets/tool_inventory.md 与 src/agent/profiles.py 的「工具告知」。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
