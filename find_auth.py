#!/usr/bin/env python3
"""
React Fiber 树认证状态探索工具

使用 Playwright 打开 ChatGPT 网页，遍历 React 组件树，
查找与 Session / Auth / User / Account / Login 相关的组件和状态。
用于分析 SSR 注入后 SPA 的认证状态变化。

用法:
    1. 替换下方 AT 为你的 CPA access_token
    2. python find_auth.py
"""

import asyncio
import json
import sys
from typing import Any, List
from playwright.async_api import async_playwright

# 请替换为你的 CPA access_token（用于拦截 backend-api 请求时添加 Bearer 头）
AT: str = "your_cpa_access_token_here"

SEARCH_JS: str = """
() => {
    const root = document.getElementById("root");
    if (!root) return {error: "no root element"};
    
    const fiberKey = Object.keys(root).find(k => k.startsWith("__reactFiber$"));
    if (!fiberKey) return {error: "no React fiber key found on root element"};
    
    let found = [];
    
    function walk(fiber, depth) {
        if (!fiber || depth > 50) return;
        
        try {
            let name = "";
            if (fiber.type && typeof fiber.type === "function") name = fiber.type.name || "";
            else if (fiber.elementType && typeof fiber.elementType === "function") name = fiber.elementType.name || "";
            else if (fiber.type && fiber.type.displayName) name = fiber.type.displayName;
            
            if (name && /Session|Auth|User|Account|Login/i.test(name)) {
                found.push({comp: name, depth: depth, tag: fiber.tag});
            }
            
            let state = fiber.memoizedState;
            let idx = 0;
            while (state) {
                try {
                    const val = state.memoizedState || state.queue?.lastRenderedState;
                    if (val) {
                        const s = JSON.stringify(val);
                        if (/user|email|session|auth|account|token/i.test(s)) {
                            found.push({
                                comp: name + "#" + idx,
                                depth: depth,
                                data: s.substring(0, 200)
                            });
                        }
                    }
                } catch(e) {}
                state = state.next;
                idx++;
            }
        } catch(e) {}
        
        walk(fiber.child, depth + 1);
        walk(fiber.sibling, depth);
    }
    
    walk(root[fiberKey], 0);
    return found;
}
"""


async def main() -> None:
    """启动 Playwright 浏览器，打开 ChatGPT 页面，遍历 React fiber 树"""
    
    async with async_playwright() as p:
        browser = None
        try:
            browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
            context = await browser.new_context(
                viewport={"width": 1280, "height": 800},
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
            )
            page = await context.new_page()
            
            # 静默控制台消息
            page.on("console", lambda msg: None)
            
            print("[导航] 正在打开 chatgpt.com ...")
            await page.goto("https://chatgpt.com/", 
                           wait_until="domcontentloaded", timeout=30000)
            
            # 等待页面充分加载（考虑 Cloudflare 挑战和 React 水合的时间）
            await page.wait_for_timeout(8000)
            
            print("[扫描] 正在遍历 React Fiber 树 ...")
            result: List[Any] = await page.evaluate(SEARCH_JS)
            
            print("\n=== React Fiber Tree Auth States ===")
            if isinstance(result, dict) and "error" in result:
                print(f"错误: {result['error']}")
            elif not result:
                print("未找到认证相关组件或状态")
            else:
                for item in result:
                    print(json.dumps(item, ensure_ascii=False))
        
        except Exception as e:
            print(f"[错误] 脚本执行失败: {e}")
            sys.exit(1)
        finally:
            if browser:
                await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
