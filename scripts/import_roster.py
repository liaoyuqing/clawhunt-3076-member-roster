"""导入 CLI：把名册映射结果写入 S2-CRM 内存接口桩，输出查重与计数。"""

from __future__ import annotations

import argparse
import json
from datetime import date
from typing import Sequence

from importers.pipeline import persist
from importers.stubs import (
    InMemoryCompanyAPI,
    InMemoryContactAPI,
    InMemoryMembershipAPI,
    InMemoryStaffDirectory,
    InMemoryStore,
    InMemoryUnitOfWork,
)
from scripts.preview import DEFAULT_IMPORT_DATE, DEFAULT_ORG_ID, DEFAULT_SITE_ID, build_mapper, load_table


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="会员名册导入（内存接口桩）")
    parser.add_argument("csv_path")
    parser.add_argument("--import-date", default=DEFAULT_IMPORT_DATE)
    parser.add_argument("--org-id", default=DEFAULT_ORG_ID)
    parser.add_argument("--site-id", default=DEFAULT_SITE_ID)
    parser.add_argument("--runs", type=int, default=1, help="重复导入次数，用于观察幂等")
    parser.add_argument("--json-out", help="计数结果写入的文件")
    args = parser.parse_args(argv)

    header, data_rows = load_table(args.csv_path)
    store = InMemoryStore()
    unit_of_work = InMemoryUnitOfWork(store)
    company_api = InMemoryCompanyAPI(store)
    membership_api = InMemoryMembershipAPI(store)
    contact_api = InMemoryContactAPI(store)
    staff = InMemoryStaffDirectory()

    payloads = []
    for run in range(1, args.runs + 1):
        mapper = build_mapper(date.fromisoformat(args.import_date), args.org_id, args.site_id)
        mapper.staff_directory = staff
        batch = mapper.run(header, data_rows)
        summary = persist(
            batch,
            unit_of_work=unit_of_work,
            company_api=company_api,
            membership_api=membership_api,
            contact_api=contact_api,
        )
        payloads.append(
            {
                "run": run,
                "summary": summary.as_dict(),
                "stored": {
                    "companies": len(store.companies),
                    "memberships": len(store.memberships),
                    "contacts": len(store.contacts),
                },
                "transactions": {
                    "committed": unit_of_work.committed,
                    "rolled_back": unit_of_work.rolled_back,
                },
            }
        )

    payload = {
        "source_type": "member_roster",
        "import_date": args.import_date,
        "runs": payloads,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
    if args.json_out:
        from pathlib import Path

        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
