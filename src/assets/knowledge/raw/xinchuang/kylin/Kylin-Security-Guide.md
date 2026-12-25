# 银河麒麟高级服务器操作系统 V10 SP3 2403

安全指南

麒麟软件有限公司

2024 年 3 月

## 目录

1. 摘要 ..... 1  
2. 安装麒麟安全增强组件 ..... 1  
3. 开启麒麟安全 ..... 5  
4. 关闭麒麟安全 ..... 10  
5. 安装 PKS 组件 ..... 12  
6. SELinux ..... 15  
    6.1. SELinux 状态和模式的更改 ..... 16  
    6.2. 切换到 permissive 模式 ..... 16  
    6.3. 切换到 enforcing 模式 ..... 17  
    6.4. 在之前禁用的系统中启用 SELinux 安全机制 ..... 17  
    6.5. 禁用 SELinux 安全机制 ..... 19  
    6.6. 在引导时更改 SELinux 模式 ..... 22  
    6.7. 切换 ukmls/ukmcs/targeted 策略 ..... 22  
    6.8. 查看标记命令 ..... 24  
    6.9. 修改标记命令 ..... 24  
    6.10. 用户、角色和域的关系 ..... 25  
7. KySEC 安全机制 ..... 26  
    7.1. KySEC 状态设置 ..... 27  
    7.1.1 查看 KySEC 安全状态 ..... 27

7.1.2 设置 KySEC 安全机制状态为宽松模式：.....27  
7.1.3 设置 KySEC 安全机制状态为强制模式：.....27  
7.1.4 通过命令临时设置 KySEC 安全机制状态：.....27  
7.1.5 在开机启动时临时设置 KySEC 安全机制状态：.....28  
7.2 执行控制.....30  
7.2.1 开启执行控制安全状态.....30  
7.2.2 关闭执行控制安全状态.....30  
7.2.3 添加可执行程序的执行权限.....30  
7.2.4 取消可执行程序的执行权限.....30  
7.2.5 举例.....30  
7.3 文件保护功能.....34  
7.3.1 开启文件保护.....34  
7.3.2 关闭文件保护.....34  
7.3.3 添加文件保护.....35  
7.3.4 取消文件保护.....35  
7.3.5 举例.....35  
7.4 模块防卸载.....36  
7.4.1 开启模块防卸载.....36  
7.4.2 关闭模块防卸载.....36  
7.4.3 保护模块防卸载.....36  
7.4.4 取消保护模块防卸载.....36

7.4.5 举例 ..... 36  
7.5. 进程防杀功能 ..... 39  
7.5.1 开启进程防杀 ..... 39  
7.5.2 关闭进程防杀 ..... 40  
7.5.3 保护进程防杀 ..... 40  
7.5.4 取消保护进程防杀 ..... 40  
7.5.5 举例 ..... 40  
7.6. 联网管控功能 ..... 43  
7.6.1 开启联网管控 ..... 43  
7.6.2 关闭联网管控 ..... 43  
7.6.3 禁止软件联网 ..... 43  
7.6.4 允许软件联网 ..... 43  
7.6.5 举例 ..... 44  
8. 三权分立机制 ..... 46  
8.1. 三权用户图形管理 ..... 46  
8.2. 三权用户命令集 ..... 48  
8.3. 启用三权分立 ..... 50  
8.4. 关闭三权分立 ..... 51  
9. 安全加固 ..... 53  
10. 数据隔离保护机制 ..... 54  
10.1. 开启文件保护箱机制 ..... 54

10.1.1 系统已安装安全组件下启用文件保护箱 ..... 54  
10.1.2 仅安装保护箱组件的开启方式 ..... 55  
10.1.3 在引导时开启文件保护箱 ..... 56  
10.2. 关闭文件保护箱 ..... 57  
10.2.1 系统已安装安全组件下的关闭文件保护箱 ..... 57  
10.2.2 仅安装保护箱组件的关闭方式 ..... 57  
10.2.3 在引导时关闭文件保护箱 ..... 59  
10.3. boxadm 的使用方法 ..... 60  
11. USB 设备管控 ..... 60  
11.1 用法 ..... 60  
11.2 示例 ..... 61  
12. 安全启动 ..... 65  
13. 可信启动 ..... 70  
13.1 设置开关状态 ..... 70  
13.1.1 设置可信启动状态为 on ..... 71  
13.1.2 设置可信启动状态为 off ..... 71  
13.2 更新基准库 ..... 71  
13.2.1 全量更新 ..... 71  
13.2.2 更新指定文件 ..... 71  
13.3 新增文件纳入可信启动基准库 ..... 71  
13.4 移除已纳入可信启动基准库的文件 ..... 71

