# Tailscale 内网穿透指南（让队友访问你的解题工作台）

日期：2026-11-20（已按实际操作补详细）

---

## 一、原理（30 秒看懂）

Tailscale 是一个"虚拟局域网"工具。你和队友的电脑各装一个客户端、加入同一个虚拟网络后，两台电脑就像插在同一个路由器上，可以用内网 IP 直接互访。

- 流量走 WireGuard **端到端加密**，不经过公网明文。
- **代码和数据始终在你电脑上**，队友只是通过浏览器访问你电脑上跑着的 web 服务，什么都不落到队友机器上。
- 免费 Personal 计划支持 **6 个用户**，足够队友用。

---

## 二、你（服务端）的完整操作

### 第 1 步：安装并登录 Tailscale
1. 打开 https://tailscale.com/download ，下载 Windows 版安装
2. 用邮箱 / Google / GitHub 账号登录
3. 登录成功后会出现一个 "Connect to your tailnet devices" 引导页 → 点 **Close** 关掉即可

### 第 2 步：查看你的 Tailscale IP（队友要靠它访问你）
二选一：
- **方法 A**：点任务栏右下角的 Tailscale 托盘图标（看不到就点 `^` 展开），弹出菜单**顶部**显示你的设备名和 IP，形如 `100.xxx.xxx.xxx`
- **方法 B**：引导页点 **Open local settings**，里面的 "IP address" 字段就是

记下这个 IP，例如 `100.101.102.103`。

### 第 3 步：改 webui 监听地址（关键，不改队友进不来）
`127.0.0.1` 只监听本机回环，Tailscale 的 `100.x.x.x` 访问不进来，必须改成 `0.0.0.0`。

用记事本打开 `D:\Rapid Response Collective Agent\src\.env`，找到：

```ini
WEBUI_HOST=127.0.0.1
```

改成：

```ini
WEBUI_HOST=0.0.0.0
```

保存。

### 第 4 步：启动工作台
```
cd D:\Rapid Response Collective Agent\src
python webui.py
```
控制台应打印：`监听 0.0.0.0 ... 已启用访问口令（WEBUI_TOKEN）`。**这个窗口保持开着。**

### 第 5 步：邀请队友（推荐"设备分享"，只分享这一台机器）
1. 浏览器打开 admin console：https://login.tailscale.com/admin/machines
2. 找到你的这台设备
3. 点设备右侧的 **"…"（三点菜单）→ Share**
4. 选 "Share by email"，输入队友邮箱 → **Send invite**
5. 队友会收到一封 Tailscale 邀请邮件

> 说明：设备分享（node sharing）只会把**这一台机器**分享给队友，对方看不到你 tailnet 里的其他设备，最安全。分享的设备默认"隔离"——队友能主动访问你，但你的机器不能主动连他，正好符合"队友访问 webui"的场景。

---

## 三、队友的操作

1. 打开邀请邮件，点里面的接受链接
2. 用任意方式注册/登录 Tailscale（免费账号即可，不要求和邀请邮箱一致）
3. 接受分享，并安装 Tailscale 客户端
4. 浏览器打开 `http://<你的IP>:18080`（例如 `http://100.101.102.103:18080`）
5. 输入访问口令 → 进入工作台

---

## 四、安全注意事项（必读）

1. **必须设访问口令**：`.env` 里 `WEBUI_TOKEN` 不能为空，否则任何加入你网络的人都能操作你的工作台。
2. **只邀请信任的人**：被分享后，对方能访问你的 web 服务。
3. **可随时收回**：admin console → Machines → 该设备 → Share 对话框里移除该成员即可。
4. **你电脑要在线**：队友访问时，你的电脑必须开着、webui 在跑。
5. **邀请链接像密码一样保管**：拿到链接的人就能连到你这台机器。

---

## 五、常见问题

| 问题 | 解决 |
|---|---|
| 队友打不开 `http://100.x.x.x:18080` | 确认你改了 `WEBUI_HOST=0.0.0.0` 并重启了 webui |
| 队友看到登录页但输口令进不去 | 口令要和你 `.env` 里 `WEBUI_TOKEN` 完全一致 |
| 队友没收到邀请邮件 | 检查垃圾箱；或改用 admin console 里的 "Copy invite link" 手动发链接 |
| Windows 防火墙拦截 | 首次启动 webui 时允许 python 通过"专用网络" |
| 想收回队友访问 | admin console → 该设备的 Share 对话框 → 移除 |
| 看不到托盘里的 Tailscale 图标 | 点任务栏 `^` 展开隐藏图标 |

---

## 六、进阶：不想让队友装 Tailscale？

可用 Cloudflare Tunnel 生成一个 https 链接，队友点开即用（无需装客户端），但**必须配合 Cloudflare Access 加登录**，否则等于把命令执行入口公开到全网。需要时再单独配置。
