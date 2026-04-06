import json
from pathlib import Path

# 配置文件路径（不会提交真实 Cookie，请在本地创建 config.json）
COOKIE_CONFIG_PATH = "config.json"


def load_cookie_from_file(path: str = COOKIE_CONFIG_PATH) -> str:
    """从配置文件读取 Cookie。"""
    config_path = Path(path)

    if not config_path.exists():
        raise RuntimeError(
            f"未找到配置文件: {config_path}。请先复制 config.example.json 并命名为 config.json，"
            "然后填入你的 Cookie。"
        )

    with config_path.open("r", encoding="utf-8-sig") as f:
        content = json.load(f)

    cookie = str(content.get("cookie", "")).strip()
    if not cookie:
        raise RuntimeError(f"配置文件 {config_path} 中缺少 cookie 字段。")

    return cookie


# 公共请求头 无需修改
COMMON_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh-HK;q=0.9,zh;q=0.8,en-US;q=0.7,en;q=0.6",
    "Connection": "keep-alive",
    "Cookie": "{cookie}",
    "Origin": "https://yun.vivo.com.cn",
    "Referer": "https://yun.vivo.com.cn/",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-site",
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "sec-ch-ua": "Google Chrome;v=131, Chromium;v=131, Not_A Brand;v=24",
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": "macOS",
    "x-yun-csrftoken": "{csrftoken}",
}
