"""Higgsfield가 만든 완성 영상을 HITL 4 검수용 임시 파일로 내려받는다.

공급자가 준 주소만 받는다: https, 허용한 호스트, 리다이렉트도 매번 호스트 확인, 크기 제한.
파일 확인(MP4 여부, SHA-256)은 `artifact.register_video`가 한다.
"""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urljoin, urlsplit

import httpx

# VIDEO_RESULT_HOSTS(쉼표 구분)로 바꿀 수 있다. 목록의 호스트와 그 하위 도메인만 허용한다.
# d8j0ntlcm91z4.cloudfront.net: 2026-12-23 실제 job_status의 rawUrl 호스트. cloudfront.net 전체는 열지 않는다.
DEFAULT_HOSTS = ("higgsfield.ai", "d8j0ntlcm91z4.cloudfront.net")
MAX_DOWNLOAD_BYTES = 200_000_000
MAX_REDIRECTS = 3


class HostNotAllowed(ValueError):
    """허용 목록 밖의 주소. 내려받지 않는다."""


def allowed_hosts() -> tuple[str, ...]:
    raw = os.environ.get("VIDEO_RESULT_HOSTS", "")
    hosts = tuple(h.strip().lower().lstrip(".") for h in raw.split(",") if h.strip())
    return hosts or DEFAULT_HOSTS


def check_url(url: str) -> None:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if (parts.scheme != "https" or not host or parts.username or parts.password
            or parts.port not in (None, 443)
            or not any(host == h or host.endswith("." + h) for h in allowed_hosts())):
        raise HostNotAllowed("허용하지 않은 영상 주소입니다.")


def download_result(url: str, directory: Path, *, client: httpx.Client | None = None) -> Path:
    """주소의 파일을 directory 안 임시 파일로 받는다. 호출한 쪽이 다 쓰면 지운다."""
    directory.mkdir(parents=True, exist_ok=True)
    own = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(60.0, connect=10.0))
    temporary = NamedTemporaryFile(dir=directory, suffix=".download", delete=False)
    path = Path(temporary.name)
    try:
        with temporary:
            for _ in range(MAX_REDIRECTS + 1):
                check_url(url)
                with client.stream("GET", url, follow_redirects=False) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers.get("location", ""))
                        continue
                    response.raise_for_status()
                    size = 0
                    for chunk in response.iter_bytes():
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            raise ValueError("영상 파일이 너무 큽니다.")
                        temporary.write(chunk)
                    return path
            raise ValueError("리다이렉트가 너무 많습니다.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    finally:
        if own:
            client.close()
