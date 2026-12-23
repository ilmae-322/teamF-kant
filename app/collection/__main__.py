"""Single local ingestion. The scheduler owns timing, the backend owns writes."""

import argparse
import json
from pathlib import Path

from .service import Collection
from .source import BEST


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--snapshot", type=Path)
    source.add_argument("--authorized-live", action="store_true")
    source.add_argument("--mock", action="store_true")
    args = parser.parse_args()
    mode = "live" if args.authorized_live else "mock" if args.mock else "manual"
    Path("artifacts").mkdir(exist_ok=True)
    service = Collection(
        "artifacts/ranking.sqlite",
        mode=mode,
        snapshot=args.snapshot,
        allow_live=args.authorized_live,
    )
    try:
        products = service.collect_products(BEST)
        report = service.report(products)
        print(
            json.dumps(
                {
                    "mode": mode,
                    "count": len(products),
                    "diagnostics": service.stats,
                    "history": report,
                    "candidates": [
                        p.model_dump(mode="json")
                        for p in service.filter_products(products, set())
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    finally:
        service.history.close()


if __name__ == "__main__":
    main()
