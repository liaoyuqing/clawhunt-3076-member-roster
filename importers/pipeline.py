"""落库流程：每行的企业、会员资格、联系人写在同一事务里。"""

from __future__ import annotations

from dataclasses import dataclass, field

from importers.base import BatchResult
from importers.ports import CompanyAPI, ContactAPI, MembershipAPI, UnitOfWork


@dataclass
class ImportSummary:
    """一次导入的计数与问题统计。"""

    rows: int = 0
    skipped_rows: int = 0
    created_companies: int = 0
    reused_companies: int = 0
    created_memberships: int = 0
    reused_memberships: int = 0
    created_contacts: int = 0
    reused_contacts: int = 0
    issue_counts: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "rows": self.rows,
            "skipped_rows": self.skipped_rows,
            "created_companies": self.created_companies,
            "reused_companies": self.reused_companies,
            "created_memberships": self.created_memberships,
            "reused_memberships": self.reused_memberships,
            "created_contacts": self.created_contacts,
            "reused_contacts": self.reused_contacts,
            "issue_counts": self.issue_counts,
        }


def persist(
    batch: BatchResult,
    *,
    unit_of_work: UnitOfWork,
    company_api: CompanyAPI,
    membership_api: MembershipAPI,
    contact_api: ContactAPI,
) -> ImportSummary:
    """逐行落库；写库异常整行回滚，不产生半条会员。"""
    summary = ImportSummary(
        rows=len(batch.rows),
        skipped_rows=batch.skipped_rows,
        issue_counts=batch.issue_counts(),
    )
    for row in batch.rows:
        if row.company is None or row.match_key is None:
            summary.skipped_rows += 1
            continue
        with unit_of_work.transaction():
            company_id = company_api.find_id_by_match_key(row.company.org_id, row.match_key)
            if company_id is None:
                company_id = company_api.create(row.company.org_id, row.match_key, row.company.to_dict())
                summary.created_companies += 1
            else:
                summary.reused_companies += 1
            for membership in row.memberships:
                payload = membership.to_dict()
                joined_on = payload["joined_on"]
                existing = membership_api.find_id(company_id, membership.tier_code, joined_on)
                if existing is None:
                    membership_api.create(company_id, payload)
                    summary.created_memberships += 1
                else:
                    summary.reused_memberships += 1
            for contact in row.contacts:
                payload = contact.to_dict()
                existing = contact_api.find_id(company_id, contact.mobile, contact.name or "")
                if existing is None:
                    contact_api.create(company_id, payload)
                    summary.created_contacts += 1
                else:
                    summary.reused_contacts += 1
    return summary
