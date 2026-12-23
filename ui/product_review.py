"""Run from the project root using python -m streamlit run ui/product_review.py."""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import httpx
import streamlit as st

from app.collection.demo import demo
from app.collection.history import KST, Observation
from app.collection.service import Collection
from app.collection.source import BEST, parse_listing
from app.shared.contracts import candidate_hash
from app.shared.schemas import Product, ReviewRequest


def show_report(s, products):
    report = s.report(products)
    pool = s.filter_products(products, set())
    cols = st.columns(3)
    for col, label, value in zip(
        cols,
        ["관측 상품", "전일 대비 상승", "분석 후보"],
        [len(products), sum((r["delta"] or 0) > 0 for r in report), len(pool)],
    ):
        col.metric(label, value)
    st.caption(
        f"{report[0]['day']} · 한국 시간 기준 · 빈 변동값은 전날 비교 자료 없음 · 점수는 1차 필터용"
    )
    st.dataframe(
        [
            {
                "순위": r["rank"],
                "상품": r.get("name", r["product_id"]),
                "전일": r.get("previous_rank"),
                "변동": r["delta"],
                "구분": r["status"],
                "가격(원)": r.get("price_krw"),
                "연속 관측일": r.get("streak"),
                "점수": r.get("score"),
                "제작 상태": {"COMPLETED": "완료", "PROCESSING": "제작 중"}.get(
                    r.get("video_status"), "—"
                ),
            }
            for r in report
        ],
        hide_index=True,
    )
    st.write("상세 분석 순서")
    for n, p in enumerate(pool, 1):
        st.text(f"{n}. {p.name}")
    if not pool:
        st.info("분석할 신규·미제작 상품이 없습니다.")
    st.download_button(
        "후보 JSON 받기",
        json.dumps(
            [p.model_dump(mode="json") for p in pool], ensure_ascii=False, indent=2
        ),
        "products.json",
    )


def review(snapshot, post=None):
    data = snapshot.get("review")
    if (
        snapshot["status"] != "WAITING_SELECTION"
        or not data
        or data["stage"] != "product"
    ):
        st.info("상품 선택 대기 상태가 아닙니다.")
        return
    payload = snapshot["payload"]
    rejected = set(payload.get("rejected_product_ids", []))
    products = [
        Product.model_validate(item)
        for item in payload["products"]
        if item["product_id"] not in rejected
    ]
    if not products:
        st.info("남은 후보가 없습니다.")
        return
    key = data["review_id"] + data["target_hash"]
    index = st.radio(
        "검토할 상품",
        range(len(products)),
        format_func=lambda i: products[i].name,
        key=key,
    )
    product = products[index]
    st.text(f"표시 순위 {product.rank}위 · 상품 ID {product.product_id}")
    st.text(str(product.product_url))
    confirmed = st.checkbox(
        "이 상품을 상세 분석 대상으로 선택합니다", key=key + product.product_id
    )
    for col, (action, label) in zip(
        st.columns(3),
        [
            ("approve", "상품 승인"),
            ("reselect", "다른 후보 추천"),
            ("cancel", "작업 취소"),
        ],
        strict=True,
    ):
        if col.button(
            label, disabled=action == "approve" and not confirmed, key=key + action
        ):
            req = ReviewRequest(
                request_id=str(uuid4()),
                review_id=data["review_id"],
                target_hash=data["target_hash"],
                stage="product",
                action=action,
                product_id=None if action == "cancel" else product.product_id,
            )
            body = req.model_dump(mode="json", exclude_unset=True, exclude_none=True)
            if post:
                updated = post(body)
                st.session_state.review = (snapshot["job_id"], updated)
                st.rerun()
            else:
                st.info("모의 요청 미리보기 · 서버 전송 없음")
                st.json(body)


