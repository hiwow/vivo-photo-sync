import httpx
import asyncio
import json
import os
from pathlib import Path
from typing import List, Dict, Any


# 全局HTTP客户端管理器（使用连接池）
class HTTPClientManager:
    def __init__(self):
        self._client = None
        self._lock = asyncio.Lock()

    async def get_client(self) -> httpx.AsyncClient:
        """获取全局共享的HTTP客户端，使用连接池"""
        async with self._lock:
            if self._client is None:
                # 配置连接池参数
                limits = httpx.Limits(
                    max_keepalive_connections=20,  # 最大保持连接数
                    max_connections=100,  # 最大连接数
                    keepalive_expiry=30.0,  # 保持连接30秒
                )
                timeout = httpx.Timeout(connect=30.0, read=60.0, write=30.0, pool=5.0)
                self._client = httpx.AsyncClient(
                    limits=limits,
                    timeout=timeout,
                    http2=True,  # 启用HTTP/2提升性能
                )
            return self._client

    async def close(self):
        """关闭HTTP客户端"""
        async with self._lock:
            if self._client:
                await self._client.aclose()
                self._client = None


# 全局HTTP客户端管理器实例
http_client_manager = HTTPClientManager()


CONFIG_PATH = "config.json"


def _load_config(path: str = CONFIG_PATH) -> dict:
    """从 JSON 配置文件读取运行配置。"""
    config_path = Path(path)
    if not config_path.exists():
        raise RuntimeError(
            f"未找到配置文件: {config_path}。请先复制 config.example.json 并命名为 config.json 后再运行。"
        )

    with config_path.open("r", encoding="utf-8-sig") as f:
        content = json.load(f)

    if not isinstance(content, dict):
        raise RuntimeError(f"配置文件格式错误：{config_path} 必须是 JSON 对象。")

    return content


_app_config = None


def _get_app_config() -> dict:
    global _app_config
    if _app_config is None:
        _app_config = _load_config()
    return _app_config


