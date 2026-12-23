"""Daily observations are independent from per-job approvals and exports."""

import sqlite3
from datetime import timedelta
from math import log10
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field

from app.shared.schemas import Product

from .storage import insert_observation, migrate, video

KST = ZoneInfo("Asia/Seoul")


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    product: Product
    stars: float | None = Field(default=None, ge=0, le=5)
    reviews: int | None = Field(default=None, ge=0)
    fit: float = Field(default=0, ge=0, le=100)

    @property
    def day(self):
        t = self.product.collected_at
        if t.utcoffset() is None:
            raise ValueError("시간대가 필요합니다")
        return t.astimezone(KST).date()


class History:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        try:
            migrate(self.db, Observation.model_validate_json)
        except Exception:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def record(self, scope, rows, *, mode, complete=False):
        if not rows or len(rows) > 100:
            raise ValueError("상품 1~100개 필요")
        day = rows[0].day
        if any(
            r.day != day
            or r.product.rank > 100
            or str(r.product.source_url) != str(rows[0].product.source_url)
            for r in rows
        ):
            raise ValueError("날짜, 출처 또는 순위 오류")
        stamp = max(r.product.collected_at.timestamp() for r in rows)
        rows = sorted(rows, key=lambda r: r.product.rank)
        if len({r.product.product_id for r in rows}) != len(rows) or len(
            {r.product.rank for r in rows}
        ) != len(rows):
            raise ValueError("상품 또는 순위 중복")
        if complete and [r.product.rank for r in rows] != list(range(1, len(rows) + 1)):
            raise ValueError("전체 수집 순위 누락")
        d = day.isoformat()
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT stamp,complete FROM collection_batches WHERE category_id=? AND ranking_date=?",
                (scope, d),
            ).fetchone()
            if old:
                if old[0] > stamp or (old[1] and not complete):
                    raise ValueError("기존 최신/완전 기록 보호")
                if not complete and len(rows) < len(self.rows(scope, day)):
                    raise ValueError("더 짧은 부분 수집본으로 덮어쓰기 금지")
                if old[0] == stamp and old[1] == complete:
                    if self.rows(scope, day) == rows:
                        return
                    raise ValueError("동일 시각 데이터 충돌")
                db.execute(
                    "DELETE FROM ranking_history WHERE category_id=? AND ranking_date=?",
                    (scope, d),
                )
            db.execute(
                "INSERT OR REPLACE INTO collection_batches VALUES(?,?,?,?)",
                (scope, d, stamp, complete),
            )
            for row in rows:
                insert_observation(db, scope, mode, d, row)

    def rows(self, scope, day):
        return [
            Observation.model_validate_json(x[0])
            for x in self.db.execute(
                "SELECT body FROM ranking_history WHERE category_id=? AND ranking_date=? ORDER BY rank",
                (scope, day.isoformat()),
            )
        ]

    def set_video_status(self, mode, pid, job, status):
        with self.db as db:
            db.execute("BEGIN IMMEDIATE")
            video(db, mode, pid, job, status)

    def finish(self, mode, pid, job):
        self.set_video_status(mode, pid, job, "COMPLETED")

    def report(self, scope, day):
        d = day.isoformat()
        prev = (day - timedelta(days=1)).isoformat()
        batches = dict(
            self.db.execute(
                "SELECT ranking_date,complete FROM collection_batches WHERE category_id=? AND ranking_date<=?",
                (scope, d),
            )
        )
        if d not in batches:
            return []
        seen = {}
        for date, pid, rank in self.db.execute(
            "SELECT ranking_date,product_id,rank FROM ranking_history WHERE category_id=? AND ranking_date<=?",
            (scope, d),
        ):
            seen.setdefault(pid, {})[date] = rank
        env = "mock" if scope.startswith("MOCK:") else "real"
        active = dict(
            self.db.execute(
                """SELECT product_id,status FROM video_history
        WHERE environment=? AND status IN ('PROCESSING','COMPLETED')""",
                (env,),
            )
        )
        out = []
        for r in self.rows(scope, day):
            p = r.product
            visits = seen[p.product_id]
            old = visits.get(prev)
            delta = old - p.rank if old else None
            if old:
                status = "상승" if delta > 0 else "하락" if delta < 0 else "유지"
            elif len(visits) == 1:
                status = "첫 관측"
            elif batches.get(prev):
                status = "재진입"
            else:
                status = "비교 불가"
            streak = 1
            while (day - timedelta(days=streak)).isoformat() in visits:
                streak += 1
            points = [
                30 * (101 - p.rank) / 100,
                25 * min(max(delta or 0, 0), 20) / 20,
                15 * min(streak, 7) / 7,
                15 * (r.stars or 0) / 5 * min(log10(1 + (r.reviews or 0)) / 4, 1),
                0.15 * r.fit,
            ]
            out.append(
                {
                    "product_id": p.product_id,
                    "name": p.name,
                    "rank": p.rank,
                    "price_krw": p.price_krw,
                    "previous_rank": old,
                    "delta": delta,
                    "status": status,
                    "streak": streak,
                    "score": round(sum(points), 2),
                    "base_score": round(sum(points[:4]), 2),
                    "category_id": scope,
                    "finished": active.get(p.product_id) == "COMPLETED",
                    "video_status": active.get(p.product_id),
                    "first_seen": min(visits),
                    "day": d,
                    "complete": bool(batches[d]),
                }
            )
        if batches[d]:
            for pid, v in sorted(seen.items()):
                if prev in v and d not in v:
                    out.append(
                        {
                            "product_id": pid,
                            "status": "이탈",
                            "category_id": scope,
                            "previous_rank": v[prev],
                            "day": d,
                            "rank": None,
                            "delta": None,
                        }
                    )
        return out
