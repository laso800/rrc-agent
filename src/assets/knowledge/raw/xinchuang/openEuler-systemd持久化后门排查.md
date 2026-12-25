# openEuler / Linux：systemd 持久化后门排查

适用：信创安全场景「openEuler 发现异常 systemd 持久化 unit 定位」；应急响应「后门/持久化」。

## 一、systemd 持久化的常见位置
| 位置 | 说明 |
|---|---|
| `/etc/systemd/system/` | 管理员自定义 unit（最常被利用） |
| `/usr/lib/systemd/system/` | 软件包安装的 unit |
| `/run/systemd/system/` | 运行时临时 unit（重启消失，可疑） |
| `/etc/systemd/system/*.wants/` | 启用链接（指向上面 unit） |
| `~/.config/systemd/user/` | 用户级 unit |
| `/etc/cron.d/`、`crontab -l`、`/etc/rc.local` | 常与 systemd 搭配的持久化 |

## 二、快速排查（命令）
```bash
# 1) 看异常/新启服务、定时器
systemctl --failed
systemctl list-units --type=service --state=running
systemctl list-unit-files --state=enabled
systemctl list-timers --all
# 2) 定位某个 unit 的真实文件与启动命令
systemctl cat <unit>              # 打印 unit 内容与路径
systemctl show <unit> -p FragmentPath,ExecStart,UnitFileState,ActiveState
# 3) 找最近修改/可疑 ExecStart
find /etc/systemd/system /usr/lib/systemd/system /run/systemd/system -maxdepth 2 \
     \( -name '*.service' -o -name '*.timer' -o -name '*.socket' \) -mtime -7 -ls 2>/dev/null
grep -RIlE 'ExecStart=.*(curl|wget|bash -c|sh -c|/tmp/|/dev/shm|base64|python|perl|nc )' \
     /etc/systemd/system /usr/lib/systemd/system /run/systemd/system 2>/dev/null
find /etc/systemd/system -type l -ls     # .wants 链接
# 4) 看该服务日志与进程
journalctl -u <unit> --no-pager | tail -50
systemctl status <unit> --no-pager
ps -ef --forest | grep -A3 -B1 <ExecStart 里的脚本名>
```
**可疑特征**：unit 名随机/伪装（如 `systemd-update.service`、`kworker.service`）；`ExecStart` 指向 `/tmp`、`/dev/shm`、`/var/tmp`、`/home` 下脚本；命令里含 base64/curl/wget/nc/bash -c；描述为空或伪装成内核线程；`[Install] WantedBy=multi-user.target` 自启；`Restart=always`；短周期 timer；创建时间与入侵时间吻合。

## 三、处置步骤（留证优先）
1. **留证**：`systemctl cat <unit> > /tmp/quarantine/<unit>.txt`；复制 unit 文件与 `ExecStart` 指向的脚本、二进制到隔离目录，`sha256sum`；记录 `stat` 时间、`systemctl show`、`journalctl -u <unit>` 输出（必要时截图）。
2. 停用：`systemctl disable --now <unit>`（timer 同时 `systemctl disable --now <unit>.timer`）；若服务反复拉起，先停其父/定时器。
3. 隔离文件：移动到 `/tmp/quarantine/`（或只读隔离），不要直接删除；分析脚本内容、C2 地址、下载来源。
4. 排查同源持久化：`crontab -l`、`/etc/cron.*`、`/etc/rc.local`、`~/.bashrc`、`authorized_keys`、`/etc/ld.so.preload`、`/etc/profile.d/*`、其他 systemd unit。
5. 清除后 `systemctl daemon-reload`，复核 `list-unit-files --state=enabled`、`--failed`、`journalctl` 无再拉起；视情况重置凭据与阻断 C2。

## 四、答题要点
先枚举 enabled/running/timers + 近期修改 unit；用 `systemctl cat`/`show` 定位 `FragmentPath` 和 `ExecStart`；核对可疑特征（/tmp、base64、短 timer）；留证→disable --now→隔离→横向排查→复核。