13.5 指定可信根设备 ..... 72  
13.5.1 指定可信根设备（例可信根设备：/dev/tpm0） ..... 72  
13.6 查询可信根信息 ..... 72  
13.7 查询可信报告 ..... 72  
13.7.1 查询全部报告 ..... 72  
13.7.2 查询 BIOS 阶段度量报告 ..... 72  
13.7.3 查询 grub 阶段度量报告 ..... 73  
13.8 安全保护设置 ..... 73  
13.8.1 设置基准库的完整性保护口令 ..... 73  
13.8.2 传入可信根的所有者保护口令（如 TPM 存储 hierarchy 设置了保护口令，开启可信启动功能时需传入） ..... 74  
13.9 PCR：8，9 扩展状态设置 ..... 74  
13.9.1 设置 TPM 为可信根的 PCR 扩展 ..... 74  
13.9.2 设置 PCR 扩展状态为 off ..... 74  
. PKS 组件 ..... 75  
14.1. 可信度量图形工具 ..... 75  
14.1.1 系统信任链 ..... 76  
14.1.2 系统启动度量 ..... 79  
14.1.3 系统启动度量配置 ..... 79  
14.1.4 查看系统启动度量详情 ..... 80  
14.1.5 重新采集基准值 ..... 80

14.2. 可信度量命令行工具 ..... 81  
15. 动态度量 ..... 81  
15.1 用法 ..... 82  
15.1.1 检测环境 ..... 82  
15.1.2 功能开关配置 ..... 84  
15.1.3 查看动态度量策略 ..... 84  
15.1.4 配置动态度量策略 ..... 87  
15.2 示例 ..... 90  
16. 麒麟安全管理工具-安全中心 ..... 92  
17. 麒麟文件保护箱 ..... 93  
18. 日志查看器 ..... 94  
19. 安全功能配置 ..... 94  
19.1 UID 唯一性增强 ..... 94  
19.1.1 功能 ..... 94  
19.1.2 用法 ..... 94  
19.1.3 示例 ..... 95  
19.2 PAM 配置国密 ..... 95  
19.3 ssh 国密配置 ..... 95  
19.3.1 功能 ..... 95  
19.3.2 用法 ..... 96  
19.3.3 示例 ..... 98

19.4 密码回文和相似性 ..... 99  
  
19.4.1 功能 ..... 100  
  
19.4.2 用法 ..... 100  
  
19.4.3 示例 ..... 100  
  
19.5 security.kysec 文件属性 ..... 100  
  
19.5.1 功能 ..... 100  
  
19.5.2 用法 ..... 100  
  
19.5.3 示例 ..... 101

### 1. 摘要

本书帮助用户和管理员学习保护服务器免受本地和远程入侵、利用和恶意活动的流程和实践。

本文档侧重于银河麒麟高级服务器 V10 SP3 2403，介绍系统下如何配置 SELinux、KYSEC、三权分立、数据隔离保护等安全功能。

通过拥有正确的管理知识、对安全的重视及相关的工具，Linux 系统可以完全正常工作，并防止大多数安全入侵和攻击。

### 2. 安装麒麟安全增强组件

麒麟安全增强组件包括 KySEC, SELinux, BOX, AppArmor。其中 KySEC 具备执行管控，应用联网管控，进程防杀死，文件保护，模块防卸载，三权分立等安全功能子模块。

麒麟安全增强组件可以通过以下几种方式安装: 系统安装时选择安装麒麟安全增强组件、系统安装后使用在线仓库源安装、系统安装后使用光盘源安装。安装方法如下：

系统安装时选择“麒麟安全增强工具”组件，如下图：

基础设施服务器

集成的易于管理的服务器。

调试工具

调试行为异常程序以及诊断性能问题的工具。

虚拟化主机

最小虚拟化主机。

带 UKUI GUI 的服务器

带有用于操作网络基础设施服务 UKUI GUI 的服务器。

无图形终端系统管理工具

用于管理无图像终端系统的工具。

