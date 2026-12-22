"""정리된 시트를 읽고 쓰는 곳.

지금은 내 컴퓨터의 JSON 파일을 시트처럼 쓴다. 구글 시트를 붙일 때는
rows, get, save가 똑같은 클래스를 만들어 __main__.py에서 바꿔 끼운다.
"""

import json
from pathlib import Path

from shorts.contracts import Row


class LocalSheet:
    def __init__(self, path: Path):
        self.path = path

    def rows(self) -> list[Row]:
        if not self.path.exists():
            return []
        return json.loads(self.path.read_text(encoding="utf-8"))

    def get(self, row_id: str) -> Row:
        for row in self.rows():
            if row["id"] == row_id:
                return row
        raise ValueError(f"시트에 없는 상품 번호입니다: {row_id}")

    def save(self, row: Row) -> None:
        rows = self.rows()
        for index, old in enumerate(rows):
            if old["id"] == row["id"]:
                rows[index] = row
                break
        else:
            rows.append(row)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.path.with_suffix(".tmp")
        temp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(self.path)  # 저장하다 멈춰도 기존 파일이 깨지지 않는다.
