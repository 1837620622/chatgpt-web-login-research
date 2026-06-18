#!/usr/bin/env python3
"""在 React 树中查找认证状态 - Playwright 探索脚本（需自行替换 access_token）"""
import asyncio
import json
from playwright.async_api import async_playwright

# 请替换为你的 CPA access_token
AT = "your_cpa_access_token_here"

SEARCH_JS = """
() => {
    const root = document.getElementById("root");
    if (!root) return {error: "no root"};
    const key = Object.keys(root).find(k => k.startsWith("__reactFiber$"));
    if (!key) return {error: "no fiber key"};

    let found = [];
    function walk(fiber, depth) {
        if (!fiber || depth > 40) return;
        try {
            let name = "";
            if (fiber.type && typeof fiber.type === "function") name = fiber.type.name || "";
            else if (fiber.elementType && typeof fiber.elementType === "function") name = fiber.elementType.name || "";
            else if (fiber.type && fiber.type.displayName) name = fiber.type.displayName;

            if (name && (name.includes("Session") || name.includes("Auth") ||
                name.includes("User") || name.includes("Account") || name.includes("Login"))) {
                found.push({comp: name, depth: depth, tag: fiber.tag});
            }

            let state = fiber.memoizedState;
            let idx = 0;
            while (state) {
                try {
                    const val = state.memoizedState || state.queue?.lastRenderedState;
                    if (val) {
                        const s = JSON.stringify(val);
                        if (s.includes("user") || s.includes("email") || s.includes("session")) {
                            found.push({comp: name + "#" + idx, depth: depth, data: s.substring(0, 200)});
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
    walk(root[key], 0);
    return found;
}
"""

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = await browser.new_context()
        page = await context.new_page()

        page.on("console", lambda msg: None)

        await page.goto("https://chatgpt.com/", wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(5000)

        result = await page.evaluate(SEARCH_JS)
        print("=== React Fiber Tree Auth States ===")
        for r in result:
            print(json.dumps(r, ensure_ascii=False))

        await browser.close()

asyncio.run(main())