def backend():
    base = os.environ.get("COMMERCE_API", "http://127.0.0.1:8000").rstrip("/")
    if not re.fullmatch(
        r"https://[a-zA-Z0-9.-]+(:[0-9]+)?|http://(localhost|127\.0\.0\.1)(:[0-9]+)?",
        base,
    ):
        raise ValueError("API 주소 확인")
    token = st.text_input(
        "검토자 인증 토큰",
        type="password",
        on_change=lambda: st.session_state.pop("review", None),
    )
    if not token:
        return

    def call(method, path, body=None):
        r = httpx.request(
            method,
            base + path,
            headers={"Authorization": "Bearer " + token},
            json=body,
            timeout=10,
        )
        r.raise_for_status()
        return r.json() if r.content else {}

    url = st.text_input("베스트 URL", BEST)
    mode = st.selectbox("실행 모드", ["mock", "manual"])
    if st.button("작업 생성", disabled=url != BEST):
        request = st.session_state.setdefault("start" + mode, str(uuid4()))
        st.session_state["job"] = call(
            "POST", "/jobs", {"request_id": request, "source_url": url, "mode": mode}
        )["job_id"]
        del st.session_state["start" + mode]
    job = st.text_input("작업 ID", key="job")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", job):
        return
    path = f"/jobs/{job}"
    if st.button("승인 대상 조회"):
        st.session_state.pop("review", None)
        st.session_state.review = (job, call("GET", path))
    if st.session_state.get("review", (None,))[0] == job:
        data = st.session_state.review[1]
        st.caption(f"작업 {job} · {data.get('mode', '모드 미확인')}")
        review(data, lambda payload: call("POST", path + "/review", payload))


def main():
    st.title("상품 수집과 1차 검토")
    choice = st.segmented_control(
        "작업", ["모의 시연", "순위 가져오기", "팀 서버"], default="모의 시연"
    )
    if choice == "모의 시연":
        st.info("가상 상품 2개 · 3일치 예시 · 외부 저장 없음")
        s, p, c = demo()
        show_report(s, p)
        s.history.close()
        st.subheader("HITL 1 · 상품만 선택")
        review(
            {
                "status": "WAITING_SELECTION",
                "payload": {
                    "products": [
                        item.detail.product.model_dump(mode="json") for item in c
                    ]
                },
                "review": {
                    "stage": "product",
                    "review_id": "demo",
                    "target_hash": candidate_hash(c),
                },
            }
        )
    elif choice == "순위 가져오기":
        st.caption(BEST)
        st.write(
            "사용 허가된 전체 베스트 HTML 저장본 또는 날짜별 JSON을 올리세요. 이 컴퓨터의 로컬 DB에만 저장됩니다."
        )
        f = st.file_uploader("수집본", type=["html", "json"])
        d = st.date_input("조회일 / HTML 관측일", datetime.now(KST).date())
        t = st.time_input(
            "HTML 관측 시간 (한국)", datetime.now(KST).time().replace(microsecond=0)
        )
        Path("artifacts").mkdir(exist_ok=True)
        s = Collection("artifacts/ranking.sqlite", mode="manual")
        if st.button("가져오기", disabled=not f):
            if f.size > 6000000:
                raise ValueError("6MB 이하 파일 필요")
            if f.name.lower().endswith(".html"):
                rows, stats = parse_listing(
                    f.getvalue().decode("utf8"), datetime.combine(d, t, KST)
                )
                st.write("파싱 결과", stats)
                complete = False
            else:
                obj = json.loads(f.getvalue())
                rows = [Observation.model_validate(x) for x in obj["rows"]]
                complete = obj.get("complete") is True
            if not rows or rows[0].day != d:
                raise ValueError("조회일 확인")
            s.ingest(rows, complete=complete)
            st.success("로컬 기록 완료")
        rows = s.history.rows(s.scope, d)
        if rows:
            show_report(s, [r.product for r in rows])
        else:
            st.info("해당 날짜에 관측 자료가 없습니다.")
        s.history.close()
    elif choice == "팀 서버":
        backend()


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPStatusError as e:
        st.error(
            {
                401: "인증 실패",
                403: "검토 권한 없음",
                409: "이전 요청 또는 대상 변경. 재조회 필요",
            }.get(e.response.status_code, "서버 응답을 확인하세요.")
        )
    except httpx.HTTPError:
        st.error("통신 오류. 재전송 전에 서버에서 처리 여부를 확인하세요.")
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        st.error(
            "입력 형식, 관측일, 상품 ID, 기존 데이터와의 충돌 또는 검토 대상을 확인하세요."
        )
