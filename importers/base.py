"""BaseMapper：列名别名解析、行级结果模型与批次结果。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date
from typing import ClassVar, Iterable, Mapping, Sequence

from importers.aliases import AliasTable
from importers.cleaning import clean_text


@dataclass(frozen=True)
class Company:
    """企业目标对象（S2-CRM 模型的本地映射视图）。"""

    org_id: str
    site_id: str
    name: str
    uscc: str | None = None
    legacy_reg_no: str | None = None
    industry_code: str | None = None
    industry_raw: str | None = None
    headcount_range: str | None = None

    def to_dict(self) -> dict[str, object]:
        return {
            "org_id": self.org_id,
            "site_id": self.site_id,
            "name": self.name,
            "uscc": self.uscc,
            "legacy_reg_no": self.legacy_reg_no,
            "industry_code": self.industry_code,
            "industry_raw": self.industry_raw,
            "headcount_range": self.headcount_range,
        }


@dataclass(frozen=True)
class Membership:
    """会员资格目标对象；日期一律 date，序列化时转 ISO 字符串。"""

    org_id: str
    site_id: str
    tier_code: str | None
    joined_on: date | None
    expires_on: date | None
    status: str | None
    status_derived: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "org_id": self.org_id,
            "site_id": self.site_id,
            "tier_code": self.tier_code,
            "joined_on": self.joined_on.isoformat() if self.joined_on else None,
            "expires_on": self.expires_on.isoformat() if self.expires_on else None,
            "status": self.status,
            "status_derived": self.status_derived,
        }


@dataclass(frozen=True)
class Contact:
    """联系人目标对象；is_primary 只对单元格里的第一个联系人为真。"""

    org_id: str
    site_id: str
    name: str | None
    title: str | None
    mobile: str | None
    email: str | None
    wechat_id: str | None
    is_primary: bool

    def to_dict(self) -> dict[str, object]:
        return {
            "org_id": self.org_id,
            "site_id": self.site_id,
            "name": self.name,
            "title": self.title,
            "mobile": self.mobile,
            "email": self.email,
            "wechat_id": self.wechat_id,
            "is_primary": self.is_primary,
        }


@dataclass
class RowResult:
    """一行名册的预演结果：四组目标对象 + 行级问题代码。"""

    row_no: int
    match_key: str | None
    company: Company | None
    memberships: list[Membership] = field(default_factory=list)
    contacts: list[Contact] = field(default_factory=list)
    account_manager_user_id: str | None = None
    extras: dict[str, str] = field(default_factory=dict)
    issues: set[str] = field(default_factory=set)

    def to_dict(self) -> dict[str, object]:
        return {
            "row_no": self.row_no,
            "match_key": self.match_key,
            "company": self.company.to_dict() if self.company else None,
            "memberships": [membership.to_dict() for membership in self.memberships],
            "contacts": [contact.to_dict() for contact in self.contacts],
            "account_manager_user_id": self.account_manager_user_id,
            "extras": dict(sorted(self.extras.items())),
            "issues": sorted(self.issues),
        }


@dataclass
class BatchResult:
    """一批名册的映射结果；rows 即逐行预演结果。"""

    source_type: str
    import_date: date
    rows: list[RowResult]
    unmapped_columns: list[str] = field(default_factory=list)
    skipped_rows: int = 0

    def issue_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for row in self.rows:
            for issue in row.issues:
                counts[issue] = counts.get(issue, 0) + 1
        return dict(sorted(counts.items()))

    def to_preview(self) -> list[dict[str, object]]:
        return [row.to_dict() for row in self.rows]


class BaseMapper(ABC):
    """导入框架的映射器基类：负责表头解析、空行跳过与结果聚合。"""

    source_type: ClassVar[str] = ""

    def __init__(
        self,
        *,
        org_id: str,
        site_id: str,
        import_date: date,
        aliases: AliasTable,
    ) -> None:
        self.org_id = org_id
        self.site_id = site_id
        self.import_date = import_date
        self.aliases = aliases

    def resolve_columns(self, header: Sequence[str | None]) -> tuple[dict[str, str], list[str]]:
        return self.aliases.resolve(header)

    @abstractmethod
    def map_row(self, row: Mapping[str, str | None], row_no: int) -> RowResult:
        """把一行的规范键取值映射成目标对象。"""

    def run(
        self,
        header: Sequence[str | None],
        data_rows: Iterable[Mapping[str, str | None]],
    ) -> BatchResult:
        columns, unmapped = self.resolve_columns(header)
        rows: list[RowResult] = []
        skipped = 0
        for index, raw in enumerate(data_rows, start=1):
            canonical = {key: raw.get(source) for key, source in columns.items()}
            if not any(clean_text(value) for value in canonical.values()):
                skipped += 1
                continue
            rows.append(self.map_row(canonical, index))
        return BatchResult(
            source_type=self.source_type,
            import_date=self.import_date,
            rows=rows,
            unmapped_columns=unmapped,
            skipped_rows=skipped,
        )
