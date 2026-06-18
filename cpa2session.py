#!/usr/bin/env python3
"""
CPA JSON -> ChatGPT Raw Session 格式转换
从 CPA OAuth token 中提取字段，重建 web session 结构
"""

import json
import base64
import time
from datetime import datetime, timezone

CPA_FILE = "cpa_auth.json"


def decode_jwt(token):
    """解码 JWT payload（不验签）"""
    try:
        payload = token.split('.')[1]
        padding = 4 - len(payload) % 4
        if padding != 4:
            payload += '=' * padding
        return json.loads(base64.urlsafe_b64decode(payload))
    except Exception as e:
        print("  [警告] JWT 解码失败:", e)
        return {}


def convert_cpa_to_session(cpa_data):
    """CPA 格式 -> Raw Session 格式"""
    if isinstance(cpa_data, list):
        cpa_data = cpa_data[0]

    access_token = cpa_data.get("access_token", "")
    id_token = cpa_data.get("id_token", "")
    refresh_token = cpa_data.get("refresh_token", "")
    session_token = cpa_data.get("session_token", "")
    account_id = cpa_data.get("account_id", "")
    email = cpa_data.get("email", "")
    plan_type = cpa_data.get("plan_type", "")
    expired = cpa_data.get("expired", "")
    _type = cpa_data.get("type", "codex")

    # 从 JWT payload 中提取字段
    jwt_at = decode_jwt(access_token)
    jwt_id = decode_jwt(id_token)

    # 合并 JWT 信息
    jwt_email = jwt_at.get("https://api.openai.com/profile", {}).get("email") or jwt_id.get("email") or email
    jwt_user_id = jwt_at.get("https://api.openai.com/auth", {}).get("user_id") or jwt_id.get("sub", "")
    jwt_account_id = jwt_at.get("https://api.openai.com/auth", {}).get("organizations", [{}])[0].get("id") if jwt_at.get("https://api.openai.com/auth", {}).get("organizations") else account_id
    jwt_plan_type = jwt_at.get("https://api.openai.com/auth", {}).get("plan_type") or plan_type

    # 构建 session
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    session = {
        "user": {
            "id": jwt_user_id or f"user-{account_id}",
            "name": jwt_id.get("name", "User"),
            "email": jwt_email or email,
            "image": jwt_id.get("picture", ""),
            "email_verified": jwt_id.get("email_verified", True),
            "iat": jwt_id.get("iat", int(time.time())),
        },
        "expires": expired or jwt_at.get("exp", int(time.time()) + 86400 * 7),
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

    # 尝试转为 Unix 时间戳
    if isinstance(session["expires"], str):
        try:
            dt = datetime.fromisoformat(session["expires"].replace("Z", "+00:00"))
            session["expires"] = int(dt.timestamp())
        except Exception:
            session["expires"] = int(time.time()) + 86400 * 7

    return session


if __name__ == "__main__":
    # 读取 CPA JSON
    with open(CPA_FILE, "r") as f:
        cpa_data = json.load(f)

    print("=" * 60)
    print("[1] 原始 CPA JSON:")
    print("=" * 60)
    print(json.dumps(cpa_data, indent=2, ensure_ascii=False))

    # 转换
    session = convert_cpa_to_session(cpa_data)

    print("\n" + "=" * 60)
    print("[2] 转换后 Raw Session:")
    print("=" * 60)
    output = json.dumps(session, indent=2, ensure_ascii=False)
    print(output)

    # 保存
    out_path = "raw_session.json"
    with open(out_path, "w") as f:
        json.dump(session, f, indent=2, ensure_ascii=False)
    print(f"\n[OK] 已保存到: {out_path}")

    # 生成浏览器 cookie 注入所需的 JSON
    print("\n" + "=" * 60)
    print("[3] 浏览器 Cookie 注入 JSON:")
    print("=" * 60)
    cookies = [
        {"name": "__Secure-next-auth.session-token", "value": session["sessionToken"],
         "domain": ".chatgpt.com", "path": "/", "secure": True, "httpOnly": True, "sameSite": "Lax"},
        {"name": "access_token", "value": session["accessToken"],
         "domain": ".chatgpt.com", "path": "/", "secure": True, "httpOnly": False, "sameSite": "Lax"},
    ]
    print(json.dumps(cookies, indent=2, ensure_ascii=False))

    cookie_path = "cookies_inject.json"
    with open(cookie_path, "w") as f:
        json.dump(cookies, f, indent=2, ensure_ascii=False)
    print(f"\n[OK] Cookie 文件已保存到: {cookie_path}")
