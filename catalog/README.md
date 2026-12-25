# catalog — reference 资料库的「目录结构 + 清单」

`reference/` 全量原始资料库 **5.65 GB / 131,878 个文件 / 15 个顶层集合**，因体量过大**没有上传**。这里只上传索引，让拿到仓库的人知道资料库长什么样、缺什么。

## 文件

- `reference_manifest_20261226.tsv.gz`（1.15 MB，gzip）：全量文件清单，131,878 行（含表头）。列：`path`（相对 reference 的路径）、`size_bytes`、`mtime_epoch`、`mtime`（本地时间）。解压：`tar -xzf` 或 `python -c "import gzip;print(gzip.open('reference_manifest_20261226.tsv.gz','rt',encoding='utf-8').readline())"`。

## 顶层集合

| 集合 | 文件数 | 大小 MB |
|---|---:|---:|
| Items Pending Consolidation | 75637 | 4182.5 |
| AI-Security | 49388 | 1122.2 |
| Security-101-main | 1787 | 247.8 |
| BT-Fly | 66 | 41.0 |
| CHYing-agent | 2912 | 28.7 |
| Des-CTF-Knowledge-main | 1413 | 14.3 |
| XinChuang | 433 | 10.4 |
| CTF_Agent | 217 | 3.9 |
| 网络与信息安全管理员三级 | 3 | 0.4 |
| AWD | 15 | 0.2 |
| 其余 4 个 md | 4 | 0.0 |
| **合计** | **131,878** | **5,651.5** |

## 怎么重建这份清单（手里有 reference/ 的人）

```python
import gzip, os, time
root = "reference"; out = "catalog/reference_manifest.tsv.gz"
with gzip.open(out, "wt", encoding="utf-8", newline="") as g:
    g.write("path\tsize_bytes\tmtime_epoch\tmtime\n")
    for dp, dn, fn in os.walk(root):
        for f in sorted(fn):
            p = os.path.join(dp, f); st = os.stat(p)
            g.write("%s\t%d\t%d\t%s\n" % (os.path.relpath(p, root).replace("\\", "/"), st.st_size, int(st.st_mtime), time.strftime("%Y-%m-%d %H:%M", time.localtime(st.st_mtime))))
```

## 原文内容在哪

- 仓库内**实际可用**的是 `src/assets/` 的精选知识库（knowledge / skills / type_hints / playbooks / payloads / cases，约 47 MB 的 knowledge + 10 MB 其它），已随交付上传。
- 全量 reference 只在本地 `D:\Rapid Response Collective Agent\reference`（另有 `_staging/` 里的中间产物，未上传）。
- 若要把原始资料也共享给别人：不适合 GitHub（单文件 >100MB 要 LFS、仓库总量建议 <5GB）；可放 ModelScope dataset（支持大文件）或网盘/移动硬盘。
