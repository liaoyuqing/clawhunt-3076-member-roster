"""检查 README 对照表是否覆盖全部目标字段，且每个字段都有来源列与清洗规则。"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Sequence

TARGET_FIELDS: tuple[str, ...] = (
    "company.org_id",
    "company.site_id",
    "company.name",
    "company.uscc",
    "company.legacy_reg_no",
    "company.industry_code",
    "company.industry_raw",
    "company.headcount_range",
    "membership.org_id",
    "membership.site_id",
    "membership.tier_code",
    "membership.joined_on",
    "membership.expires_on",
    "membership.status",
    "membership.status_derived",
    "contact.org_id",
    "contact.site_id",
    "contact.name",
    "contact.title",
    "contact.mobile",
    "contact.email",
    "contact.wechat_id",
    "contact.is_primary",
    "account_manager.account_manager_user_id",
)

FIELD_PATTERN = re.compile(r"^[a-z_]+\.[a-z_]+$")


def parse_readme(path: str | Path) -> dict[str, tuple[str, str]]:
    """抽取 README 里第一列为 对象.字段 的三列表格行。"""
    table: dict[str, tuple[str, str]] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if len(cells) < 3:
            continue
        field = cells[0].strip("` ")
        if not FIELD_PATTERN.match(field):
            continue
        table[field] = (cells[1].strip("` "), cells[2].strip("` "))
    return table


def expected_fields(path: str | Path) -> set[str]:
    """从预期答案文件反推实际被写入的目标字段。"""
    fields: set[str] = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("company"):
            fields.update(f"company.{key}" for key in row["company"])
        for membership in row.get("memberships") or []:
            fields.update(f"membership.{key}" for key in membership)
        for contact in row.get("contacts") or []:
            fields.update(f"contact.{key}" for key in contact)
        if "account_manager_user_id" in row:
            fields.add("account_manager.account_manager_user_id")
    return fields


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="README 目标字段覆盖检查")
    parser.add_argument("expected", help="预期答案文件（每行一个 JSON 对象）")
    parser.add_argument("readme", help="README 路径")
    args = parser.parse_args(argv)

    table = parse_readme(args.readme)
    covered = [
        field
        for field in TARGET_FIELDS
        if field in table and table[field][0] and table[field][1]
    ]
    missing = [field for field in TARGET_FIELDS if field not in covered]
    blank_rule = [
        field
        for field in TARGET_FIELDS
        if field in table and (not table[field][0] or not table[field][1])
    ]
    observed = expected_fields(args.expected)
    unexpected = sorted(observed - set(TARGET_FIELDS))

    print(f"target_fields={len(TARGET_FIELDS)}")
    print(f"readme_rows={len(table)}")
    print(f"covered={len(covered)} missing={len(missing)}")
    print("missing_fields=" + (",".join(missing) or "-"))
    print("blank_rule_fields=" + (",".join(blank_rule) or "-"))
    print("unexpected_fields=" + (",".join(unexpected) or "-"))
    return 0 if not missing and not blank_rule and not unexpected else 1


if __name__ == "__main__":
    raise SystemExit(main())
