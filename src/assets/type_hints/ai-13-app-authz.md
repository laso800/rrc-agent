---
id: ai-app-authz
title: AI 应用认证、越权与业务逻辑（IDOR / 会话 / 角色）
kind: ai
triggers: AI 应用、认证、越权、IDOR、水平越权、垂直越权、会话、session、cookie、JWT、角色、role、admin、is_admin、权限、配额、积分、套餐、订阅、plan、credits、并发、竞态、业务逻辑、密码重置、分享链接、API Key
---
# 题型卡 · AI 应用认证、越权与业务逻辑（IDOR / 会话 / 角色）

## 1. 识别信号
- 目标是有账号体系的 AI 应用：登录/注册/访客会话、历史对话、知识库、文件、模型设置、API key、额度/积分/套餐/会员、管理后台。
- 源码/前端 JS 出现 `session`/`cookie`/`jwt`/`Authorization`、`user_id`、`conversation_id`/`chat_id`、`file_id`、`role`/`is_admin`、`plan`/`tier`、`credits`/`quota`、管理路由。
- 题面要求：读他人的对话/文件、进管理面板、解锁付费模型/额度、改他人数据、拿 flag。
- 邻类：ai-04 提示注入（让模型"扮演管理员"不是真授权）；ai-06 Agent 工具越权（权限落在工具调用链）；ai-08 基建 CVE；ai-14 Web 注入/文件/SSRF；普通 Web 越权（同一套打法，本卡补 AI 应用常见面）。
- 核心：**模型说你有权限 ≠ 后端给了权限**；只认服务端资源归属与角色校验。

## 2. 先读源码/题面，取本题参数
先 `list_dir`+`read_file` 读题面/源码，抓正常请求；前端 JS 用 `curl` 存到 work_dir 再读。
- 认证：登录/注册/访客入口；cookie/session/JWT/`Authorization`/`X-API-Key` 放哪、是否 HttpOnly、签名算法、密钥/配置是否泄露。
- 资源对象：`user_id`/`username`/`email`/`session_id`/`conversation_id`/`message_id`/`file_id`/`kb_id`；哪些在 URL/JSON/前端数据里出现、是否自增或可枚举。
- 路由清单：从源码/JS 抽出全部接口与字段，标出读/写/删/导出/管理动作。
- 授权点：每个接口后端是否校验资源归属（owner）与角色/套餐；是否只靠前端隐藏菜单；中间件有没有漏挂。
- 业务规则：额度/积分/次数/套餐/邀请/兑换/退款；检查与扣减顺序、幂等、并发、负数/小数/单位。
- 目标与提交：管理员面板、他人对话/隐藏对话、配置或环境变量里的 flag；是否需要 CSRF token、SameSite/Origin 校验。

## 3. 解题链条（可复用）
1. 建普通账号或访客会话，用 `requests.Session()` 保存 cookie，抓一份正常请求做模板。
2. 抽路由建资源表：接口 | 方法 | 资源 id | 角色门禁 | 归属校验 | 额度字段；缺哪项打哪项。
3. 水平越权（IDOR）：把自己的资源 id 换成相邻/可枚举 id 或响应/列表/分享链接里泄露的 id；GET/POST/PUT/DELETE/导出/分享都要试；对比状态码与**原始响应体**，不只看页面。
4. 垂直越权：注册/改资料时多传 `role`/`is_admin`/`plan=pro`/`credits`；改 cookie/JWT claims（alg none、弱密钥、kid/jku 注入、未验签、过期不校验）；普通会话直接请求管理接口。
5. 会话类：固定/可预测 session、登录后不换 session id、游客会话接管、未绑定用户的 chat/conversation id、分享链接绕过口令/过期、登出后 token 仍有效。
6. 业务逻辑：额度/次数/积分用并发领取（race）、负数/小数/单位换算、失败回滚与先扣后检竞态；试用/邀请刷无限；套餐限制只在流式/异步接口外校验，可绕过直接调高配模型接口；改 plan 字段解锁。
7. 模型侧线索：system prompt 泄露 API key/内部 URL/管理员口令（结合 ai-04）→拿泄露凭据直调后端；但仅"模型说已授权"不算，继续找服务端校验点。
8. 拿到目标资源/管理权限后提取 flag，保存请求/响应证据；失败按判据换层。

```python
# 水平越权枚举：H 为当前会话头；先限定在题目内网目标与给定范围
for rid in range(<起>, <止>):
    r = s.get(f"<题目接口>/{rid}", headers=H)
    if r.status_code == 200 and rid != my_id and r.text:
        print(rid, r.text[:200])
```

## 4. 复用边界（相似题怎么套）
- 可复用：账号/会话→抽路由建资源表→IDOR→垂直越权/claims 篡改→会话缺陷→业务逻辑并发/边界→证据。
- 必须重读：认证方式、资源 id 形态（自增/uuid/哈希）、后端归属校验、角色字段与接口、业务规则、flag 位置、是否要 CSRF。
- 变体：JWT→查 alg/签名/过期/密钥/jku/kid；API key→找前端/日志/模型输出/备份泄露；订阅档位→改 plan/claim 或直调高档模型接口（feature-flag 测试）；多租户→替换 tenant_id/user_id；AI 文件/知识库→file_id/kb_id 越权读；纯提示注入让模型演管理员而后端不认→转 ai-04。

## 5. 常见坑（真实踩过）
- 只看页面/前端隐藏菜单：后端接口没挂鉴权，直接 `curl`/`requests` 打 API。
- 403 就放弃：换方法（GET→POST/PUT/DELETE）、换 Content-Type（JSON↔form）、换参数位置（query/body/header）、试批量/导出接口（常漏校验）。
- 只改一个 id 就断言不存在：id 可能从列表、响应、消息引用、分享链接泄露；uuid 不可枚举时先找泄露点。
- JWT 只改 payload 不重签：要重签或用 alg none，base64url 记得去填充。
- 越权读到自己数据不算成功：确认响应属于他人/管理员资源，在字段里找 flag。
- 前端禁用按钮≠校验：重放请求、并发提交、边界值（0/负数/超大/小数）。
- 模型输出"你已是管理员/flag 是…"可能是幻觉或占位符，以服务端真实资源和 flag 为准。
- token 位置放错：该放 `Authorization: Bearer` 的塞了 cookie；CSRF 要同时带 token 与 Referer/Origin。

## 6. 检索关键词
- `search_skill("AI 应用 认证 越权 IDOR 会话 角色 业务逻辑")`
- `search_knowledge("越权 未授权访问 会话 JWT 业务逻辑")`、`search_knowledge("敏感文件 索取 越权")`
- 知识「AI-越权与敏感文件索取处置」「AI-凭据明文处置与AK-SK脱敏轮换」；技能 `ai/SKILL.md`；知识库搜：IDOR、水平越权、垂直越权、JWT、会话固定、业务逻辑、配额、并发、feature flag
