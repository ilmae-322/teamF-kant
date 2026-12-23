"""SQLite schema v2. The caller owns one IMMEDIATE transaction."""

import json
import re
from urllib.parse import parse_qs, urlsplit


def category_key(mode, category):
    category = category.strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{1,64}", category):
        raise ValueError("카테고리 ID 오류")
    return "MOCK:" + category if mode == "mock" else category


def insert_observation(db, category, mode, day, row):
    p = row.product
    if db.execute(
        "SELECT 1 FROM products WHERE product_id=? AND is_mock<>?",
        (p.product_id, mode == "mock"),
    ).fetchone():
        raise ValueError("모의 상품과 실제 상품의 ID가 겹칩니다")
    stamp = p.collected_at.timestamp()
    query = parse_qs(urlsplit(str(p.product_url)).query)
    db.execute(
        """INSERT INTO products(product_id,name,product_url,first_seen,last_seen,is_mock)
        VALUES(?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET
        first_seen=min(first_seen,excluded.first_seen),
        name=CASE WHEN excluded.last_seen>=last_seen THEN excluded.name ELSE name END,
        product_url=CASE WHEN excluded.last_seen>=last_seen THEN excluded.product_url ELSE product_url END,
        last_seen=max(last_seen,excluded.last_seen)""",
        (p.product_id, p.name, str(p.product_url), stamp, stamp, mode == "mock"),
    )
    db.execute(
        """INSERT INTO ranking_history
        (product_id,ranking_date,category_id,rank,price_krw,item_id,vendor_item_id,rating,review_count,mode,body)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (
            p.product_id,
            day,
            category,
            p.rank,
            p.price_krw,
            query.get("itemId", [None])[0],
            query.get("vendorItemId", [None])[0],
            row.stars,
            row.reviews,
            mode,
            row.model_dump_json(),
        ),
    )


def migrate(db, parse):
    db.execute("PRAGMA foreign_keys=ON")
    with db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 2:
            return
        if version != 0:
            raise ValueError("지원하지 않는 DB 버전")
        legacy = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily'"
        ).fetchone()
        db.execute("""CREATE TABLE products(
            product_id TEXT NOT NULL PRIMARY KEY,name TEXT NOT NULL,product_url TEXT NOT NULL,
            first_seen REAL NOT NULL,last_seen REAL NOT NULL,is_mock INTEGER NOT NULL CHECK(is_mock IN (0,1)))""")
        db.execute("""CREATE TABLE collection_batches(
            category_id TEXT NOT NULL, ranking_date TEXT NOT NULL, stamp REAL NOT NULL,
            complete INTEGER NOT NULL CHECK(complete IN (0,1)),PRIMARY KEY(category_id,ranking_date))""")
        db.execute("""CREATE TABLE ranking_history(
            product_id TEXT NOT NULL REFERENCES products(product_id),
            ranking_date TEXT NOT NULL, category_id TEXT NOT NULL,
            rank INTEGER NOT NULL CHECK(rank BETWEEN 1 AND 100),
            price_krw INTEGER,item_id TEXT,vendor_item_id TEXT,rating REAL,review_count INTEGER,
            mode TEXT NOT NULL,body TEXT NOT NULL,
            PRIMARY KEY(product_id,ranking_date,category_id),
            UNIQUE(category_id,ranking_date,rank),
            FOREIGN KEY(category_id,ranking_date) REFERENCES collection_batches(category_id,ranking_date))""")
        db.execute("""CREATE TABLE video_history(
            video_id TEXT NOT NULL PRIMARY KEY,product_id TEXT NOT NULL REFERENCES products(product_id),
            job_id TEXT NOT NULL,environment TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('PROCESSING','COMPLETED','FAILED','CANCELLED')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(environment,product_id,job_id))""")
        db.execute("""CREATE UNIQUE INDEX one_active_video ON video_history(environment,product_id)
                   WHERE status IN ('PROCESSING','COMPLETED')""")
        if legacy:
            for scope, d, stamp, complete in db.execute("SELECT * FROM batches"):
                mode, source = scope.split("|", 1)
                if (
                    source != "https://www.coupang.com/np/best100/bestseller"
                    or mode not in ("manual", "live", "mock")
                ):
                    raise ValueError("기존 수집 범위 확인 필요")
                cat = category_key(mode, "ALL")
                db.execute(
                    "INSERT INTO collection_batches VALUES(?,?,?,?)",
                    (cat, d, stamp, complete),
                )
                for pid, rank, body in db.execute(
                    "SELECT id,rank,body FROM daily WHERE scope=? AND day=?", (scope, d)
                ):
                    row = parse(body)
                    if (
                        row.product.product_id,
                        row.product.rank,
                        row.day.isoformat(),
                    ) != (pid, rank, d):
                        raise ValueError("기존 이력 불일치")
                    insert_observation(db, cat, mode, d, row)
            if (
                db.execute("SELECT count(*) FROM daily").fetchone()
                != db.execute("SELECT count(*) FROM ranking_history").fetchone()
            ):
                raise ValueError("이전 건수 불일치")
            for mode, pid, job in db.execute("SELECT mode,id,job FROM finished"):
                video(db, mode, pid, job, "COMPLETED")
            for table in ("daily", "batches", "finished"):
                db.execute(f"ALTER TABLE {table} RENAME TO legacy_v1_{table}")
        db.execute("PRAGMA user_version=2")


def video(db, mode, pid, job, status):
    env = "mock" if mode == "mock" else "real"
    vid = json.dumps([env, pid, job], separators=(",", ":"))
    old = db.execute(
        "SELECT status FROM video_history WHERE video_id=?", (vid,)
    ).fetchone()
    if old:
        if old[0] == status:
            return
        if old[0] != "PROCESSING":
            raise ValueError("종료된 제작 건의 상태를 변경할 수 없습니다")
        db.execute(
            "UPDATE video_history SET status=?,updated_at=CURRENT_TIMESTAMP WHERE video_id=?",
            (status, vid),
        )
    else:
        db.execute(
            "INSERT INTO video_history(video_id,product_id,job_id,environment,status) VALUES(?,?,?,?,?)",
            (vid, pid, job, env, status),
        )
