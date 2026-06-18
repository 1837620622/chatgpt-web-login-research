#!/usr/bin/env python3
"""
ChatGPT Web 登录注入方案（Playwright 版本）
原理：拦截 backend-anon/me 返回已登录用户数据 + 注入 Bearer token
需要 playwright: pip install playwright && playwright install chromium
请先自行替换 AT 和 USER_DATA 中的字段
"""
import json
import asyncio
from playwright.async_api import async_playwright

# 请替换为你的 CPA access_token
AT = "your_cpa_access_token_here"

# 请替换为你的用户数据（从 backend-api/me 响应获取）
USER_DATA = {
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
                "is_most_common_plan_for_semantic_gate": True
            }
        }
    },
    "email": "demo@example.com",
    "email_verified": True,
    "name": "Demo User",
    "id": "user-demo-placeholder",
    "picture": "",
    "created": 1767225600,
    "phone_number": ""
}

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        )

        page = await context.new_page()

        async def handle_route(route):
            url = route.request.url

            if "backend-anon/me" in url:
                print("[拦截] backend-anon/me -> 返回已登录用户")
                await route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps(USER_DATA)
                )
                return

            if "backend-api/" in url:
                headers = route.request.headers
                headers["authorization"] = f"Bearer {AT}"
                await route.continue_(headers=headers)
                return

            await route.continue_()

        await context.route("**/*", handle_route)

        print("[导航] 打开 chatgpt.com ...")
        await page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=30000)

        await page.wait_for_timeout(20000)

        text = await page.evaluate("() => document.body.innerText")
        url = page.url
        has_login = "Log in" in text or "登录" in text
        has_chat_ui = "Chat history" in text or "New chat" in text or "历史聊天" in text

        print(f"\n[结果] URL: {url}")
        print(f"[结果] 显示登录: {has_login}")
        print(f"[结果] 显示聊天界面: {has_chat_ui}")
        print(f"[结果] 页面文本片段: {text[:500]}...")

        if has_chat_ui and has_login:
            print("[尝试] 移除登录弹窗...")
            await page.evaluate("""
                () => {
                    document.querySelectorAll('[role="dialog"], [role="presentation"], .modal, .overlay').forEach(el => el.remove());
                    document.querySelectorAll('button, a').forEach(el => {
                        if (el.textContent.includes('Log in') || el.textContent.includes('登录') ||
                            el.textContent.includes('Sign up') || el.textContent.includes('注册')) {
                            if (el.closest('[class*="modal"]') || el.closest('[class*="overlay"]')) {
                                el.closest('[class*="modal"]')?.remove();
                            }
                        }
                    });
                }
            """)
            await page.wait_for_timeout(3000)

        print("\n[完成] 浏览器保持打开，可以手动操作")
        print("按 Ctrl+C 终止脚本")
        while True:
            await asyncio.sleep(10)
            try:
                text = await page.evaluate("() => document.body.innerText.substring(0, 500)")
                if "ChatGPT" in text:
                    print("[状态] 页面正常运行中...")
            except Exception:
                print("[状态] 页面已关闭")
                break

if __name__ == "__main__":
    asyncio.run(main())
