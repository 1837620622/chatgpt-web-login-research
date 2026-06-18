#!/usr/bin/env python3
"""
CPA JSON -> ChatGPT Raw Session 格式转换

从 Codex Plugins Auth (CPA) 导出的 OAuth token 中提取关键字段，
重建与 ChatGPT 网页版兼容的 NextAuth Raw Session 结构。
输出结果可用于 Cookie 注入和 Playwright 会话恢复实验。

用法:
    python cpa2session.py [--input CPA_AUTH.json] [--output-dir DIR]
"""

import argparse
import base64
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any


def decode_jwt(token: str) -> dict[str, Any]:
    """解码 JWT 的 payload 部分（仅解码，不验证签名）

    参数:
        token: 完整的 JWT 字符串（header.payload.signature）

    返回:
        payload 的字典，解码失败时返回空字典
    """
    try:
        payload = token.split(".")[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += "=" * padding
        return json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError, json.JSONDecodeError) as e:
        print(f"  [警告] JWT 解码失败: {e}")
        return {}


def convert_cpa_to_session(cpa_data: Any) -> dict[str, Any]:
    """将 CPA OAuth token 格式转换为 ChatGPT Raw Session 格式

    参数:
        cpa_data: CPA JSON 数据，支持列表或字典格式

    返回:
        兼容 NextAuth session 格式的字典
    """
    # ------------------------------------------------------------------
    # 兼容：若输入为 [{}] 列表格式，提取第一个元素
    # 若为空列表，返回空字典并输出警告
    # ------------------------------------------------------------------
    if isinstance(cpa_data, list):
        if not cpa_data:
            print("  [警告] CPA 数据为空列表，返回空 session")
            return {}
        cpa_data = cpa_data[0]

    # ------------------------------------------------------------------
    # 提取 CPA 字段
    # ------------------------------------------------------------------
    access_token = cpa_data.get("access_token", "")
    id_token = cpa_data.get("id_token", "")
    refresh_token = cpa_data.get("refresh_token", "")
    session_token = cpa_data.get("session_token", "")
    account_id = cpa_data.get("account_id", "")
    email = cpa_data.get("email", "")
    plan_type = cpa_data.get("plan_type", "")
    expired = cpa_data.get("expired")

    # ------------------------------------------------------------------
    # 从 JWT payload 中提取 OAuth 声明
    # ------------------------------------------------------------------
    jwt_at = decode_jwt(access_token)
    jwt_id = decode_jwt(id_token)

    # ------------------------------------------------------------------
    # 合并 JWT 信息（优先使用 JWT 中的结构化数据，其次使用 CPA 顶层字段）
    # ------------------------------------------------------------------
    profile = jwt_at.get("https://api.openai.com/profile", {})
    auth_claims = jwt_at.get("https://api.openai.com/auth", {})
    organizations = auth_claims.get("organizations") or []

    jwt_email = profile.get("email") or jwt_id.get("email") or email
    jwt_user_id = auth_claims.get("user_id") or jwt_id.get("sub", "")
    jwt_account_id = organizations[0].get("id") if organizations else account_id
    jwt_plan_type = auth_claims.get("plan_type") or plan_type

    # ------------------------------------------------------------------
    # 获取过期时间（支持 ISO 字符串和时间戳两种格式）
    # ------------------------------------------------------------------
    if expired is not None and expired != "":
        expires_raw = expired
    else:
        expires_raw = jwt_at.get("exp", int(time.time()) + 86400 * 7)

    if isinstance(expires_raw, str):
        try:
            dt = datetime.fromisoformat(expires_raw.replace("Z", "+00:00"))
            expires_raw = int(dt.timestamp())
        except (ValueError, TypeError):
            expires_raw = int(time.time()) + 86400 * 7

    # ------------------------------------------------------------------
    # 构建 NextAuth Raw Session
    # ------------------------------------------------------------------
    session = {
        "user": {
            "id": jwt_user_id or f"user-{account_id}",
            "name": jwt_id.get("name", "User"),
            "email": jwt_email or email,
            "image": jwt_id.get("picture", ""),
            "email_verified": jwt_id.get("email_verified", True),
            "iat": jwt_id.get("iat", int(time.time())),
        },
        "expires": expires_raw,
        "accessToken": access_token,
        "idToken": id_token or "",
        "sessionToken": session_token or access_token[:32],
        "refreshToken": refresh_token or "",
        "account": {
            "id": account_id or jwt_account_id,
            "planType": plan_type or jwt_plan_type or "",
        },
        "is_eligible_for_plus_subscription": False,
        "is_eligible_for_team_subscription": False,
        "is_eligible_for_pro_subscription": False,
    }

    return session


