"""Local HITL 1 review. Run from the repository root."""

import hmac
import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st

from app.collection.creative_bridge import configured, run_once
from app.collection.handoff import convert
from app.collection.history import KST
from daily.hitl import BUSY, MANUAL, READY, WAIT, Conflict, Reviews, visible

ROOT = Path("artifacts")
st.set_page_config(
    page_title="상품 검토 · Commerce AI",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(
    """<style>
.block-container{max-width:1160px;padding-top:3rem}
[data-testid="stAppViewContainer"]{background:#f4f7fb;color:#162a43}
[data-testid="stVerticalBlockBorderWrapper"]{background:white;border-radius:16px}
[data-testid="stMetricValue"]{font-weight:650}
.eyebrow{color:#066957;font-size:13px;letter-spacing:1.4px;font-weight:750}
h1,h2,h3{letter-spacing:-.04em}
</style>""",
    unsafe_allow_html=True,
)


def authenticated():
    key = ROOT / "clock" / "review.key"
    value = st.session_state.get("checked", "")
    return bool(
        value
        and key.is_file()
        and hmac.compare_digest(value.encode(), key.read_bytes().strip())
    )


def access():
    if authenticated():
        st.success("A 검토자 인증 완료")
        if st.button("잠금"):
            st.session_state.pop("checked", None)
            st.rerun()
    else:
        with st.form("login", clear_on_submit=True):
            value = st.text_input(
                "검토자 키",
                type="password",
                help="artifacts/clock/review.key 파일의 값을 입력하세요.",
            )
            if st.form_submit_button("검토자 인증"):
                st.session_state.checked = value.strip()
                if authenticated():
                    st.rerun()
                st.session_state.pop("checked", None)
                st.error("검토자 키를 확인하세요.")


def act(s, action, pid=None):
    if not authenticated():
        st.error("검토자 인증이 필요합니다.")
        return
    db = Reviews(ROOT)
    try:
        with st.spinner("선택 상품 확인 중…" if pid else "결정 저장 중…"):
            db.decide(s["job"], s["revision"], action, pid)
    except Conflict as exc:
        st.session_state.notice = str(exc)
    finally:
        db.close()
    st.rerun()


@st.dialog("이 상품으로 진행할까요?")
def confirm(s, p):
    st.text(p["name"])
    st.caption(f"상품 ID {p['product_id']} · {s['day']} · 전체 카테고리")
    st.write(
        "이 상품 한 건의 상세 정보를 확인합니다. 당일 근거가 없으면 Chrome에서 검색하며 접근이 제한되면 수동 확인으로 전환합니다."
    )
    st.caption("영상 생성이나 광고 게시가 진행되지 않습니다.")
    if st.button(
        "선택 확정 및 상세 수집",
        type="primary",
        key=f"approve-{s['job']}-{s['revision']}-{p['product_id']}",
    ):
        act(s, "approve", p["product_id"])


def card(s, r, n):
    p = r["product"]
    with st.container(border=True):
        left, right = st.columns([1, 2.2])
        with left:
            st.caption(f"후보 {n:02d}  ·  {p['rank']}위")
            if (p["image_url"] or "").startswith("https://thumbnail.coupangcdn.com/"):
                st.image(p["image_url"], width="stretch")
        with right:
            st.text(p["name"])
            delta = r["delta"]
            trend = r["trend"] if not delta else f"{r['trend']} {abs(delta)}위"
            price = (
                f"{p['price_krw']:,}원" if p["price_krw"] is not None else "가격 미확인"
            )
            st.write(f"**{price}**　·　{trend}")
            reviews = f"{r['reviews']:,}건" if r["reviews"] is not None else "미확인"
            st.caption(
                f"★ {r['stars'] or '—'}　리뷰 {reviews}　·　연속 {r['streak']}일"
            )
            st.caption(f"추천 점수 {r['score']:.2f}　·　미제작")
        if st.button(
            "상품 선택",
            key=f"{s['job']}-{s['revision']}-{p['product_id']}",
            width="stretch",
            disabled=not authenticated(),
        ):
            confirm(s, p)


def main():
    st.markdown(
        '<div class="eyebrow">COMMERCE AI　/　HITL 01</div>', unsafe_allow_html=True
    )
    st.title("광고 상품 검토")
    db = Reviews(ROOT)
    try:
        jobs = db.jobs()
        if not jobs:
            st.info("등록된 후보가 없습니다. 오후 1시 수집 후 새로고침하세요.")
            return
        with st.sidebar:
            st.subheader("검토 설정")
            job = st.selectbox(
                "수집일 · 전체 카테고리", jobs, format_func=lambda j: j[4:]
            )
            access()
            st.caption("오후 1시 · 한국 시간")
        s = db.load(job)
    finally:
        db.close()
    if st.session_state.get("notice"):
        st.warning(st.session_state.pop("notice"))
    locked = not authenticated()
    if locked:
        with st.expander(
            "검토자 인증 후 선택과 재추천을 사용할 수 있어요", expanded=True
        ):
            st.caption(
                "왼쪽 사이드바의 검토 설정에서 인증하세요. 키는 프로젝트의 artifacts/clock/review.key 에 있습니다."
            )
    st.caption(f"{s['day']}  ·  전체 카테고리  /  {s['job']}  ·  {s['status']}")
    if s["status"] in ("EMPTY", "CANCELLED"):
        st.info(
            "후보가 없습니다."
            if s["status"] == "EMPTY"
            else "선택이 취소된 작업입니다."
        )
        return
    if s["status"] != WAIT:
        p = next(
            r["product"]
            for r in visible(s)
            if r["product"]["product_id"] == s["selected"]
        )
        st.subheader("선택한 상품")
        st.text(p["name"])
        if s["status"] == READY:
            st.success("HITL 1 완료 · 상품 상세 근거를 확보했습니다.")
            st.caption(
                {
                    "BROWSER_IMPORT": "일반 브라우저 확인본",
                    "CACHED": "자동 수집 캐시",
                    "OK": "자동 수집",
                }.get(s["reason"], s["reason"])
            )
            if not locked:
                detail = convert(json.loads(Path(s["path"]).read_text()))
                row = next(
                    r for r in s["pool"] if r["product"]["product_id"] == s["selected"]
                )
                if detail.product.model_dump(mode="json") != row["product"]:
                    st.error("승인한 상품과 수집본이 다릅니다.")
                    return
                st.download_button(
                    "B 전달용 JSON 받기",
                    json.dumps(
                        [detail.model_dump(mode="json")], ensure_ascii=False, indent=2
                    ),
                    f"{job}-product-details.json",
                    "application/json",
                )
                try:
                    if configured():
                        with st.spinner("B 상품 특징 분석 중"):
                            candidate = run_once(
                                detail, row["score"], Path(s["path"]).parent
                            )
                        st.success("B 분석 완료 · HITL 2 검토 대기")
                        for feature in candidate.features:
                            st.text(feature.claim)
                        st.download_button(
                            "B 후보 JSON 받기",
                            candidate.model_dump_json(indent=2),
                            "candidate.json",
                            "application/json",
                        )
                    else:
                        st.caption("B 구현 연결 대기 · v0.2 인계 자료 준비 완료")
                except (OSError, ValueError, TypeError, subprocess.SubprocessError):
                    st.error("B 설정 및 team-b 실행 기록 확인 필요 · 자동 재전송 중지")
        elif s["status"] == MANUAL:
            st.warning(f"상세 확인이 필요합니다 · {s['reason']}")
            st.caption(
                "수동 확인본을 준비한 뒤 다시 확인하거나 다른 상품을 선택하세요."
            )
            if st.button("선택 상품 다시 확인", disabled=locked):
                act(s, "retry", p["product_id"])
            if st.button("다른 상품 선택", disabled=locked):
                act(s, "reselect")
        elif s["status"] == BUSY:
            st.info("상세 수집 중입니다. 잠시 후 새로고침하세요.")
            if datetime.now(KST) - datetime.fromisoformat(s["stamp"]) > timedelta(
                minutes=3
            ) and st.button("중단된 수집 복구", disabled=locked):
                act(s, "recover")
        return
    count = len(s["pool"])
    offset = s["page"] * 10
    a, b, c = st.columns(3)
    a.metric("수집한 상품", f"{s['count']}개")
    b.metric("추천 가능", f"{count}개")
    c.metric("아직 보지 않은 상품", f"{max(0, count - 10 * (s['shown'] + 1))}개")
    st.divider()
    st.subheader(f"추천 후보 {offset + 1}–{min(offset + 10, count)}")
    st.caption(
        "제작 중·완료 상품 제외 · 기존 선정본 우선 · 순위, 상승폭, 연속 관측일, 평점·리뷰, 적합도 반영"
    )
    a, b, c = st.columns([1, 1, 2])
    for col, action, label, blocked in [
        (a, "back", "이전 후보", not s["page"]),
        (b, "forward", "다음 후보", s["page"] >= s["shown"]),
        (c, "next", "다른 후보 추천", (s["shown"] + 1) * 10 >= count),
    ]:
        if col.button(
            label,
            disabled=locked or blocked,
            width="stretch",
            type="primary" if action == "next" else "secondary",
            key=f"{job}-{s['revision']}-{action}",
        ):
            act(s, action)
    if (s["shown"] + 1) * 10 >= count:
        st.info("모든 후보를 확인했어요. 이전 후보도 다시 선택할 수 있어요.")
    for i, r in enumerate(visible(s)):
        if i % 2 == 0:
            cols = st.columns(2)
        with cols[i % 2]:
            card(s, r, offset + i + 1)
    with st.expander("작업 취소"):
        if st.button("이 날짜의 선택을 종료합니다", disabled=locked):
            act(s, "cancel")


if __name__ == "__main__":
    main()
