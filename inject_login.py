#!/usr/bin/env python3
"""
ChatGPT Web 登录注入方案（Playwright 版本）

原理:
    通过 Playwright 路由拦截技术，在 SSR HTML 的 <head> 顶部注入 fetch 拦截脚本，
    使 SPA 在初始化过程中所有网络请求都被劫持：
      - backend-anon/me -> 直接返回已登录用户数据（不走网络）
      - backend-api/* -> 自动添加 Bearer token

    同时拦截 HTTP 路由层：
      - backend-anon/me -> 返回伪造的用户 JSON
      - backend-api/* -> 注入 Bearer token 后放行

依赖:
    pip install playwright
    playwright install chromium

用法:
    1. 设置环境变量 CPA_ACCESS_TOKEN，或通过 --token 参数传入
    2. 按需编辑下方 USER_DATA 模板
    3. python inject_login.py

示例:
    export CPA_ACCESS_TOKEN="eyJhbGci..."
    python inject_login.py
    python inject_login.py --token eyJhbGci... --no-headless
"""

import argparse
import asyncio
import json
import os
import signal
import sys
from typing import Dict

from playwright.async_api import async_playwright, Route

# ------------------------------------------------------------------
# 用户数据模板（根据实际 backend-api/me 响应替换）
# ------------------------------------------------------------------
USER_DATA: Dict[str, object] = {
    "accounts": {
        "demo@example.com": {
            "account": {
                "id": "user-demo-placeholder",
                "email": "demo@example.com",
                "email_verified": True,
                "name": "Demo User",
                "phone_number": "",
                "phone_verified": False,
                "created": 1767225600,
                "plan_type": "chatgptfree_plan",
                "is_most_common_plan": True,
                "plan_type_set_with_entitlement": True,
                "gizmo_config": {},
                "is_eligible_for_plus_subscription": False,
                "is_eligible_for_team_subscription": False,
                "is_eligible_for_pro_subscription": False,
                "is_eligible_for_student_subscription": False,
                "is_eligible_for_enterprise_subscription": False,
                "subscription_limits": {},
                "feature_flags": [],
                "subscription_level": "free",
                "plan_title": "ChatGPT Free",
                "is_subscribed_for_character_credits": False,
                "did_subscribe_for_character_credits": False,
                "is_feature_given_for_character_credits": False,
                "has_active_subs_with_billing": False,
                "is_most_common_plan_for_semantic_gate": True,
            }
        }
    },
    "email": "demo@example.com",
    "email_verified": True,
    "name": "Demo User",
    "id": "user-demo-placeholder",
    "picture": "",
    "created": 1767225600,
    "phone_number": "",
}


def build_injection_script(access_token: str) -> str:
    """构建要注入到 HTML head 中的 fetch 拦截脚本

    参数:
        access_token: 用于 Authorization 头的 Bearer token

    返回:
        包含 <script> 标签的 HTML 片段
    """
    user_json = json.dumps(USER_DATA)
    return f"""
<script>
(function(){{
    var AT = {json.dumps(access_token)};
    var USER = {user_json};
    var origFetch = window.fetch.bind(window);
    window.fetch = function(input, init) {{
        var url = (typeof input === 'string' ? input : input.url) || '';
        if (url.indexOf('backend-anon/me') !== -1) {{
            return Promise.resolve(new Response(JSON.stringify(USER), {{
                status: 200,
                headers: {{'Content-Type': 'application/json'}}
            }}));
        }}
        if (url.indexOf('backend-api/') !== -1) {{
            init = init || {{}};
            init.headers = init.headers || {{}};
            init.headers['Authorization'] = 'Bearer ' + AT;
        }}
        return origFetch(input, init);
    }};
}})();
</script>
"""


def parse_args() -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="ChatGPT Web 登录注入方案（Playwright 版本）"
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("CPA_ACCESS_TOKEN", ""),
        help="CPA access_token（也可通过 CPA_ACCESS_TOKEN 环境变量设置）",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="无头模式运行（默认关闭，headed 模式可降低 Cloudflare 拦截概率）",
    )
    parser.add_argument(
        "--keep-open",
        action="store_true",
        default=True,
        help="注入完成后保持浏览器打开（默认开启）",
    )
    parser.add_argument(
        "--wait-time",
        type=int,
        default=20000,
        help="导航后等待时间（毫秒，默认 20000）",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30000,
        help="页面加载超时时间（毫秒，默认 30000）",
    )
    return parser.parse_args()


