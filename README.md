# ChatGPT Web Login Research

## 研究背景

本项目研究如何利用 Codex Plugins Auth (CPA) 的 OAuth 令牌，在不走正常登录流程的前提下，在浏览器中成功登录 ChatGPT 网页版。核心挑战在于 ChatGPT 网页版使用 React Router v7 (Remix) 框架，其认证状态完全由服务端流式渲染 (TurboStream SSR) 决定，无法通过简单的客户端 API 拦截实现认证状态切换。

## 项目结构

```
gpt-web/
├── cpa_auth.json          # CPA OAuth token 三元组（demo 示例数据）
├── raw_session.json       # 转换后的 ChatGPT Raw Session 格式（demo 示例数据）
├── cookies_inject.json    # 浏览器 Cookie 注入格式（demo 示例数据）
├── cpa2session.py         # CPA -> Raw Session 格式转换脚本
├── find_auth.py           # Playwright React fiber 探索脚本
├── inject_login.py        # 综合注入尝试脚本
├── 研究笔记.md             # 完整研究报告
└── README.md              # 本文件
```

## 文件说明

### cpa_auth.json

CPA OAuth 令牌的原始格式，包含 access_token、id_token、refresh_token 三元组。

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

转换后的 ChatGPT 网页版 Raw Session 格式，包含 user 信息、token、过期时间等字段，可直接用于 NextAuth session 结构参考。

### cookies_inject.json

用于 Playwright 或浏览器 Console 注入的 Cookie 格式，包含 `__Secure-next-auth.session-token` 和 `access_token` 两个关键 Cookie。

### cpa2session.py

将 CPA 格式转换为 Raw Session 格式的 Python 脚本。

```
用法: python cpa2session.py
```

### find_auth.py

Playwright 探索脚本，用于在 ChatGPT 页面的 React Fiber 树中查找认证相关组件和状态。

```
用法:
  1. 替换脚本中的 AT 为你的 CPA access_token
  2. 运行: python find_auth.py
```

### inject_login.py

综合注入尝试脚本，通过 Playwright 拦截请求并注入用户数据，试图使 SPA 显示登录状态。

```
用法:
  1. 替换脚本中的 AT 和 USER_DATA 为实际值
  2. 运行: python inject_login.py
```

## 技术分析摘要

### ChatGPT 网页版架构

- 基于 React Router v7（Remix 框架）
- 采用 TurboStream SSR 流式渲染
- 认证状态由服务端决定，通过 TurboStream 数据传递
- 匿名用户使用 backend-anon/* 端点
- 已登录用户使用 backend-api/* 端点

### 核心挑战

SSR 阶段决定组件树后，客户端无法通过 API 拦截改变认证状态。

```
SSR 渲染流程:
  1. HTTP 请求 -> Server
  2. 检查 Cookie（session-token）
  3. Cookie 无效/不存在 -> 匿名 TurboStream
  4. SPA 按匿名模式渲染 -> 显示登录页
```

### 已尝试的注入方法

详见 [研究笔记.md](研究笔记.md)，包括 7 种不同方法的详细结果。

### 推荐的后续方向

1. **修改 TurboStream 流数据**: 拦截 HTML 响应，在 TurboStream 中注入用户 loaderData
2. **修改 JS bundle**: 修改认证检查函数的逻辑
3. **CPA Proxy**: 本地代理转发请求并注入 Bearer token
4. **持久化 Profile**: 对比登录/匿名状态的差异并复现

## 依赖

- Python 3.7+
- Playwright (`pip install playwright && playwright install chromium`)
- 有效的 CPA OAuth token

## 许可

仅供学习和研究使用。
