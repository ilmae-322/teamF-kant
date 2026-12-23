"""Public Coupang search results only. Never substitute a different offer."""

import re
from datetime import datetime
from urllib.parse import parse_qs, urlsplit

from app.shared.schemas import Evidence, ProductDetail

from .history import KST
from .images import with_images
from .source import BEST, product_id


class Missing(Exception):
    pass


def identity(url):
    q = parse_qs(urlsplit(str(url)).query, keep_blank_values=True)
    values = []
    for key in ("itemId", "vendorItemId"):
        parts = q.get(key, [])
        if len(parts) != 1 or not re.fullmatch("[0-9]+", parts[0]):
            raise ValueError("invalid option")
        values.append(parts[0])
    return (product_id(url), *values)


def query(p):
    return " ".join(re.sub(r"[,()+]", " ", p.name).split())[:120]


def find_link(p, cards):
    key = identity(p.product_url)
    if key[0] != p.product_id:
        raise Missing("INVALID_PRODUCT")
    for href, text in cards:
        try:
            if identity(href) == key and any(
                " ".join(line.split()) == " ".join(p.name.split())
                for line in text.splitlines()
            ):
                return href
        except ValueError:
            continue
    raise Missing("NO_EXACT_MATCH")


def parse_detail(p, url, text):
    key = identity(p.product_url)
    m = re.search(r"쿠팡상품번호\s*:\s*(\d+)\s*-\s*(\d+)\b", text)
    if not m or identity(url) != key or key[:2] != m.groups() or p.product_id != key[0]:
        raise Missing("DETAIL_MISMATCH")
    specs = []
    for line in reversed(text[: m.start()].strip().splitlines()):
        if not re.fullmatch(r"[^:\n]{1,40}: .{1,180}", line):
            break
        if not any(k in line for k in ("참조", "기한", "제조년월일", "식품 기능")):
            specs.append(line)
        if len(specs) == 6:
            break
    parts = [("상품 요약", s) for s in reversed(specs)]
    block = text[m.end() :].partition("필수 표기 정보")[2]
    info = re.split("필수 표기 정보|더보기|상품 리뷰|상품평", block)[0].strip()
    if "\t" in info and len(info) <= 3000:
        parts.append(("필수 표기 정보 발췌", info))
    if not parts:
        raise Missing("NO_EVIDENCE")
    now = datetime.now(KST)
    return with_images(
        ProductDetail(
            product=p,
            evidence=[
                Evidence(
                    evidence_id=f"A-{now:%Y%m%d}-{key[0]}-{key[1]}-{i}",
                    source_url=p.product_url,
                    source_type="text",
                    excerpt=value,
                    locator=label,
                    captured_at=now,
                )
                for i, (label, value) in enumerate(parts)
            ],
        )
    )


def check(page):
    u = urlsplit(page.url)
    if u.scheme != "https" or u.netloc != "www.coupang.com":
        raise Missing("REDIRECT")
    text = page.locator("body").inner_text()
    if any(
        s in text[:800]
        for s in ("사용권한이 없", "Access Denied", "로봇이 아닙니다", "접근이 제한")
    ):
        raise Missing("ACCESS_RESTRICTED")
    return text


def search(page, p):
    if not page.url.startswith("https://www.coupang.com/"):
        page.goto(BEST, wait_until="domcontentloaded")
    check(page)
    field = page.locator('input[name="q"]:visible').first
    field.fill(query(p))
    with page.expect_navigation(wait_until="domcontentloaded"):
        field.press("Enter")
    page.locator(
        'a[href*="/vp/products/"]:visible, body:has-text("Access Denied"), body:has-text("사용권한이 없"), body:has-text("검색결과가 없습니다")'
    ).first.wait_for(timeout=8000)
    check(page)
    if urlsplit(page.url).path != "/np/search" or parse_qs(
        urlsplit(page.url).query
    ).get("q") != [query(p)]:
        raise Missing("SEARCH_MISMATCH")
    links = page.locator('a[href*="/vp/products/"]:visible')
    if not links.count():
        raise Missing("NO_EXACT_MATCH")
    hit = find_link(p, links.evaluate_all("els => els.map(a => [a.href,a.innerText])"))
    cards = links.evaluate_all("els => els.map(a => a.href)")
    link = links.nth(cards.index(hit))
    if link.evaluate("a=>a.href") != hit:
        raise Missing("RESULT_CHANGED")
    if link.get_attribute("target") == "_self":
        with page.expect_navigation(wait_until="domcontentloaded"):
            link.click()
        detail = page
    else:
        with page.expect_popup(timeout=9000) as popup:
            link.click()
        detail = popup.value
    try:
        detail.wait_for_load_state("domcontentloaded", timeout=9000)
        try:
            check(detail)
        except Missing as exc:
            raise Missing("DETAIL_" + str(exc)) from exc
        detail.get_by_text("쿠팡상품번호", exact=False).first.wait_for()
        return parse_detail(p, detail.url, check(detail))
    finally:
        if detail is not page:
            detail.close()
        else:
            page.go_back(wait_until="domcontentloaded")


def run_browser(products, save, deadline):
    from time import monotonic

    from playwright.sync_api import Error, TimeoutError, sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=False, chromium_sandbox=True, timeout=12000
        )
        ctx = browser.new_context(locale="ko-KR", timezone_id="Asia/Seoul")
        ctx.set_default_timeout(4500)
        ctx.set_default_navigation_timeout(8500)
        page = ctx.new_page()
        for p in products:
            if monotonic() + 36 > deadline:
                break
            try:
                result = search(page, p)
            except Missing as exc:
                save(p, None, str(exc))
                if str(exc) in (
                    "ACCESS_RESTRICTED",
                    "REDIRECT",
                ):
                    for rest in products[products.index(p) + 1 :]:
                        save(rest, None, "SEARCH_STOPPED")
                    break
            except TimeoutError:
                if "Access Denied" in page.title():
                    save(p, None, "ACCESS_RESTRICTED")
                    for rest in products[products.index(p) + 1 :]:
                        save(rest, None, "SEARCH_STOPPED")
                    break
                save(p, None, "TIMEOUT")
            except (Error, ValueError) as exc:
                save(p, None, type(exc).__name__)
            else:
                save(p, result, "OK")
        browser.close()
