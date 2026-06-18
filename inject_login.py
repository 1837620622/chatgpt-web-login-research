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
    1. 替换下方 AT 为你的 CPA access_token
    2. 替换 USER_DATA 中字段为实际用户档案
    3. python inject_login.py
"""

import json
import asyncio
import sys
from typing import Any, Dict
from playwright.async_api import async_playwright, Route

# 请替换为你的 CPA access_token
AT: str = "your_cpa_access_token_here"

# 请替换为你的用户数据（从 backend-api/me 响应获取）
USER_DATA: Dict[str, Any] = {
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


def build_injection_script() -> str:
    """构建要注入到 HTML head 中的 fetch 拦截脚本"""
    at = AT
    user_json = json.dumps(USER_DATA)
    return f"""
<script>
(function(){{
    var AT = {json.dumps(at)};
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


async def intercept_request(route: Route) -> None:
    """Playwright 路由拦截处理器"""
    url = route.request.url

    # 拦截 backend-anon/me -> 直接返回伪造的用户数据
    if "backend-anon/me" in url:
        print("[拦截] backend-anon/me -> 返回已登录用户数据")
        await route.fulfill(
            status=200,
            content_type="application/json",
            body=json.dumps(USER_DATA),
        )
        return

    # 拦截 backend-api/* -> 注入 Bearer token 后放行
    if "backend-api/" in url:
        headers = route.request.headers
        headers["authorization"] = f"Bearer {AT}"
        await route.continue_(headers=headers)
        return

    # 其他请求正常放行
    await route.continue_()


async def main() -> None:
    """主流程：启动浏览器 -> 注入脚本 -> 打开 ChatGPT -> 结果分析"""

    print("[初始化] 正在构建注入脚本 ...")
    inject_script = build_injection_script()

    async with async_playwright() as p:
        browser = None
        try:
            # ------------------------------------------------------------------
            # 启动 headed 浏览器（headless 模式会被 Cloudflare 拦截）
            # ------------------------------------------------------------------
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            )
            page = await context.new_page()

            # ------------------------------------------------------------------
            # 第一步：获取原始 SSR HTML
            # ------------------------------------------------------------------
            print("[步骤1] 获取原始 HTML ...")
            temp_page = await context.new_page()
            resp = await temp_page.goto(
                "https://chatgpt.com/",
                wait_until="domcontentloaded",
                timeout=30000,
            )
            raw_html = await resp.text()
            await temp_page.close()

            # ------------------------------------------------------------------
            # 第二步：在 head 顶部注入 fetch 拦截脚本
            # ------------------------------------------------------------------
            modified_html = raw_html.replace("<head>", "<head>" + inject_script)
            print("[步骤2] 注入脚本完成 (", len(inject_script), "字节)")

            # ------------------------------------------------------------------
            # 第三步：设置路由拦截（修改后的 HTML + API 拦截）
            # ------------------------------------------------------------------
            async def combined_route(route: Route) -> None:
                url = route.request.url
                if url == "https://chatgpt.com/":
                    await route.fulfill(
                        status=200,
                        content_type="text/html",
                        body=modified_html,
                    )
                else:
                    await intercept_request(route)

            await context.route("**/*", combined_route)

            # ------------------------------------------------------------------
            # 第四步：导航到 ChatGPT
            # ------------------------------------------------------------------
            print("[步骤3] 打开 chatgpt.com ...")
            await page.goto(
                "https://chatgpt.com/",
                wait_until="domcontentloaded",
                timeout=30000,
            )

            # ------------------------------------------------------------------
            # 等待页面充分加载
            # ------------------------------------------------------------------
            print("[等待] 等待页面加载 (20s)...")
            await page.wait_for_timeout(20000)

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
            # 保持浏览器打开供人工操作
            # ------------------------------------------------------------------
            print("\n[完成] 浏览器保持打开，可手动操作")
            print("按 Ctrl+C 终止脚本")

            while True:
                await asyncio.sleep(10)
                try:
                    await page.evaluate("() => document.title")
                    print("[状态] 页面运行中 ...")
                except Exception:
                    print("[状态] 浏览器已关闭")
                    break

        except Exception as e:
            print(f"[错误] {e}")
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
