"""Read permitted snapshots. No login, cookies, redirects or retries."""

import re
from datetime import datetime
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup

from app.shared.schemas import Evidence, Product, ProductDetail

from .history import KST, Observation
from .images import with_images

BEST = "https://www.coupang.com/np/best100/bestseller"


def product_id(url):
    u = urlsplit(str(url))
    match = re.fullmatch(r"/vp/products/([0-9]+)/?", u.path)
    if u.scheme != "https" or u.netloc != "www.coupang.com" or not match:
        raise ValueError("상품 주소 오류")
    return match[1]


def fetch(url):
    if str(url) != BEST:
        product_id(url)
    with httpx.stream("GET", str(url), timeout=10, follow_redirects=False) as response:
        response.raise_for_status()
        if "text/html" not in response.headers.get("content-type", ""):
            raise ValueError("HTML 응답 필요")
        body = bytearray()
        for chunk in response.iter_bytes(65536):
            body.extend(chunk)
            if len(body) > 6000000:
                raise ValueError("응답 크기 초과")
    return body.decode("utf8")


def parse_listing(html, at, limit=100):
    if not 1 <= limit <= 100:
        raise ValueError("limit 1~100")
    soup = BeautifulSoup(html, "html.parser")
    root = soup.select_one("#best100Content, .best100Content, .best100-content") or soup
    rows = {}
    skipped = []
    duplicates = 0
    for a in root.select('a[href*="/vp/products/"]'):
        if a.find_parent(id="opSideProductList"):
            continue
        url = urljoin(BEST, a["href"])
        try:
            pid = product_id(url)
        except ValueError:
            skipped.append("상품 URL 오류")
            continue
        if pid in rows:
            duplicates += 1
            continue
        img = a.select_one("img")
        title = a.select_one(
            ".name, .prod-name, [class*='product-name'], [class*='productName']"
        )
        name = (
            title.get_text(" ", strip=True)
            if title
            else (img.get("alt", "") if img else "")
        )
        if not name:
            name = next(
                (
                    s
                    for s in a.stripped_strings
                    if len(s) > 2 and not s.isdigit() and s != "무료배송"
                ),
                "",
            )
        price = a.select_one(".price-value, .sale-price strong, [class*='priceValue']")
        amount = (
            re.search(r"[0-9][0-9,]*", price.get_text(strip=True)) if price else None
        )
        image = (
            urljoin(
                BEST,
                img.get("data-img-src") or img.get("data-src") or img.get("src", ""),
            )
            if img
            else None
        )
        if image and (
            urlsplit(image).scheme != "https"
            or urlsplit(image).netloc != "thumbnail.coupangcdn.com"
        ):
            image = None
        rating = a.select_one(".rating")
        count = a.select_one(".rating-total-count")
        try:
            p = Product(
                product_id=pid,
                rank=len(rows) + len(skipped) + 1,
                name=name.strip(),
                price_krw=int(amount[0].replace(",", "")) if amount else None,
                product_url=url,
                image_url=image,
                source_url=BEST,
                collected_at=at,
            )
            rows[pid] = Observation(
                product=p,
                stars=float(rating.get_text(strip=True)) if rating else None,
                reviews=int(count.get_text(strip=True).strip("()").replace(",", ""))
                if count
                else None,
            )
        except ValueError:
            skipped.append(pid)
        if len(rows) + len(skipped) >= limit:
            break
    if not rows:
        raise ValueError("상품 인식 실패. 접근 상태와 저장본을 확인하세요")
    return list(rows.values()), {
        "skipped": skipped,
        "duplicates": duplicates,
        "missing_price": sum(r.product.price_krw is None for r in rows.values()),
    }


def detail_from_html(product, html, at=None):
    if product_id(product.product_url) != product.product_id:
        raise ValueError("상품 ID 불일치")
    soup = BeautifulSoup(html, "html.parser")
    canonical = soup.select_one('link[rel="canonical"][href]')
    if (
        not canonical
        or product_id(urljoin(BEST, canonical["href"])) != product.product_id
    ):
        raise ValueError("상세 페이지 상품 확인 실패")
    evidence = []
    for i, node in enumerate(
        soup.select(
            ".prod-attr-item, .prod-description-attribute li, #productDetail table tr"
        )[:30]
    ):
        text = node.get_text(" ", strip=True)
        if text and len(text) <= 500:
            evidence.append(
                Evidence(
                    evidence_id=f"{product.product_id}-E{i + 1}",
                    source_url=product.product_url,
                    source_type="text",
                    excerpt=text,
                    locator=f"상품 정보 {i + 1}",
                    captured_at=at or datetime.now(KST),
                )
            )
    if not evidence:
        raise ValueError("상세 근거 없음. 수동 확인 필요")
    return with_images(ProductDetail(product=product, evidence=evidence))
