import argparse
import os
import sys
from datetime import date
from pathlib import Path

from shorts import contracts, demo
from shorts.approval import decision, pipeline
from shorts.approval.sheet import LocalSheet
from shorts.product_agent import agent as product_agent
from shorts.ranking import manual, weekly
from shorts.script_agent import agent as script_agent
from shorts.video_agent import agent as video_agent

AGENTS = {"product": product_agent.run, "script": script_agent.run, "video": video_agent.run}
DEMO_AGENTS = {"product": demo.product, "script": demo.script, "video": demo.video}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shorts")
    parser.add_argument("--demo", action="store_true", help="가짜 에이전트와 연습용 시트를 쓴다")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="쿠팡 링크를 시트에 넣는다")
    add.add_argument("url")
    add.add_argument("--capture", action="append", default=[], help="캡처 주소. 여러 번 쓸 수 있다")
    add.add_argument("--by", required=True, help="등록한 사람")
    commands.add_parser("run", help="진행할 수 있는 상품을 모두 진행한다")
    commands.add_parser("list", help="상품별 상태를 본다")
    decide = commands.add_parser("decide", help="승인 요청에 답한다")
    decide.add_argument("id")
    decide.add_argument("answer", choices=["approve", "revise", "reject"])
    decide.add_argument("--by", required=True, help="승인자")
    decide.add_argument("--version", type=int, required=True, help="검토한 버전")
    decide.add_argument("--comment", default="", help="수정이나 거절 이유")
    for name, text in (("request", "승인을 다시 요청한다"), ("retry", "멈춘 단계부터 다시 한다")):
        commands.add_parser(name, help=text).add_argument("id")

    record = commands.add_parser("record", help="상품 고르기: 하루치 순위 CSV를 저장한다")
    record.add_argument("csv", type=Path)
    record.add_argument("--date", type=date.fromisoformat, default=date.today())
    rank = commands.add_parser("rank", help="상품 고르기: 7일 집계 순위를 본다")
    rank.add_argument("--end", type=date.fromisoformat, required=True, help="마지막 날 YYYY-MM-DD")
    rank.add_argument("--top", type=int, default=5)
    for command in (record, rank):
        command.add_argument("--category", required=True)
        command.add_argument("--data", type=Path, default=Path("data/snapshots"))
    return parser


def execute(args: argparse.Namespace) -> None:
    if args.command == "record":
        print(f"저장: {manual.record(args.csv, args.data, args.category, args.date)}")
        return
    if args.command == "rank":
        week = weekly.load_week(args.data, args.category, args.end)
        for item in weekly.aggregate(week, args.top):
            print(f"{item['rank']}위 {item['name']} ({item['score']}점)")
        return

    sheet = LocalSheet(Path("data/local") / ("demo.json" if args.demo else "sheet.json"))
    if args.command == "add":
        rows = sheet.rows()
        if any(row["url"] == args.url for row in rows):
            raise ValueError("이미 시트에 있는 링크입니다.")
        row = contracts.new_row(f"V{len(rows) + 1:03}", args.url, args.capture, args.by)
        sheet.save(row)
        print(f"추가: {row['id']}")
    elif args.command == "run":
        for row in sheet.rows():
            pipeline.run(sheet, row["id"], DEMO_AGENTS if args.demo else AGENTS)
        show(sheet)
    elif args.command == "list":
        show(sheet)
    elif args.command == "decide":
        approvers = {n.strip() for n in os.environ.get("APPROVERS", "").split(",") if n.strip()}
        if not approvers:
            raise ValueError("환경변수 APPROVERS에 승인자 이름을 쉼표로 구분해 넣으세요.")
        row = sheet.get(args.id)
        decision.decide(row, args.answer, args.by, args.version, approvers, args.comment)
        sheet.save(row)
        print(f"{row['id']}: {row['status']}")
    elif args.command == "request":
        pipeline.request_again(sheet, args.id)
    elif args.command == "retry":
        pipeline.retry(sheet, args.id)
        print("다시 할 준비가 됐습니다. run을 실행하세요.")


def show(sheet: LocalSheet) -> None:
    for row in sheet.rows():
        print(f"{row['id']} | {row['status']}" + (f" | {row['error']}" if row["error"] else ""))


def main() -> int:
    args = build_parser().parse_args()
    try:
        execute(args)
    except (ValueError, OSError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
