# AWD 信创专项（Ollama / TongWeb / 达梦 / 麒麟）

## 适用特征

- AWD/靶场环境含信创组件：Ollama、TongWeb、达梦、麒麟/openEuler。
- 需要快速检查未授权、弱口令、反序列化、加固。
- 默认只检查；fix 前备份。

## Ollama 未授权

```bash
curl -s http://target:11434/api/tags
curl -s http://target:11434/api/version
```

- 未授权可 list/pull/delete 模型；可能读到模型/配置。
- 检查是否暴露公网/内网；限制监听/加认证/防火墙。
- 参考 `src/assets/playbooks/ai/05-ai-infra-cve.md`。

## TongWeb / TongHttpServer

```bash
curl -i http://target:8080/
curl -i http://target:8080/console
curl -i http://target:8080/service
```

- 控制台弱口令/`/service` 反序列化（CommonsBeanutils1）。
- TongHttpServer 版本/通告（HTTP2/TLS/rewrite）。
- 参考 `src/assets/playbooks/xinchuang/09-domestic-middleware.md`。

## 达梦 DM8

- 默认账号：SYSDBA/SYSSSO/SYSAUDITOR。
- 检查：弱口令、`PWD_POLICY`、`UTL_FILE`、端口 5236、备份文件。
- 参考 `src/assets/playbooks/xinchuang/08-domestic-database.md`。

## 麒麟/openEuler 加固

- `security-switch`/`security-reinforce`（麒麟）。
- SSH/账号/SUID/cron/服务/防火墙。
- 参考 `src/assets/playbooks/xinchuang/01-kylin-openeuler-hardening.md`。

## AWD 处置顺序

1. 先保服务/备份。
2. 查未授权/弱口令（Ollama/TongWeb/达梦）。
3. 查 WebShell/反序列化入口。
4. 加固/改口令/关入口。
5. 批量读 flag/提交（`awd/03-batch-flag.md`）。

## 判据/分支

| 现象 | 下一步 |
|---|---|
| Ollama 未授权 | 读模型/限制访问 |
| TongWeb `/service` 暴露 | 查反序列化/关入口 |
| 达梦默认口令 | 登录查权限/改口令 |
| 麒麟安全未开 | `security-switch`/加固 |
| 服务异常 | 备份/回滚/查日志 |

## 参考

- `src/assets/playbooks/awd/01-opening-defense.md`
- `src/assets/playbooks/xinchuang/01/08/09`
- `src/assets/playbooks/ai/05-ai-infra-cve.md`
