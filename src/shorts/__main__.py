import argparse
import sys
from datetime import date
from pathlib import Path

from shorts import episode
from shorts.collect import manual, ranking


def main() -> int:
    parser = argparse.ArgumentParser(prog="shorts")
    commands = parser.add_subparsers(dest="command", required=True)
    rec = commands.add_parser("record", help="직접 적은 CSV를 하루치 순위로 저장한다")
    rec.add_argument("csv", type=Path)
    rec.add_argument("--category", required=True)
    rec.add_argument("--date", type=date.fromisoformat, default=date.today())
    rec.add_argument("--data", type=Path, default=Path("data/snapshots"))
    new = commands.add_parser("new", help="7일 순위를 집계해 상품별 영상 폴더를 만든다")
    new.add_argument("--category", required=True)
    new.add_argument("--end", type=date.fromisoformat, required=True, help="집계 마지막 날 YYYY-MM-DD")
    new.add_argument("--top", type=int, default=5)
    new.add_argument("--data", type=Path, default=Path("data/snapshots"))
    new.add_argument("--out", type=Path, default=Path("episodes"))
    check = commands.add_parser("check", help="게시 전에 빠진 항목을 찾는다")
    check.add_argument("folder", type=Path)
    args = parser.parse_args()

    try:
        if args.command == "record":
            print(f"저장: {manual.record(args.csv, args.data, args.category, args.date)}")
            return 0
        if args.command == "new":
            week = ranking.load_week(args.data, args.category, args.end)
            source = "sample" if any(s["source"] == "sample" for s in week) else week[0]["source"]
            result = ranking.aggregate(week, args.top)
            for folder in episode.create(args.out, args.category, args.end, result, source):
                print(f"생성: {folder}")
            return 0
        problems = episode.check(args.folder)
    except (ValueError, OSError) as exc:
        print(f"오류: {exc}", file=sys.stderr)
        return 2
    print("\n".join(f"- {p}" for p in problems) or "통과")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