def build_cookies(session: dict[str, Any]) -> list[dict[str, Any]]:
    """从 Session 构建浏览器 Cookie 注入列表

    参数:
        session: convert_cpa_to_session 返回的 session 字典

    返回:
        Cookie 字典列表，可直接保存为 JSON 用于 Playwright 注入
    """
    return [
        {
            "name": "__Secure-next-auth.session-token",
            "value": session["sessionToken"],
            "domain": ".chatgpt.com",
            "path": "/",
            "secure": True,
            "httpOnly": True,
            "sameSite": "Lax",
        },
        {
            "name": "access_token",
            "value": session["accessToken"],
            "domain": ".chatgpt.com",
            "path": "/",
            "secure": True,
            "httpOnly": False,
            "sameSite": "Lax",
        },
    ]


def parse_args() -> argparse.Namespace:
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="CPA JSON -> ChatGPT Raw Session 格式转换"
    )
    parser.add_argument(
        "--input",
        default="cpa_auth.json",
        help="CPA JSON 输入文件路径（默认: cpa_auth.json）",
    )
    parser.add_argument(
        "--output-dir",
        default=".",
        help="输出文件目录（默认: 当前目录）",
    )
    return parser.parse_args()


def main() -> None:
    """主流程：读取 CPA JSON -> 转换 -> 输出 Session + Cookie"""
    args = parse_args()
    input_path = Path(args.input)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 检查输入文件是否存在
    # ------------------------------------------------------------------
    if not input_path.exists():
        print(f"[错误] 输入文件不存在: {input_path.resolve()}")
        sys.exit(1)

    # ------------------------------------------------------------------
    # 读取 CPA JSON
    # ------------------------------------------------------------------
    with open(input_path, "r", encoding="utf-8") as f:
        cpa_data = json.load(f)

    print("=" * 60)
    print("[1] 原始 CPA JSON:")
    print("=" * 60)
    print(json.dumps(cpa_data, indent=2, ensure_ascii=False))

    # ------------------------------------------------------------------
    # 转换为 Raw Session
    # ------------------------------------------------------------------
    session = convert_cpa_to_session(cpa_data)

    print("\n" + "=" * 60)
    print("[2] 转换后 Raw Session:")
    print("=" * 60)
    output = json.dumps(session, indent=2, ensure_ascii=False)
    print(output)

    # ------------------------------------------------------------------
    # 保存 Session 文件
    # ------------------------------------------------------------------
    session_path = output_dir / "raw_session.json"
    with open(session_path, "w", encoding="utf-8") as f:
        json.dump(session, f, indent=2, ensure_ascii=False)
    print(f"\n[OK] 已保存到: {session_path}")

    # ------------------------------------------------------------------
    # 生成浏览器 Cookie 注入 JSON
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("[3] 浏览器 Cookie 注入 JSON:")
    print("=" * 60)
    cookies = build_cookies(session)
    print(json.dumps(cookies, indent=2, ensure_ascii=False))

    cookie_path = output_dir / "cookies_inject.json"
    with open(cookie_path, "w", encoding="utf-8") as f:
        json.dump(cookies, f, indent=2, ensure_ascii=False)
    print(f"\n[OK] Cookie 文件已保存到: {cookie_path}")


if __name__ == "__main__":
    main()
