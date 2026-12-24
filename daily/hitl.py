"""A's durable local HITL 1 gate. A run is one KST date and category."""

import json
from datetime import date, datetime, timedelta
from time import monotonic

from app.collection.history import KST
from app.collection.service import Collection
from app.shared.schemas import Product

from .details import collect, select

WAIT = "WAITING_SELECTION"
READY = "READY_FOR_ANALYSIS"
MANUAL = "MANUAL_REQUIRED"
BUSY = "COLLECTING_DETAIL"


class Conflict(ValueError):
    pass


class Reviews:
    def __init__(self, root):
        self.root = root
        self.svc = Collection(root / "ranking.sqlite", mode="manual")
        self.db = self.svc.history.db
        self.db.execute("""CREATE TABLE IF NOT EXISTS hitl1_events(
          job TEXT, revision INTEGER, stamp TEXT NOT NULL, actor TEXT NOT NULL,
          action TEXT NOT NULL, state TEXT NOT NULL, PRIMARY KEY(job,revision))""")

    def close(self):
        self.db.close()

    def jobs(self):
        return [
            r[0]
            for r in self.db.execute(
                "SELECT DISTINCT job FROM hitl1_events ORDER BY job DESC"
            )
        ]

    def load(self, job):
        row = self.db.execute(
            "SELECT state FROM hitl1_events WHERE job=? ORDER BY revision DESC LIMIT 1",
            (job,),
        ).fetchone()
        return json.loads(row[0]) if row else None

    def record(self, state, action, actor):
        state["revision"] += 1
        state["stamp"] = datetime.now(KST).isoformat()
        self.db.execute(
            "INSERT INTO hitl1_events VALUES(?,?,?,?,?,?)",
            (
                state["job"],
                state["revision"],
                state["stamp"],
                actor,
                action,
                json.dumps(state, ensure_ascii=False),
            ),
        )
        return state

    def prepare(self, day):
        job = f"ALL-{day.isoformat()}"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            prior = self.load(job)
            if prior:
                return prior
            rows = self.svc.history.rows("ALL", day)
            if not rows:
                raise Conflict("수집본 없음")
            products = [r.product for r in rows]
            report = self.svc.report(products)
            stats = {r.product.product_id: r for r in rows}
            folder = self.root / f"ad-{day:%Y%m%d}"
            first = select(self.svc, products, folder)
            priority = {p.product_id: i for i, p in enumerate(first)}
            curated = (folder / "top10.json").exists()
            pool = []
            for r in sorted(
                report,
                key=lambda r: (
                    priority.get(r["product_id"], 10),
                    -r["score"],
                    r["rank"],
                ),
            ):
                if r["video_status"]:
                    continue
                row = stats[r["product_id"]]
                pool.append(
                    {
                        "product": row.product.model_dump(mode="json"),
                        "stars": row.stars,
                        "reviews": row.reviews,
                        "delta": r["delta"],
                        "trend": r["status"],
                        "score": r["score"],
                        "streak": r["streak"],
                        "curated": curated and r["product_id"] in priority,
                    }
                )
            state = {
                "job": job,
                "day": day.isoformat(),
                "status": WAIT if pool else "EMPTY",
                "revision": 0,
                "count": len(rows),
                "pool": pool,
                "page": 0,
                "shown": 0,
                "selected": None,
            }
            return self.record(state, "prepare", "scheduler")

    def decide(self, job, revision, action, pid=None, *, runner=collect):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            s = self.load(job)
            if not s or s["revision"] != revision:
                raise Conflict("이미 처리됐거나 후보가 바뀌었습니다.")
            status = s["status"]
            if (
                status == BUSY
                and action == "recover"
                and datetime.now(KST) - datetime.fromisoformat(s["stamp"])
                > timedelta(minutes=3)
            ):
                s.update(status=MANUAL, reason="INTERRUPTED")
                return self.record(s, action, "local-A")
            if status not in (WAIT, MANUAL):
                raise Conflict("이미 종료되었거나 수집 중입니다.")
            if action == "cancel":
                s["status"] = "CANCELLED"
                return self.record(s, action, "local-A")
            if status == WAIT and action in ("next", "back", "forward"):
                target = {
                    "next": s["shown"] + 1,
                    "back": s["page"] - 1,
                    "forward": s["page"] + 1,
                }[action]
                if (
                    target < 0
                    or target * 10 >= len(s["pool"])
                    or (action == "forward" and target > s["shown"])
                ):
                    raise Conflict("더 이상 후보가 없습니다.")
                s.update(page=target, shown=max(target, s["shown"]))
                return self.record(s, action, "local-A")
            if status == MANUAL and action == "reselect":
                s.update(status=WAIT, selected=None, reason=None)
                return self.record(s, action, "local-A")
            if not (
                (status == WAIT and action == "approve")
                or (status == MANUAL and action == "retry" and pid == s["selected"])
            ):
                raise Conflict("잘못된 결정입니다.")
            p = next(
                (
                    Product.model_validate(c["product"])
                    for c in visible(s)
                    if c["product"]["product_id"] == pid
                ),
                None,
            )
            day = date.fromisoformat(s["day"])
            if not p or p not in [r.product for r in self.svc.history.rows("ALL", day)]:
                raise Conflict("현재 후보를 다시 확인하세요.")
            if any(
                r["video_status"]
                for r in self.svc.report([p])
                if r["product_id"] == pid
            ):
                raise Conflict("이미 제작 중이거나 완료된 상품입니다.")
            s.update(selected=pid, status=BUSY)
            self.record(s, action, "local-A")
        folder = self.root / f"ad-{day:%Y%m%d}"
        try:
            result = runner(
                [p],
                folder,
                monotonic() + 100,
                output=folder / "hitl1" / str(s["revision"]),
            )
            success = result["verified"] == 1 and result["selected"] == 1
            reason = result["status"][pid]
            path = result["path"] if success else None
        except Exception as exc:  # noqa: BLE001 - persist manual recovery without sensitive text
            success, reason, path = False, type(exc).__name__, None
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if self.load(job)["revision"] != s["revision"]:
                raise Conflict("이미 복구 처리되었습니다.")
            s.update(status=READY if success else MANUAL, reason=reason, path=path)
            return self.record(s, "detail", "worker")


def visible(state):
    i = 10 * state["page"]
    return state["pool"][i : i + 10]
