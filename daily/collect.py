import json
from pathlib import Path

from playwright.sync_api import TimeoutError as PWTimeout
from playwright.sync_api import sync_playwright

from app.collection.source import BEST


def capture():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=False, chromium_sandbox=True
        )
        page = browser.new_page(locale="ko-KR", timezone_id="Asia/Seoul")
        res = page.goto(BEST, wait_until="domcontentloaded", timeout=35000)
        print("page", res.status, page.title()[:45], flush=True)
        if not res.ok or page.url != BEST:
            raise RuntimeError("source unavailable")
        grid = page.locator('.best100-product-grid a[href*="/vp/products/"]')
        grid.first.wait_for(timeout=15000)
        if "전체 카테고리 베스트" not in page.locator("body").inner_text():
            raise ValueError("unexpected category")
        for _ in range(6):
            n = grid.count()
            page.keyboard.press("End")
            try:
                page.wait_for_function(
                    """n=>document.querySelectorAll('.best100-product-grid a[href*="/vp/products/"]').length>n""",
                    arg=n,
                    timeout=4500,
                )
            except PWTimeout:
                break
        cards = grid.evaluate_all(
            """aa=>aa.slice(0,100).map(a=>({url:a.href,raw:a.innerText,image:a.querySelector('img')?.src,description:[...a.querySelectorAll('[aria-label], [title],img')].map(x=>[x.ariaLabel,x.title,x.alt].filter(Boolean).join(' ')).filter(Boolean)}))"""
        )
        browser.close()
        return cards


if __name__ == "__main__":
    cards = capture()
    print(len(cards), cards[0]["description"][:6])
    Path("artifacts/browser-test.json").write_text(
        json.dumps(cards, ensure_ascii=False)
    )
