import json
from html import escape
from time import monotonic
from urllib.parse import urlencode

from app.collection.history import KST
from app.collection.images import with_images
from app.collection.search import identity, query, run_browser
from app.shared.schemas import ProductDetail


def select(svc, products, folder):
    # Preserve a curated shortlist only for its own daily snapshot.
    path = folder / "top10.json"
    if not path.exists():
        return svc.filter_products(products, set())
    eligible = {r["product_id"] for r in svc.report(products) if not r["video_status"]}
    by_id = {p.product_id: p for p in products}
    chosen = []
    for item in json.loads(path.read_text()):
        p = by_id[item["product"]["product_id"]]
        if (
            p.model_dump(mode="json") != item["product"]
            or p in chosen
            or len(chosen) >= 10
        ):
            raise ValueError("invalid shortlist")
        if p.product_id in eligible:
            chosen.append(p)
    return chosen


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    tmp.replace(path)


def collect(products, folder, deadline, runner=run_browser, *, output=None):
    out = output or folder / "daily-search"
    out.mkdir(parents=True, exist_ok=True)
    path = out / "product-details.json"
    cache = {}
    auto_path = out / "automatic.json"
    states = {}
    manual = folder / "search" / "product-details.json"
    for source, label in [(auto_path, "CACHED"), (manual, "BROWSER_IMPORT")]:
        if not source.exists():
            continue
        for row in json.loads(source.read_text()):
            d = ProductDetail.model_validate(row)
            p = d.product
            if (
                p in products
                and p.product_id not in cache
                and d.evidence
                and identity(p.product_url)[0] == p.product_id
                and all(
                    (
                        e.source_url == p.product_url
                        or (e.source_type == "image" and e.source_url == p.image_url)
                    )
                    and e.captured_at.tzinfo
                    and e.captured_at.astimezone(KST).date()
                    == p.collected_at.astimezone(KST).date()
                    for e in d.evidence
                )
            ):
                cache[p.product_id] = with_images(d)
                states[p.product_id] = label
    pending = [p for p in products if p.product_id not in cache]
    states.update({p.product_id: "BUDGET_EXCEEDED" for p in pending})

    def persist():
        write_json(
            auto_path,
            [
                d.model_dump(mode="json")
                for pid, d in cache.items()
                if states[pid] in ("OK", "CACHED")
            ],
        )
        write_json(
            path,
            [
                cache[p.product_id].model_dump(mode="json")
                for p in products
                if p.product_id in cache
            ],
        )
        write_json(
            out / "status.json",
            [
                {
                    "product_id": p.product_id,
                    "name": p.name,
                    "query": query(p),
                    "status": states[p.product_id],
                    "ready_for_script": False,
                }
                for p in products
            ],
        )

        items = []
        for p in products:
            if p.product_id not in cache:
                url = "https://www.coupang.com/np/search?" + urlencode({"q": query(p)})
                items.append(
                    f'<li><a href="{escape(url)}">{escape(p.name)}</a> · {escape(p.product_id)} · {escape(states[p.product_id])}</li>'
                )
        (out / "pending.html").write_text(
            "<!doctype html><meta charset=utf-8><title>수동 확인</title><h1>상세 정보 확인 대기 "
            + str(len(items))
            + "건</h1><ol>"
            + "".join(items)
            + "</ol>"
        )

    def save(p, d, status):
        if d is not None:
            cache[p.product_id] = with_images(d)
        states[p.product_id] = status
        persist()

    if pending and monotonic() + 48 < deadline:
        try:
            runner(pending, save, deadline)
        except Exception as exc:  # noqa: BLE001 - retain earlier results on browser failure
            for p in pending:
                if states[p.product_id] == "BUDGET_EXCEEDED":
                    states[p.product_id] = type(exc).__name__
    persist()
    return {
        "selected": len(products),
        "verified": len(cache),
        "pending": len(products) - len(cache),
        "cached": list(states.values()).count("CACHED"),
        "imported": list(states.values()).count("BROWSER_IMPORT"),
        "automatic": list(states.values()).count("OK"),
        "path": str(path),
        "status": states,
    }