COMMON_HEADERS_DEFAULT = {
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


# Cookie解析缓存
class CookieCache:
    def __init__(self):
        self._cache = {}
        self._lock = asyncio.Lock()

    async def get_cached_value(self, cookie: str, key: str) -> str:
        """获取缓存的cookie值"""
        cache_key = f"{cookie}_{key}"
        if cache_key not in self._cache:
            if key == "csrftoken":
                self._cache[cache_key] = extract_csrftoken_from_cookie(cookie)
            elif key == "token":
                self._cache[cache_key] = extract_token_from_cookie(cookie)
            elif key == "openid":
                self._cache[cache_key] = extract_openid_from_cookie(cookie)
        return self._cache.get(cache_key, "")


# 全局cookie缓存实例
cookie_cache = CookieCache()


_cookie_value = None


def get_cookie() -> str:
    """获取当前可用 Cookie。未配置时给出明确提示。"""
    global _cookie_value

    if _cookie_value is None:
        config = _get_app_config()
        _cookie_value = str(config.get("cookie", "")).strip()

    if not _cookie_value or _cookie_value == "your_cookie_here":
        raise RuntimeError(
            "请先在 config.json 中配置有效的 cookie（参考 config.example.json）。"
        )
    return _cookie_value


# Header缓存
class HeaderCache:
    def __init__(self):
        self._album_headers = None
        self._download_headers = None
        self._lock = asyncio.Lock()

    async def get_album_headers(self) -> dict:
        """获取缓存的相册API headers"""
        async with self._lock:
            if self._album_headers is None:
                self._album_headers = self._build_album_headers()
            return self._album_headers.copy()

    async def get_download_headers(self) -> dict:
        """获取缓存的下载headers"""
        async with self._lock:
            if self._download_headers is None:
                self._download_headers = self._build_download_headers()
            return self._download_headers.copy()

    def _build_album_headers(self) -> dict:
        """构建相册API的请求头"""
        cookie = get_cookie()
        return {
            "Accept": "application/json, text/plain, */*",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
            "Content-Type": "application/json;charset=UTF-8",
            "Cookie": cookie,
            "Origin": "https://pc.vivo.com.cn",
            "Sec-Fetch-Dest": "empty",
            "Sec-Fetch-Mode": "cors",
            "Sec-Fetch-Site": "same-origin",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
            "sec-ch-ua": '"Google Chrome";v="143", "Chromium";v="143", "Not_A(Brand";v="24"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "Windows",
            "openId": extract_openid_from_cookie(cookie),
            "source": "1",
            "token": extract_token_from_cookie(cookie),
            "version": "6.1.0",
        }

    def _build_download_headers(self) -> dict:
        """构建文件下载的请求头"""
        cookie = get_cookie()
        return {
            "Accept": "*/*",
            "Accept-Encoding": "gzip, deflate, br, zstd",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
            "Cookie": cookie,
            "Referer": "https://pc.vivo.com.cn/album/",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
            "sec-ch-ua": '"Google Chrome";v="143", "Chromium";v="143", "Not_A(Brand";v="24"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": "Windows",
        }


# 全局header缓存实例
header_cache = HeaderCache()


# 全局STS token管理
class STSTokenManager:
    def __init__(self):
        self._token = None
        self._lock = asyncio.Lock()

    async def get_token(self) -> str:
        """获取当前的STS token，如果不存在则自动获取"""
        async with self._lock:
            if self._token is None:
                await self._refresh_token()
            return self._token

    async def _refresh_token(self):
        """刷新STS token"""
        url = "https://pc.vivo.com.cn/album-api/api/suite/web/meta/getStsToken.do"
        headers = get_album_headers()
        payload = {"tokenType": 1}

        client = await http_client_manager.get_client()
        response = await client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        result = response.json()
        self._token = result["data"]["stsToken"]
        print(f"已刷新STS Token: {self._token[:20]}...")


# 全局token管理器实例
token_manager = STSTokenManager()


def extract_csrftoken_from_cookie(cookie: str) -> str:
    """从 cookie 中提取 vivo_yun_csrftoken 的值"""
    cookie_pairs = cookie.split(";")
    for pair in cookie_pairs:
        if "vivo_yun_csrftoken" in pair:
            return pair.split("=")[1].strip()
    return ""


def extract_token_from_cookie(cookie: str) -> str:
    """从 cookie 中提取 vivo_account_cookie_iqoo_vivotoken 的值"""
    cookie_pairs = cookie.split(";")
    for pair in cookie_pairs:
        if "vivo_account_cookie_iqoo_vivotoken" in pair:
            return pair.split("=")[1].strip()
    return ""


def extract_openid_from_cookie(cookie: str) -> str:
    """从 cookie 中提取 vivo_account_cookie_iqoo_openid 的值"""
    cookie_pairs = cookie.split(";")
    for pair in cookie_pairs:
        if "vivo_account_cookie_iqoo_openid" in pair:
            return pair.split("=")[1].strip()
    return ""


def get_headers(variables: dict = None) -> dict:
    """构建请求头，支持变量替换"""
    app_config = _get_app_config()
    file_headers = app_config.get("common_headers")
    headers = COMMON_HEADERS_DEFAULT.copy()
    if isinstance(file_headers, dict):
        headers.update(file_headers)

    if variables is None:
        variables = {}

    # 获取默认 cookie
    cookie = variables.get("cookie", get_cookie())
    # 从 cookie 中提取 csrftoken
    csrftoken = extract_csrftoken_from_cookie(cookie)

    # 设置默认变量
    default_vars = {"cookie": cookie, "csrftoken": csrftoken}

    # 合并用户提供的变量
    variables = {**default_vars, **variables}

    # 替换模板变量
    for key, value in headers.items():
        if isinstance(value, str):
            headers[key] = value.format(**variables)

    return headers


def get_album_headers(variables: dict = None) -> dict:
    """构建相册API的请求头（已废弃，请使用header_cache.get_album_headers）"""
    cookie = get_cookie()
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Content-Type": "application/json;charset=UTF-8",
        "Cookie": cookie,
        "Origin": "https://pc.vivo.com.cn",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
        "sec-ch-ua": '"Google Chrome";v="143", "Chromium";v="143", "Not_A(Brand";v="24"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "Windows",
        "openId": extract_openid_from_cookie(cookie),
        "source": "1",
        "token": extract_token_from_cookie(cookie),
        "version": "6.1.0",
    }
    return headers


