# ChatGPT Web Login Injection Research

> ChatGPT 网页版 OAuth 登录注入研究 —— 利用 CPA 令牌在浏览器中绕过正常登录流程

## 项目简介

本项目系统性地研究了如何利用 Codex Plugins Auth (CPA) 的 OAuth 令牌，在不走正常登录流程的前提下，在浏览器中成功登录 ChatGPT 网页版。核心挑战在于 ChatGPT 网页版采用 React Router v7（原 Remix 框架）的 TurboStream SSR 流式渲染架构，其认证状态完全由服务端在流式渲染阶段决定，无法通过简单的客户端 API 拦截或 Cookie 注入实现认证状态切换。

项目包含完整的 CPA 令牌格式转换工具、React Fiber 树分析工具、以及六种不同注入方法的实验记录。

## 项目结构

```
gpt-web/
├── cpa_auth.json             # CPA OAuth 令牌三元组（demo 示例数据）
├── raw_session.json          # 转换后的 ChatGPT Raw Session（demo 示例数据）
├── cookies_inject.json       # 浏览器 Cookie 注入格式（demo 示例数据）
├── cpa2session.py            # CPA -> Raw Session 格式转换工具
├── find_auth.py              # React Fiber 认证状态探索工具
├── inject_login.py           # 综合注入尝试方案（Playwright）
├── 研究笔记.md                # 完整技术研究报告
├── README.md                 # 本文件
└── LICENSE                   # MIT 许可证
```

## 文件详解

### cpa_auth.json

CPA OAuth 令牌的原始 JSON 格式，包含 access_token、id_token、refresh_token 三元组以及 account_id、email 等元信息。

```json
[
  {
    "access_token": "eyJ...",
    "id_token": "eyJ...",
    "refresh_token": "rt..."
  }
]
```

### raw_session.json

转换后的 ChatGPT 网页版 NextAuth Raw Session 格式，包含完整的 user 对象、令牌和过期时间，可直接用于 Cookie 注入或 Playwright 会话恢复。

### cookies_inject.json

标准化的浏览器 Cookie 注入 JSON 格式，包含 `__Secure-next-auth.session-token` 和 `access_token` 两个关键 Cookie，兼容 Playwright 的 `context.add_cookies()` 方法和浏览器开发者工具。

### cpa2session.py

CPA 令牌格式转换工具，从 OAuth JWT 中提取声明字段，重建 NextAuth Session 结构，并自动生成 Cookie 注入 JSON。

```bash
python cpa2session.py
```

输出三个部分：
1. 原始 CPA JSON
2. 转换后的 Raw Session
3. 浏览器 Cookie 注入 JSON

### find_auth.py

Playwright React Fiber 树探索工具，用于在 ChatGPT 页面中定位认证相关的 React 组件和 Hook 状态。

```bash
python find_auth.py
```

会遍历 React 组件树，查找名称中包含 Session、Auth、User、Account、Login 的组件，以及状态中包含 user、email、session 等关键字的 Hook。

### inject_login.py

综合注入方案，融合了三种技术手段：
1. HTML 级别注入 fetch 拦截脚本（在所有 JS 之前执行）
2. Playwright 路由层拦截 backend-anon/me
3. Playwright 路由层注入 backend-api Bearer token

```bash
python inject_login.py
```

## 技术分析摘要

### ChatGPT 网页版架构

- **前端框架**: React Router v7（基于 Remix）
- **渲染方式**: TurboStream SSR（服务端流式渲染 + 客户端水合）
- **API 后端**: 匿名用户使用 `backend-anon/*`，已登录用户使用 `backend-api/*`
- **认证机制**: NextAuth.js，依靠 `__Secure-next-auth.session-token` Cookie

### 认证流程

```
客户端请求 chatgpt.com
      |
服务端检查 __Secure-next-auth.session-token Cookie
      |
  无效或无 Cookie               有效 Cookie
      |                           |
TurboStream 匿名模式         TurboStream 登录模式
(shouldPrefetchUser=false)   (shouldPrefetchUser=true)
      |                           |
使用 backend-anon/*         使用 backend-api/* + Bearer token
      |                           |
显示登录页面                 显示聊天界面
```

### 核心发现

1. 认证状态完全由 SSR 阶段决定，通过 TurboStream 流数据传递给客户端
2. React 水合后，SPA 的组件树已确定，无法通过客户端 API 拦截改变
3. 匿名模式下 SPA 根本不调用 `backend-anon/me`（因为 `shouldPrefetchUser=false`）
4. NextAuth session token 是服务端加密值，无法从 OAuth token 合成
5. CPA 和 Web 端的 Auth0 ClientID 不同，无法直接跨客户端令牌交换

## 注入方法实验汇总

| 方法 | 描述 | 结果 |
|------|------|------|
| Cookie 注入 | 注入 access_token 和 session-token Cookie | 不识别，仍显示登录 |
| Route 拦截 /api/auth/session | 拦截并伪造 session 端点 | 该端点从未被调用 |
| TurboStream P30 修改 | 替换 P30 注入用户数据 | P30 是 DataDog trace 数据，非用户数据 |
| backend-anon Bearer 注入 | 给 backend-anon 请求加 Bearer token | 401 无法解析此 token |
| Fetch monkey-patch | addInitScript 拦截 fetch 返回用户数据 | SPA 不从 fetch 获取用户状态 |
| mock backend-anon/me | 返回伪造的用户对象 | 因 SSR 设置 shouldPrefetchUser=false，端点未被调用 |
| HTML 注入 fetch 拦截 | 在 head 注入脚本，在所有 JS 之前拦截 fetch | 登录弹窗和聊天界面同时出现（混合状态） |

## 推荐的后续方向

1. **修改 TurboStream 流数据**: 拦截 SSR HTML 中的 `self.__nextStream$` 数据，注入完整的用户 loaderData，设置 `shouldPrefetchUser=true`，是当前最有希望的方案
2. **修改 JS bundle**: 拦截负责认证检查的 JS 文件，修改认证逻辑使其始终返回已登录状态
3. **CPA Proxy**: 启动本地代理服务器，浏览器通过代理访问 ChatGPT，自动注入 Bearer token 并修改 TurboStream
4. **持久化 Profile**: 使用真实已登录的 Chrome Profile 对比登录/匿名状态下的 React fiber 差异

## 环境要求

- Python 3.7+
- Playwright（`pip install playwright && playwright install chromium`）
- 有效的 CPA OAuth token（access_token / refresh_token）

## 许可

本项目采用 MIT 许可证。详见 [LICENSE](LICENSE) 文件。

仅为技术研究目的，请勿用于任何违反 OpenAI 服务条款的行为。

---

**作者联系方式**

- 微信: 1837620622（传康Kk）
- 邮箱: 2040168455@qq.com
- 咸鱼/B站: 万能程序员
