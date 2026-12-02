"""学习通鉴权：cookie 导入 与 账号密码登录。"""

from __future__ import annotations

import base64
import json
from http.cookiejar import MozillaCookieJar
from pathlib import Path
from typing import Any

import httpx
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

AES_KEY = b"u2oh6Vu^HWe4_AES"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


class AuthError(Exception):
    """登录或会话无效。"""


def aes_encrypt(text: str) -> str:
    cipher = AES.new(AES_KEY, AES.MODE_CBC, AES_KEY)
    encrypted = cipher.encrypt(pad(text.encode("utf-8"), AES.block_size))
    return base64.b64encode(encrypted).decode("utf-8")


def build_client(timeout: float = 30.0) -> httpx.Client:
    return httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )


def _set_cookie(client: httpx.Client, name: str, value: str, domain: str) -> None:
    domain = domain.lstrip(".")
    client.cookies.set(name, value, domain=domain)


def load_cookies_file(client: httpx.Client, path: Path) -> None:
    if not path.exists():
        raise AuthError(f"Cookie 文件不存在: {path}")

    text = path.read_text(encoding="utf-8-sig").strip()
    if not text:
        raise AuthError(f"Cookie 文件为空: {path}")

    # JSON: [{"name","value","domain",...}, ...] 或 {"cookies":[...]}
    if text.startswith("{") or text.startswith("["):
        data = json.loads(text)
        items: list[dict[str, Any]]
        if isinstance(data, dict) and "cookies" in data:
            items = data["cookies"]
        elif isinstance(data, list):
            items = data
        else:
            raise AuthError("JSON Cookie 格式无效，需要数组或含 cookies 字段的对象")
        for item in items:
            name = item.get("name") or item.get("Name")
            value = item.get("value") or item.get("Value")
            domain = item.get("domain") or item.get("Domain") or ".chaoxing.com"
            if name and value is not None:
                _set_cookie(client, str(name), str(value), str(domain))
        return

    # Netscape cookies.txt
    jar = MozillaCookieJar(str(path))
    try:
        jar.load(ignore_discard=True, ignore_expires=True)
    except Exception as exc:  # noqa: BLE001
        raise AuthError(f"无法解析 Netscape Cookie 文件: {exc}") from exc
    for cookie in jar:
        _set_cookie(client, cookie.name, cookie.value, cookie.domain or ".chaoxing.com")


def save_session_cache(client: httpx.Client, path: Path) -> None:
    cookies = []
    for cookie in client.cookies.jar:
        cookies.append(
            {
                "name": cookie.name,
                "value": cookie.value,
                "domain": cookie.domain or ".chaoxing.com",
                "path": cookie.path or "/",
            }
        )
    path.write_text(json.dumps(cookies, ensure_ascii=False, indent=2), encoding="utf-8")


def login_with_password(client: httpx.Client, username: str, password: str) -> None:
    if not username or not password:
        raise AuthError("password 模式需要填写 username 和 password")

    client.get(
        "https://passport2.chaoxing.com/login",
        params={
            "loginType": "1",
            "newversion": "true",
            "fid": "-1",
            "refer": "http://i.chaoxing.com",
        },
    )
    resp = client.post(
        "https://passport2.chaoxing.com/fanyalogin",
        data={
            "fid": "-1",
            "uname": aes_encrypt(username),
            "password": aes_encrypt(password),
            "refer": "https%3A%2F%2Fi.chaoxing.com",
            "t": "true",
            "forbidotherlogin": "0",
            "validate": "",
        },
    )
    try:
        result = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise AuthError(f"登录响应无法解析: {resp.text[:200]}") from exc

    if not result.get("status"):
        msg = result.get("msg2") or result.get("msg") or str(result)
        raise AuthError(f"登录失败: {msg}")


def probe_session(client: httpx.Client) -> dict[str, Any]:
    """探活：请求需登录接口，返回用户信息片段。"""
    resp = client.get("https://mooc1-api.chaoxing.com/mycourse/backclazzdata", params={"view": "json", "mcode": ""})
    text = resp.text
    if "passport2.chaoxing.com" in str(resp.url) or "login" in str(resp.url).lower():
        raise AuthError("会话无效或已过期，请重新登录 / 导出 Cookie")

    try:
        data = resp.json()
    except Exception as exc:  # noqa: BLE001
        # 有时返回 HTML 登录页
        if "登录" in text or "passport" in text.lower():
            raise AuthError("会话无效或已过期，请重新登录 / 导出 Cookie") from exc
        raise AuthError(f"课程接口响应异常: {text[:120]}") from exc

    if data.get("result") != 1:
        # 某些账号 result 字段不同，再试个人空间
        space = client.get("https://i.chaoxing.com/base")
        if "passport2" in str(space.url) or "login" in space.text[:500].lower():
            raise AuthError("会话无效或已过期，请重新登录 / 导出 Cookie")
        return {"ok": True, "raw": data}

    return data


def authenticate(config: dict[str, Any], base_dir: Path) -> httpx.Client:
    mode = str(config.get("auth_mode", "cookie")).strip().lower()
    client = build_client()
    cache_path = base_dir / ".session_cache.json"

    if mode == "cookie":
        cookies_path = Path(str(config.get("cookies_path", "cookies.txt")))
        if not cookies_path.is_absolute():
            cookies_path = base_dir / cookies_path
        load_cookies_file(client, cookies_path)
        try:
            probe_session(client)
        except AuthError:
            raise AuthError("Cookie 无效或已过期，请重新在浏览器登录后导出 Cookie") from None
        return client

    if mode == "password":
        # 先尝试本地会话缓存
        if cache_path.exists():
            try:
                load_cookies_file(client, cache_path)
                probe_session(client)
                return client
            except AuthError:
                client = build_client()

        login_with_password(
            client,
            str(config.get("username", "")).strip(),
            str(config.get("password", "")),
        )
        probe_session(client)
        save_session_cache(client, cache_path)
        return client

    raise AuthError(f"未知 auth_mode: {mode}（请使用 cookie 或 password）")


def cookie_summary(client: httpx.Client) -> str:
    names = sorted({c.name for c in client.cookies.jar})
    uid = None
    for c in client.cookies.jar:
        if c.name == "_uid":
            uid = c.value
            break
    return f"uid={uid or 'N/A'}, cookies={len(names)}"
