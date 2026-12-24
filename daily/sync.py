import hmac
import json
import os
import re
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httplib2
from google.oauth2.credentials import Credentials
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build

from app.collection.history import KST, Observation
from app.collection.service import Collection
from app.collection.source import BEST, product_id
from daily.collect import capture

ROOT = Path("artifacts")
CLOCK = ROOT / "clock"
HEADS = [
    [
        "관측일",
        "첫 노출 위치",
        "상품ID",
        "상품명",
        "표시가(원)",
        "별점",
        "리뷰 수",
        "상품 URL",
        "이미지 URL",
        "수집 시각(KST)",
        "출처 URL",
    ],
    ["날짜", "카테고리", "순위", "상품ID", "상품명"],
]
TABS = ["상품목록", "순위기록"]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sheet_id():
    value = os.environ.get("DAILY_SHEET_ID", "").strip()
    require(value, "DAILY_SHEET_ID required")
    return value


def parse(cards, at):
    seen = {}
    require(60 <= len(cards) <= 100, "partial list")
    for pos, c in enumerate(cards, 1):
        pid = product_id(c["url"])
        if pid in seen:
            continue
        desc = c["description"]
        raw = c["raw"]
        name = desc[0].strip()
        price = re.search(r"^([0-9,]+)원$", raw, re.M)
        require(
            price
            and name
            and name in raw
            and c["image"].startswith("https://thumbnail.coupangcdn.com/"),
            "card mismatch",
        )
        stars = next(
            (float(x) for x in desc[1:] if re.fullmatch(r"[0-5](?:\.5)?", x)), None
        )
        count = re.search(r"^\(([0-9,]+)\)$", raw, re.M)
        seen[pid] = Observation.model_validate(
            dict(
                product=dict(
                    product_id=pid,
                    rank=pos,
                    name=name,
                    price_krw=int(price[1].replace(",", "")),
                    product_url=c["url"],
                    image_url=c["image"],
                    source_url=BEST,
                    collected_at=at,
                ),
                stars=stars,
                reviews=int(count[1].replace(",", "")) if count else None,
            )
        )
    require(len(seen) >= 40, "insufficient unique products")
    return list(seen.values())


def tables(rows, day):
    items, ranks = [], []
    for r in rows:
        p = r.product
        require(
            r.day.isoformat() == day
            and str(p.source_url) == BEST
            and product_id(p.product_url) == p.product_id,
            "source mismatch",
        )
        items.append(
            [
                day,
                p.rank,
                p.product_id,
                p.name,
                p.price_krw,
                r.stars,
                r.reviews,
                str(p.product_url),
                str(p.image_url),
                p.collected_at.astimezone(KST).strftime("%H:%M:%S"),
                BEST,
            ]
        )
        ranks.append([day, "전체", p.rank, p.product_id, p.name])
    require(len(items) == len({r[2] for r in items}) and items, "duplicate")
    return [items, ranks]


def api():
    cred = Credentials.from_authorized_user_file(
        os.environ.get("DAILY_GOOGLE_TOKEN_PATH") or "secrets/workspace_token.json"
    )
    return build(
        "sheets",
        "v4",
        http=AuthorizedHttp(cred, http=httplib2.Http(timeout=22)),
        cache_discovery=False,
    ).spreadsheets()


def read(s):
    result = (
        s.values()
        .batchGet(
            spreadsheetId=sheet_id(),
            ranges=["'상품목록'!A:K", "'순위기록'!A:E"],
            valueRenderOption="FORMULA",
        )
        .execute(num_retries=0)
    )
    return [x["values"] for x in result["valueRanges"]]


def pending(data, target, day):
    changes = []
    for idx, (sheet, new) in enumerate(zip(data, target, strict=True)):
        require(sheet[0] == HEADS[idx], "sheet header changed")
        key = 2 + idx
        current = [
            r for r in sheet[1:] if r and r[0] == day and (not idx or r[1] == "전체")
        ]
        existing = {r[key]: r for r in current}
        intended = {r[key]: ["" if v is None else v for v in r] for r in new}
        require(
            len(existing) == len(current)
            and all(intended.get(k) == v for k, v in existing.items()),
            "same-day data conflict",
        )
        changes.append([r for r in new if r[key] not in existing])
    return changes