def get_download_headers() -> dict:
    """构建文件下载的请求头（已废弃，请使用header_cache.get_download_headers）"""
    cookie = get_cookie()
    headers = {
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate, br, zstd",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Cookie": cookie,
        "Referer": "https://pc.vivo.com.cn/album/",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
        "sec-ch-ua": '"Google Chrome";v="143", "Chromium";v="143", "Not_A(Brand";v="24"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "Windows",
    }
    return headers


async def get_photo_list(
    page_num: int = 1,
    page_size: int = 1400,
    pre_meta_id: str = None,
    pre_create_time: int = None,
) -> Dict[str, Any]:
    """获取照片列表"""
    url = "https://pc.vivo.com.cn/album-api/api/suite/web/meta/list.do"

    headers = await header_cache.get_album_headers()

    payload = {
        "pageNum": page_num,
        "mediaType": "",
        "navType": 1,
        "clientPathMode": 0,
        "pageSize": page_size,
    }

    # 如果不是第一页，添加分页参数
    if page_num > 1 and pre_meta_id and pre_create_time:
        payload["preMetaId"] = pre_meta_id
        payload["preCreateTime"] = pre_create_time

    print(
        f"  请求参数: pageNum={page_num}, pageSize={page_size}, preMetaId={pre_meta_id}, preCreateTime={pre_create_time}"
    )

    client = await http_client_manager.get_client()
    response = await client.post(url, headers=headers, json=payload)
    response.raise_for_status()
    result = response.json()

    # 打印响应的关键信息
    print(f"  响应code: {result.get('code')}")
    if result.get("data"):
        data = result["data"]
        print(f"  响应hasMore: {data.get('hasMore')}")
        print(f"  响应fileList长度: {len(data.get('fileList', []))}")

    return result


async def get_all_photos() -> List[Dict[str, Any]]:
    """获取所有照片列表，处理分页"""
    all_photos = []
    page_num = 1
    pre_meta_id = None
    pre_create_time = None

    while True:
        print(f"正在获取第 {page_num} 页照片...")
        response = await get_photo_list(
            page_num, pre_meta_id=pre_meta_id, pre_create_time=pre_create_time
        )

        if response.get("code") != 0:
            raise Exception(f"获取照片列表失败: {response}")

        data = response.get("data", {})
        file_list = data.get("fileList", [])
        has_more = data.get("hasMore", False)

        print(f"第 {page_num} 页获取到 {len(file_list)} 张照片, hasMore: {has_more}")

        all_photos.extend(file_list)

        if not has_more or not file_list:
            print(f"没有更多照片了，总共获取到 {len(all_photos)} 张照片")
            break

        # 从当前页最后一个照片获取分页参数
        last_photo = file_list[-1]
        pre_meta_id = last_photo.get("metaId")
        pre_create_time = last_photo.get("createTime")

        print(f"  下一页参数: preMetaId={pre_meta_id}, preCreateTime={pre_create_time}")

        page_num += 1

        # 防止无限循环
        if page_num > 100:  # 最多100页
            print("警告: 已达到最大页数限制")
            break

    return all_photos