![](https://aka.doubaocdn.com/s/Xf2DCuRwew)☐ 开发工具

基本开发环境。

## 系统安装后使用源安装：

1. 执行 yum makecache，确认可以访问到源

![](https://aka.doubaocdn.com/s/0Vf22oNkiZ)2. 执行 yum grouplist，确认组件 “麒麟安全增强工具” 可以安装

![](https://aka.doubaocdn.com/s/8DXt2uh3HX)3. 执行 yun groupinstall，安装 “麒麟安全增强工具”，按 y 确认安装



| [root@localhost \~]# yum groupinstall 麒麟安全增强工具 | | | | | |
|---|---|---|---|---|---|
| Last metadata expiration check: 0:04:43 ago on 2024年03月14日 星期四 11时11分12秒. | | | | | |
| Dependencies resolved. | | | | | |
| Package | Arch | Version | Repository | Size |  |
| Installing group/module packages: | | | | | |
| box-manager | x86_64 | 3.1.3-1.se.09.ky10 | Security | 7.7 M |  |
| box-utils | x86_64 | 4.0.3-1.se.04.ky10 | Security | 28 K |  |
| chpolicy | x86_64 | 1.0.0-3.sk13.se.10.ky10 | Security | 11 K |  |
| ksc-defender | x86_64 | 1.0.1-5kord.se.24.ky10 | Security | 13 M |  |
| kysec-daemon | x86_64 | 1.1.1-01.se.18.ky10 | Security | 285 K |  |
| kysec-sync-daemon | x86_64 | 1.1.1-01.se.08.ky10 | Security | 55 K |  |
| kysec-utils | x86_64 | 3.4.1-01.se.24.ky10 | Security | 76 K |  |
| kyseclog-daemon | x86_64 | 1.1.1-01.se.07.ky10 | Security | 16 K |  |
| kytrust-bima | x86_64 | 2.0.14-07.ky10 | Security | 73 K |  |
| libboxl | x86_64 | 4.0.3-1.se.04.ky10 | Security | 37 K |  |
| libkysec-extend | x86_64 | 3.4.1-01.se.24.ky10 | Security | 80 K |  |
| libkysecwhlist | x86_64 | 3.4.1-01.se.24.ky10 | Security | 54 K |  |
| libkytrusted-security | x86_64 | 1.0.1-08.ky10 | Security | 65 K |  |
| libpam-kysec | x86_64 | 3.4.1-01.se.24.ky10 | Security | 34 K |  |
| libsecurity-conf | x86_64 | 1.2.1-se.03.ky10 | Security | 16 K |  |
| libslinux-ruby | x86_64 | 3.1-7.se.03.ky10 | Security | 47 K |  |
| libtcmalg | x86_64 | 1.0-se.04.ky10 | Security | 58 K |  |
| python2-liblinux | x86_64 | 3.1-7.se.03.ky10 | Security | 160 K |  |
| python2-libsemanage | x86_64 | 3.1-3.se.02.ky10 | Security | 70 K |  |
| security-reinforce | x86_64 | 1.1.0-10.ky10 | Security | 1.0 M |  |
| security-switch | x86_64 | 1.3.1-1.se.04.ky10 | Security | 28 K |  |
| seltux-policy-ukmcs | noarch | 3.14.2-81.se.29.06.ky10 | Security | 5.6 M |  |
| setools | x86_64 | 4.3.0-4.ky10 | Security | 7.5 K |  |
| setools-console | x86_64 | 4.3.0-4.ky10 | Security | 20 K |  |
| trousers-tcm | x86_64 | 0.3.15-05.ky10 | Security | 274 K |  |
| trousers-tcm-tools | x86_64 | 1.3.4-06.ky10 | Security | 181 K |  |
| Installing dependencies: | | | | | |
| authselect-compat | x86_64 | 1.2.1-2.p01.ky10 | Security | 32 K |  |
| ecryptfs-utils | x86_64 | 111-5.p01.ky10 | Security | 159 K |  |
| ecryptfs-utils-python | x86_64 | 111-5.p01.ky10 | Security | 18 K |  |
| glib | x86_64 | 1:1.2.10-57.ky10 | Security | 133 K |  |
| grub2-efi-x64-modules | noarch | 1:2.04-37.p08.se.06.ky10 | Security | 1.3 M |  |
| grub2-efi-x64-trust-measure-modules | noarch | 1:2.04-37.p08.se.06.ky10 | Security | 40 K |  |
| gtk+ | x86_64 | 1:1.2.10-90.ky10 | Security | 703 K |  |
| json-c-devel | x86_64 | 0.15-6.ky10 | Security | 34 K |  |
| libcurl-devel | x86_64 | 7.71.1-32.ky10 | Security | 162 K |  |
| libksdk-module-authorize | x86_64 | 1.0.0-02.ky10 | Security | 18 K |  |
| libksec-module-authorize | x86_64 | 1.0.0-1.se.04.ky10 | Security | 20 K |  |
| openpgm | x86_64 | 5.2.122-16.ky10 | Security | 169 K |  |
| pkcs11-helper | x86_64 | 1.25.1-1.ky10 | Security | 59 K |  |
| tpm2-tss-devel | x86_64 | 3.0.3-2.p01.ky10 | Security | 57 K |  |
| zeromq | x86_64 | 4.1.7-2.ky10 | Security | 190 K |  |
| Installing Groups: | | | | | |
| Kylin Security Enhance | | | | | |
| Transaction Summary | | | | | |
| Install 41 Packages | | | | | |
| Total size: 32 M | | | | | |
| Installed size: 280 M | | | | | |
| Is this ok [y/N]: ☐ | | | | | |

系统安装后使用光盘安装：

在终端中执行以下命令

1. 执行 lsblk，确认光盘挂载路径

![](https://aka.doubaocdn.com/s/8GaJVk1y5L)2. 执行 mv /etc/yum.repos.d/kylin_x86_64.repo{.,bak},备份源文件（如果是其他架构，则按实际情况更改“kylin_x86_64.repo”，例如是

[root@localhost ~]# yum groupinstall 麒麟安全增强工具

Last metadata expiration check: 0:04:43 ago on 2024年03月14日 星期四 11时11分12秒.

Dependencies resolved.

Package<fcel>Arch<fcel>Version<fcel>Repository<fcel>Size<nl><fcel>Installing group/module packages:<lcel><lcel><lcel><nl><fcel>box-manager<fcel>x86_64<fcel>3.1.3-1.se.09.ky10<fcel>Security 7.7 M<nl><fcel>box-utils<fcel>x86_64<fcel>4.0.3-1.se.04.ky10<fcel>Security 28 k<nl><fcel>chpolicy<fcel>x86_64<fcel>1.0.0-3.skl3.se.10.ky10<fcel>Security 11 k<nl><fcel>ksc-defender<fcel>x86_64<fcel>1.0.1-5kord.se.24.ky10<fcel>Security 13 M<nl><fcel>kysec-daemon<fcel>x86_64<fcel>1.1.1-01.se.18.ky10<fcel>Security 285 k<nl><fcel>kysec-sync-daemon<fcel>x86_64<fcel>1.1.1-01.se.08.ky10<fcel>Security 55 k<nl><fcel>kysec-utils<fcel>x86_64<fcel>3.4.1-01.se.24.ky10<fcel>Security 76 k<nl><fcel>kyseclog-daemon<fcel>x86_64<fcel>1.1.1-01.se.07.ky10<fcel>Security 16 k<nl><fcel>kytrust-bima<fcel>x86_64<fcel>2.0.14-07.ky10<fcel>Security 73 k<nl><fcel>libbox1<fcel>x86_64<fcel>4.0.3-1.se.04.ky10<fcel>Security 37 k<nl><fcel>libkysec-extend<fcel>x86_64<fcel>3.4.1-01.se.24.ky10<fcel>Security 80 k<nl><fcel>libkysecwhlist<fcel>x86_64<fcel>3.4.1-01.se.24.ky10<fcel>Security 54 k<nl><fcel>libkytrusted-security<fcel>x86_64<fcel>1.0.1-08.ky10<fcel>Security 65 k<nl><fcel>libpam-kysec<fcel>x86_64<fcel>3.4.1-01.se.24.ky10<fcel>Security 34 k<nl><fcel>libsecurity-conf<fcel>x86_64<fcel>1.2-1.se.03.ky10<fcel>Security 16 k<nl><fcel>libselinux-ruby<fcel>x86_64<fcel>3.1-7.se.03.ky10<fcel>Security 47 k<nl><fcel>libtcmalg<fcel>x86_64<fcel>1.0-se.04.ky10<fcel>Security 58 k<nl><fcel>python2-libslinux<fcel>x86_64<fcel>3.1-7.se.03.ky10<fcel>Security 160 k<nl><fcel>python2-libsemanage<fcel>x86_64<fcel>3.1-3.se.02.ky10<fcel>Security 70 k<nl><fcel>security-reinforce<fcel>x86_64<fcel>1.1.0-10.ky10<fcel>Security 1.0 M<nl><fcel>security-switch<fcel>x86_64<fcel>1.3.1-1.se.04.ky10<fcel>Security 28 k<nl><fcel>linux-policy-ukmcs<fcel>noarch<fcel>3.14.2-81.se.29.06.ky10<fcel>Security 5.6 M<nl><fcel>setools<fcel>x86_64<fcel>4.3.0-4.ky10<fcel>Security 7.5 k<nl><fcel>setools-console<fcel>x86_64<fcel>4.3.0-4.ky10<fcel>Security 20 k<nl><fcel>trousers-tcm<fcel>x86_64<fcel>0.3.15-05.ky10<fcel>Security 274 k<nl><fcel>trousers-tcm-tools<fcel>x86_64<fcel>1.3.4-06.ky10<fcel>Security 181 k<nl><fcel>Installing dependencies:<lcel><lcel><lcel><nl><fcel>authselect-compat<fcel>x86_64<fcel>1.2.1-2.p01.ky10<fcel>Security 32 k<nl><fcel>ecryptfs-utils<fcel>x86_64<fcel>111-5.p01.ky10<fcel>Security 159 k<nl><fcel>ecryptfs-utils-python<fcel>x86_64<fcel>111-5.p01.ky10<fcel>Security 18 k<nl><fcel>glib<fcel>x86_64<fcel>1:1.2.10-57.ky10<fcel>Security 133 k<nl><fcel>grub2-efi-x64-modules<fcel>noarch<fcel>1:2.0.4-37.p08.se.06.ky10<fcel>Security 1.3 M<nl><fcel>grub2-efi-x64-trust-measure-modules<fcel>noarch<fcel>1:2.0.4-37.p08.se.06.ky10<fcel>Security 40 k<nl><fcel>gtk+<fcel>x86_64<fcel>1:1.2.10-90.ky10<fcel>Security 703 k<nl><fcel>json-c-devel<fcel>x86_64<fcel>0.15-6.ky10<fcel>Security 34 k<nl><fcel>libcurl-devel<fcel>x86_64<fcel>7.71.1-32.ky10<fcel>Security 162 k<nl><fcel>libkysdk-module-authorize<fcel>x86_64<fcel>1.0.0-02.ky10<fcel>Security 18 k<nl><fcel>libkysec-module-authorize<fcel>x86_64<fcel>1.0.0-1.se.04.ky10<fcel>Security 20 k<nl><fcel>openpgm<fcel>x86_64<fcel>5.2.122-16.ky10<fcel>Security 169 k<nl><fcel>pkcs11-helper<fcel>x86_64<fcel>1.25.1-1.ky10<fcel>Security 59 k<nl><fcel>tpm2-tss-devel<fcel>x86_64<fcel>3.0.3-2.p01.ky10<fcel>Security 57 k<nl><fcel>zeromq<fcel>x86_64<fcel>4.1.7-2.ky10<fcel>Security 190 k<nl><fcel>Installing Groups:<lcel><lcel><lcel><nl><fcel>Kylin Security Enhance<lcel><lcel><lcel><nl><fcel>Transaction Summary<lcel><lcel><lcel><nl><fcel>Install 41 Packages<lcel><lcel><lcel><nl><fcel>Total size: 32 M<lcel><lcel><lcel><nl><fcel>Installed size: 280 M<lcel><lcel><lcel><nl><fcel>Is this ok [y/N]: ☐<lcel><lcel><lcel><nl><fcel>带 UKUI GUI 的服务器<lcel><lcel><lcel><nl><fcel>Installed Groups:<lcel><lcel><lcel><nl><fcel>容器管理<lcel><lcel><lcel><nl><fcel>无图形终端系统管理工具<lcel><lcel><lcel><nl><fcel>Available Groups:<lcel><lcel><lcel><nl><fcel>安全套件SDK<lcel><lcel><lcel><nl><fcel>麒麟安全增强工具<lcel><lcel><lcel><nl><fcel>开发工具<lcel><lcel><lcel><nl><fcel>传统 UNIX 兼容性<lcel><lcel><lcel><nl><fcel>科学记数法支持<lcel><lcel><lcel><nl><fcel>安全性工具<lcel><lcel><lcel><nl><fcel>系统工具<lcel><lcel><lcel><nl><fcel>智能卡支持<lcel><lcel><lcel><nl><fcel>Man 手册<lcel><lcel><lcel><nl>

aarch64 架构的话，就改成 “kylin_aarch64.repo”

3. 执行 vi /etc/yum.repos.d/kylin_x86_64.repo，创建源文件，并写入以下内容：

[Security]
name = Security
baseurl = file:///run/media/root/Kylin-Server-10/
gpgcheck = 0
enabled = 1

4. 执行 yum makecache，确认可以访问光盘源

5. 执行 yum grouplist，确认组件 “麒麟安全增强工具” 可以安装

6. 执行 yum groupinstall，安装 “麒麟安全增强工具”，按 y 确认

如果在安装时选择了 “最小安装”，则使用以下步骤进行安装 “麒麟安全增强组件”：

1. 安装安全组件：