def write(s, data, target, day):
    changes = pending(data, target, day)
    if not any(changes):
        return 0
    sheets = {
        x["properties"]["title"]: x["properties"]
        for x in s.get(
            spreadsheetId=sheet_id(),
            fields="sheets(properties(sheetId,title,gridProperties(rowCount)))",
        ).execute()["sheets"]
    }
    req = []
    for i, rows in enumerate(changes):
        if not rows:
            continue
        props = sheets[TABS[i]]
        sid = props["sheetId"]
        start = len(data[i])
        end = start + len(rows)
        if end > props["gridProperties"]["rowCount"]:
            req.append(
                {
                    "appendDimension": {
                        "sheetId": sid,
                        "dimension": "ROWS",
                        "length": end - props["gridProperties"]["rowCount"],
                    }
                }
            )

        def cell(v):
            if v is None:
                return {}
            return {
                "userEnteredValue": {
                    "stringValue" if isinstance(v, str) else "numberValue": v
                }
            }

        req.append(
            {
                "updateCells": {
                    "start": {"sheetId": sid, "rowIndex": start, "columnIndex": 0},
                    "rows": [{"values": [cell(x) for x in r]} for r in rows],
                    "fields": "userEnteredValue",
                }
            }
        )
        if start > 1:
            req.append(
                {
                    "copyPaste": {
                        "source": dict(
                            sheetId=sid,
                            startRowIndex=1,
                            endRowIndex=2,
                            startColumnIndex=0,
                            endColumnIndex=len(rows[0]),
                        ),
                        "destination": dict(
                            sheetId=sid,
                            startRowIndex=start,
                            endRowIndex=end,
                            startColumnIndex=0,
                            endColumnIndex=len(rows[0]),
                        ),
                        "pasteType": "PASTE_FORMAT",
                    }
                }
            )
    require(read(s) == data, "concurrent edit")
    try:
        s.batchUpdate(spreadsheetId=sheet_id(), body={"requests": req}).execute(
            num_retries=0
        )
    except Exception:
        if any(pending(read(s), target, day)):
            raise
    require(not any(pending(read(s), target, day)), "readback failed")
    return sum(map(len, changes))


def sync():
    from daily.hitl import Reviews, visible

    sheet_id()  # Fail before opening the browser.
    now = datetime.now(KST)
    day = now.date().isoformat()
    path = ROOT / f"coupang-{now:%Y%m%d}.json"
    if not path.exists():
        cards = capture()
        rows = parse(cards, now)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(
                dict(complete=False, rows=[r.model_dump(mode="json") for r in rows]),
                ensure_ascii=False,
                indent=2,
            )
        )
        tmp.replace(path)
    rows = [Observation.model_validate(x) for x in json.loads(path.read_text())["rows"]]
    target = tables(rows, day)
    svc = Collection(ROOT / "ranking.sqlite", mode="manual")
    try:
        svc.ingest(rows)
    finally:
        svc.history.close()
    s = api()
    written = write(s, read(s), target, day)
    reviews = Reviews(ROOT)
    try:
        state = reviews.prepare(now.date())
    finally:
        reviews.close()
    return dict(
        day=day,
        products=len(rows),
        added_rows=written,
        verified=True,
        job=state["job"],
        status=state["status"],
        eligible=len(state["pool"]),
        candidates=len(visible(state)),
        detail_requests=0,
    )


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/daily" or not hmac.compare_digest(
            self.headers.get("X-Sync-Key", ""), (CLOCK / "token").read_text()
        ):
            self.send_error(403)
            return
        try:
            result = sync()
            code = 200
        except Exception as exc:
            result = dict(
                verified=False,
                error=type(exc).__name__,
                location=__import__("traceback").extract_tb(exc.__traceback__)[-1].name,
            )
            code = 502
        msg = json.dumps(result)
        print(msg, flush=True)
        with (CLOCK / "runs.jsonl").open("a") as f:
            f.write(
                json.dumps(dict(time=datetime.now(KST).isoformat(), **result)) + "\n"
            )
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(msg.encode())


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", 18749), Handler).serve_forever()
