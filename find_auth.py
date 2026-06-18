#!/usr/bin/env python3
"""
React Fiber 树认证状态探索工具

使用 Playwright 打开 ChatGPT 网页，遍历 React 组件树，
查找与 Session / Auth / User / Account / Login 相关的组件和状态。
用于分析 SSR 注入后 SPA 的认证状态变化。

用法:
    1. 设置环境变量 CPA_ACCESS_TOKEN，或通过 --token 参数传入
    2. python find_auth.py

示例:
    export CPA_ACCESS_TOKEN="eyJhbGci..."
    python find_auth.py
    python find_auth.py --token eyJhbGci...
"""

import argparse
import asyncio
import json
import os
import sys
from typing import Any

from playwright.async_api import async_playwright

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


def parse_args() -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="React Fiber 树认证状态探索工具"
    )
    parser.add_argument(
        "--token",
        default=os.environ.get("CPA_ACCESS_TOKEN", ""),
        help="CPA access_token（也可通过 CPA_ACCESS_TOKEN 环境变量设置）",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=True,
        help="无头模式运行（默认开启）",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30000,
        help="页面加载超时时间（毫秒，默认 30000）",
    )
    parser.add_argument(
        "--wait-after-load",
        type=int,
        default=8000,
        help="加载后等待时间（毫秒，默认 8000，用于等待 React 水合和 Cloudflare 挑战）",
    )
    return parser.parse_args()


async def main() -> None:
    """启动 Playwright 浏览器，打开 ChatGPT 页面，遍历 React fiber 树"""
    args = parse_args()
    token = args.token.strip()

    if not token:
        print("[错误] 未提供 access_token。请通过 --token 参数或 CPA_ACCESS_TOKEN 环境变量设置。")
        sys.exit(1)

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

                print("[导航] 正在打开 chatgpt.com ...")
                await page.goto(
                    "https://chatgpt.com/",
                    wait_until="domcontentloaded",
                    timeout=args.timeout,
                )

                # 等待页面充分加载（考虑 Cloudflare 挑战和 React 水合的时间）
                print(f"[等待] 等待 {args.wait_after_load // 1000} 秒用于页面初始化 ...")
                await page.wait_for_timeout(args.wait_after_load)

                print("[扫描] 正在遍历 React Fiber 树 ...")
                result: list[Any] = await page.evaluate(SEARCH_JS)

                print("\n=== React Fiber Tree Auth States ===")
                if isinstance(result, dict) and "error" in result:
                    print(f"错误: {result['error']}")
                elif not result:
                    print("未找到认证相关组件或状态")
                else:
                    for item in result:
                        print(json.dumps(item, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