async def main() -> None:
    """主流程：启动浏览器 -> 注入脚本 -> 打开 ChatGPT -> 结果分析"""
    args = parse_args()
    access_token = args.token.strip()

    if not access_token:
        print("[错误] 未提供 access_token。请通过 --token 参数或 CPA_ACCESS_TOKEN 环境变量设置。")
        sys.exit(1)

    print("[初始化] 正在构建注入脚本 ...")
    inject_script = build_injection_script(access_token)

    # 用于优雅退出的 Event
    shutdown_event = asyncio.Event()

    def _signal_handler() -> None:
        """收到终止信号时设置 shutdown event"""
        print("\n[信号] 收到终止信号，正在关闭 ...")
        shutdown_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            # Windows 不支持 add_signal_handler
            pass

    async with async_playwright() as p:
        async with await p.chromium.launch(
            headless=args.headless,
            args=["--no-sandbox"] if sys.platform == "linux" else [],
        ) as browser:
            async with await browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent=(
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                ),
            ) as context:
                page = await context.new_page()

                # ------------------------------------------------------------------
                # 第一步：获取原始 SSR HTML（此时无路由拦截）
                # ------------------------------------------------------------------
                print("[步骤1] 获取原始 HTML ...")
                temp_page = await context.new_page()
                try:
                    resp = await temp_page.goto(
                        "https://chatgpt.com/",
                        wait_until="domcontentloaded",
                        timeout=args.timeout,
                    )
                    raw_html = await resp.text()
                finally:
                    await temp_page.close()

                # ------------------------------------------------------------------
                # 第二步：在 head 顶部注入 fetch 拦截脚本
                # ------------------------------------------------------------------
                modified_html = raw_html.replace("<head>", "<head>" + inject_script)
                print(f"[步骤2] 注入脚本完成（{len(inject_script)} 字节）")

                # ------------------------------------------------------------------
                # 定义路由拦截器（作为嵌套函数，捕获 modified_html / access_token）
                # ------------------------------------------------------------------
                async def intercept_api(route: Route) -> None:
                    """拦截 API 请求，注入认证信息"""
                    url = route.request.url

                    if "backend-anon/me" in url:
                        print("[拦截] backend-anon/me -> 返回已登录用户数据")
                        await route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(USER_DATA),
                        )
                        return

                    if "backend-api/" in url:
                        headers = route.request.headers
                        headers["authorization"] = f"Bearer {access_token}"
                        await route.continue_(headers=headers)
                        return

                    await route.continue_()

                async def combined_route(route: Route) -> None:
                    """总路由拦截器：根路径返回修改后的 HTML，其余转给 API 拦截"""
                    url = route.request.url
                    if url == "https://chatgpt.com/":
                        await route.fulfill(
                            status=200,
                            content_type="text/html",
                            body=modified_html,
                        )
                    else:
                        await intercept_api(route)

                # ------------------------------------------------------------------
                # 第三步：设置路由拦截
                # ------------------------------------------------------------------
                await context.route("**/*", combined_route)

                # ------------------------------------------------------------------
                # 第四步：导航到 ChatGPT
                # ------------------------------------------------------------------
                print("[步骤3] 打开 chatgpt.com ...")
                await page.goto(
                    "https://chatgpt.com/",
                    wait_until="domcontentloaded",
                    timeout=args.timeout,
                )

                # ------------------------------------------------------------------
                # 等待页面充分加载
                # ------------------------------------------------------------------
                print(f"[等待] 等待页面加载（{args.wait_time // 1000} 秒）...")
                await page.wait_for_timeout(args.wait_time)

                # ------------------------------------------------------------------
                # 分析结果
                # ------------------------------------------------------------------
                text = await page.evaluate("() => document.body.innerText")
                current_url = page.url
                has_login = "Log in" in text or "登录" in text or "log in" in text
                has_chat_ui = (
                    "Chat history" in text
                    or "New chat" in text
                    or "历史聊天" in text
                    or "新聊天" in text
                )

                print("\n" + "=" * 60)
                print("[结果] 注入测试结果")
                print("=" * 60)
                print(f"  当前 URL: {current_url}")
                print(f"  显示登录弹窗: {has_login}")
                print(f"  显示聊天界面: {has_chat_ui}")
                print(f"  页面文本片段: {text[:600]}...")

                # ------------------------------------------------------------------
                # 混合状态处理：如果聊天界面出现但登录弹窗也显示，尝试移除弹窗
                # ------------------------------------------------------------------
                if has_chat_ui and has_login:
                    print("\n[尝试] 检测到混合状态，尝试移除登录弹窗 ...")
                    await page.evaluate("""
                        () => {
                            document.querySelectorAll('[role="dialog"], [role="presentation"], .modal, .overlay')
                                .forEach(el => el.remove());
                            document.querySelectorAll('button, a').forEach(el => {
                                if (/Log in|登录|Sign up|注册/.test(el.textContent)) {
                                    const parent = el.closest('[class*="modal"], [class*="overlay"]');
                                    if (parent) parent.remove();
                                }
                            });
                        }
                    """)
                    await page.wait_for_timeout(3000)

                # ------------------------------------------------------------------
                # 保持浏览器打开供人工操作或等待终止信号
                # ------------------------------------------------------------------
                if not args.keep_open:
                    print("\n[完成] 脚本执行完毕，浏览器即将关闭。")
                    return

                print("\n[完成] 浏览器保持打开，可手动操作")
                print("按 Ctrl+C 终止脚本")

                try:
                    await asyncio.wait_for(
                        shutdown_event.wait(),
                        timeout=None,
                    )
                except asyncio.TimeoutError:
                    pass
                finally:
                    print("[状态] 正在关闭浏览器 ...")


if __name__ == "__main__":
    asyncio.run(main())