async def download_photo(
    photo_info: Dict[str, Any], semaphore: asyncio.Semaphore, max_retries: int = 3
):
    """下载单个照片，使用STS token，支持400错误时自动刷新token重试"""
    file_name = photo_info["fileName"]
    client_path = photo_info.get("clientPath", "")
    client_path_alias = photo_info.get("clientPathAlias", "")
    meta_id = photo_info["metaId"]

    # 构建下载路径
    if client_path_alias:
        folder_path = client_path_alias
    else:
        folder_path = os.path.basename(client_path) if client_path else "未分类"

    download_dir = os.path.join("download", folder_path)
    download_path = os.path.join(download_dir, file_name)

    # 确保目录存在
    os.makedirs(download_dir, exist_ok=True)

    # 使用STS token的下载URL，域名根据照片元数据中的domain字段
    domain = photo_info.get("domain", "https://cloudalbum-cn09.vivo.com.cn")

    async with semaphore:
        retry_count = 0
        while retry_count < max_retries:
            try:
                # 获取当前token
                sts_token = await token_manager.get_token()
                file_url = f"{domain}/api/file/download.do?stsToken={sts_token}&mode=0&metaId={meta_id}"

                # 使用缓存的下载请求头
                download_headers = await header_cache.get_download_headers()
                client = await http_client_manager.get_client()

                async with client.stream(
                    "GET", file_url, headers=download_headers
                ) as response:
                    response.raise_for_status()
                    total_size = int(response.headers.get("content-length", 0))

                    with open(download_path, "wb") as f:
                        downloaded = 0
                        last_progress = -1
                        # 使用更大的chunk_size提升IO效率（从8KB提升到64KB）
                        async for chunk in response.aiter_bytes(chunk_size=65536):
                            f.write(chunk)
                            downloaded += len(chunk)
                            # 减少进度打印频率，只在进度变化超过5%时才打印
                            if total_size:
                                progress = int((downloaded / total_size) * 100)
                                if progress > last_progress and progress % 5 == 0:
                                    last_progress = progress
                                    print(
                                        f"\r下载进度 {file_name}: {progress}%",
                                        end="",
                                        flush=True,
                                    )

                        print(f"\n完成下载: {download_path}")
                        # 下载成功，退出重试循环
                        break

            except httpx.HTTPStatusError as e:
                if e.response.status_code == 400:
                    retry_count += 1
                    if retry_count < max_retries:
                        print(f"\n遇到400错误，第{retry_count}次重试，刷新token中...")
                        # 刷新token
                        await token_manager._refresh_token()
                        # 删除可能部分下载的文件
                        if os.path.exists(download_path):
                            os.remove(download_path)
                        continue
                    else:
                        print(
                            f"\n下载文件 {file_name} 失败: 已达到最大重试次数 {max_retries}"
                        )
                        print(f"最后尝试的URL: {file_url}")
                        # 如果下载失败，删除可能部分下载的文件
                        if os.path.exists(download_path):
                            os.remove(download_path)
                        raise
                else:
                    print(f"\n下载文件 {file_name} 失败: {str(e)}")
                    print(f"尝试下载的URL: {file_url}")
                    # 如果下载失败，删除可能部分下载的文件
                    if os.path.exists(download_path):
                        os.remove(download_path)
                    raise
            except Exception as e:
                print(f"\n下载文件 {file_name} 失败: {str(e)}")
                print(f"尝试下载的URL: {file_url}")
                # 如果下载失败，删除可能部分下载的文件
                if os.path.exists(download_path):
                    os.remove(download_path)
                raise


