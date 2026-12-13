"""预演 CLI：读取名册 CSV，输出逐行预演结果（每行一个 JSON 对象）。"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

from importers.mappers.member_roster import MemberRosterMapper
from importers.stubs import InMemoryStaffDirectory

DEFAULT_IMPORT_DATE = "2026-11-20"
DEFAULT_ORG_ID = "org-demo-member-space"
DEFAULT_SITE_ID = "site-demo-hq"


def load_table(path: str | Path) -> tuple[list[str], list[Mapping[str, str]]]:
    """读取 CSV：兼容 UTF-8 BOM、短行补空、空行保留为全空行。"""
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        records = list(csv.reader(handle))
    if not records:
        return [], []
    header = [cell.strip() for cell in records[0]]
    width = len(header)
    rows: list[Mapping[str, str]] = []
    for record in records[1:]:
        padded = list(record) + [""] * (width - len(record))
        rows.append({header[index]: padded[index] for index in range(width)})
    return header, rows


def build_mapper(
    import_date: date,
    org_id: str = DEFAULT_ORG_ID,
    site_id: str = DEFAULT_SITE_ID,
) -> MemberRosterMapper:
    return MemberRosterMapper(
        org_id=org_id,
        site_id=site_id,
        import_date=import_date,
        staff_directory=InMemoryStaffDirectory(),
    )


def dump_preview(rows: Sequence[Mapping[str, object]], out_path: str | Path) -> Path:
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="会员名册预演：源列到目标对象")
    parser.add_argument("csv_path", help="名册 CSV 路径")
    parser.add_argument("--out", required=True, help="预演结果输出路径（每行一个 JSON 对象）")
    parser.add_argument("--import-date", default=DEFAULT_IMPORT_DATE, help="导入日期，YYYY-MM-DD")
    parser.add_argument("--org-id", default=DEFAULT_ORG_ID)
    parser.add_argument("--site-id", default=DEFAULT_SITE_ID)
    args = parser.parse_args(argv)

    header, data_rows = load_table(args.csv_path)
    mapper = build_mapper(date.fromisoformat(args.import_date), args.org_id, args.site_id)
    batch = mapper.run(header, data_rows)
    out_path = dump_preview(batch.to_preview(), args.out)

    print(f"source_type={batch.source_type}")
    print(f"import_date={batch.import_date.isoformat()}")
    print(f"rows={len(batch.rows)}")
    print(f"skipped_rows={batch.skipped_rows}")
    print("unmapped_columns=" + (",".join(batch.unmapped_columns) or "-"))
    print("issue_counts=" + json.dumps(batch.issue_counts(), ensure_ascii=False, sort_keys=True))
    print("out=" + out_path.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