async def download_all_photos(
    photos: List[Dict[str, Any]], max_concurrent_downloads: int = 4
):
    """下载所有照片"""
    # 创建信号量控制并发
    semaphore = asyncio.Semaphore(max_concurrent_downloads)

    # 去重：根据文件名和路径创建唯一标识
    seen_files = set()
    unique_photos = []

    for photo in photos:
        file_name = photo["fileName"]
        client_path_alias = photo.get("clientPathAlias", "")
        client_path = photo.get("clientPath", "")

        # 构建唯一标识
        if client_path_alias:
            folder_path = client_path_alias
        else:
            folder_path = os.path.basename(client_path) if client_path else "未分类"

        # 创建文件路径作为唯一标识
        unique_id = os.path.join(folder_path, file_name)

        if unique_id not in seen_files:
            seen_files.add(unique_id)
            unique_photos.append(photo)
        else:
            print(f"发现重复文件，跳过下载: {unique_id}")

    total_files = len(unique_photos)
    print(f"去重后，实际下载 {total_files} 个文件...")

    # 创建进度跟踪
    completed_count = 0
    failed_count = 0
    skipped_count = 0
    progress_lock = asyncio.Lock()

    async def download_with_progress(photo: Dict[str, Any]):
        nonlocal completed_count, failed_count, skipped_count
        file_name = photo["fileName"]
        client_path_alias = photo.get("clientPathAlias", "")
        client_path = photo.get("clientPath", "")

        # 构建下载路径
        if client_path_alias:
            folder_path = client_path_alias
        else:
            folder_path = os.path.basename(client_path) if client_path else "未分类"

        download_dir = os.path.join("download", folder_path)
        download_path = os.path.join(download_dir, file_name)

        # 检查文件是否已存在
        if os.path.exists(download_path):
            async with progress_lock:
                skipped_count += 1
                print(
                    f"\n[{completed_count + skipped_count}/{total_files}] 文件已存在，跳过: {file_name}"
                )
            return

        try:
            await download_photo(photo, semaphore)
            async with progress_lock:
                completed_count += 1
                print(
                    f"\n整体进度: [{completed_count + skipped_count}/{total_files}] 已完成 {completed_count} 个, 跳过 {skipped_count} 个, 失败 {failed_count} 个"
                )
        except Exception as e:
            async with progress_lock:
                failed_count += 1
                print(
                    f"\n整体进度: [{completed_count + skipped_count}/{total_files}] 已完成 {completed_count} 个, 跳过 {skipped_count} 个, 失败 {failed_count} 个"
                )
            raise

    # 创建下载任务
    tasks = [download_with_progress(photo) for photo in unique_photos]

    # 并发执行下载任务
    try:
        await asyncio.gather(*tasks, return_exceptions=True)
        print(
            f"\n所有文件下载完成！总计: {total_files} 个, 成功: {completed_count} 个, 跳过: {skipped_count} 个, 失败: {failed_count} 个"
        )
    except Exception as e:
        print(f"\n下载过程中发生错误: {str(e)}")
        print(
            f"最终统计: 总计 {total_files} 个, 成功 {completed_count} 个, 跳过 {skipped_count} 个, 失败 {failed_count} 个"
        )


async def print_photo_info(photos: List[Dict[str, Any]]):
    """打印照片信息"""
    # 获取当前token用于显示
    sts_token = await token_manager.get_token()
    print(f"STS Token: {sts_token}")
    print(f"找到 {len(photos)} 个照片:")
    for photo in photos[:5]:  # 只显示前5个
        file_name = photo["fileName"]
        file_size = photo["totalSize"]
        client_path_alias = photo.get("clientPathAlias", "未知")
        media_type = photo.get("mediaType", 0)
        media_format = photo.get("mediaFormat", "")
        domain = photo.get("domain", "未知")

        media_type_desc = (
            "图片" if media_type == 1 else "视频" if media_type == 2 else "其他"
        )
        size_mb = file_size / (1024 * 1024) if file_size else 0

        print(
            f"  - {file_name} ({media_type_desc}, {size_mb:.1f}MB, {client_path_alias}, {media_format}, domain: {domain})"
        )

    if len(photos) > 5:
        print(f"  ... 还有 {len(photos) - 5} 个文件")


async def main():
    try:
        # 获取所有照片
        photos = await get_all_photos()

        # 打印照片信息
        await print_photo_info(photos)

        # 下载所有照片
        await download_all_photos(photos)

    except Exception as e:
        import traceback

        print(f"程序执行出错: {str(e)}")
        print(f"错误堆栈信息:\n{traceback.format_exc()}")
    finally:
        # 确保关闭HTTP客户端，释放资源
        await http_client_manager.close()
        print("HTTP客户端已关闭，资源已释放")


if __name__ == "__main__":
    asyncio.run(main())
