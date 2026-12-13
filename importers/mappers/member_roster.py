"""MemberRosterMapper：会员名册 → 企业、会员资格、联系人、客户经理。"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Mapping

from importers.aliases import AliasTable
from importers.base import BaseMapper, Company, Contact, Membership, RowResult
from importers.cleaning import (
    clean_email,
    clean_mobile,
    clean_text,
    normalize_match_key_part,
    normalize_uscc,
    parse_date,
    parse_headcount,
    split_multi,
    uscc_is_valid,
)
from importers.issues import IssueCode
from importers.ports import StaffDirectoryAPI
from importers.synonyms import IndustrySynonyms, TierSynonyms

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ALIAS_PATH = PROJECT_ROOT / "aliases" / "member_roster.yaml"
DEFAULT_TIER_PATH = PROJECT_ROOT / "synonyms" / "tier_synonyms.yaml"
DEFAULT_INDUSTRY_PATH = PROJECT_ROOT / "synonyms" / "industry_synonyms.yaml"

MEMBERSHIP_STATUSES = ("active", "expired", "suspended", "churned")

STATUS_SYNONYMS = {
    "\u6b63\u5e38": "active",
    "\u6709\u6548": "active",
    "\u5728\u79df": "active",
    "\u8fc7\u671f": "expired",
    "\u5df2\u8fc7\u671f": "expired",
    "\u5230\u671f": "expired",
    "\u6682\u505c": "suspended",
    "\u6682\u505c\u4e2d": "suspended",
    "\u51bb\u7ed3": "suspended",
    "\u5df2\u6d41\u5931": "churned",
    "\u6d41\u5931": "churned",
    "\u5df2\u6682\u505c": "suspended",
    "\u5df2\u51bb\u7ed3": "suspended",
    "\u5df2\u7ec8\u6b62": "churned",
    "\u9000\u79df": "churned",
    "\u5df2\u9000\u79df": "churned",
    "\u7ec8\u6b62": "churned",
}


class MemberRosterMapper(BaseMapper):
    """source_type=member_roster 的映射器；专属清洗全部在本类内完成。"""

    source_type = "member_roster"

    def __init__(
        self,
        *,
        org_id: str,
        site_id: str,
        import_date: date,
        staff_directory: StaffDirectoryAPI,
        alias_path: str | Path | None = None,
        tier_synonym_path: str | Path | None = None,
        industry_synonym_path: str | Path | None = None,
    ) -> None:
        super().__init__(
            org_id=org_id,
            site_id=site_id,
            import_date=import_date,
            aliases=AliasTable.load(alias_path or DEFAULT_ALIAS_PATH),
        )
        self.staff_directory = staff_directory
        self.tiers = TierSynonyms.load(tier_synonym_path or DEFAULT_TIER_PATH)
        self.industries = IndustrySynonyms.load(industry_synonym_path or DEFAULT_INDUSTRY_PATH)

    def map_row(self, row: Mapping[str, str | None], row_no: int) -> RowResult:
        issues: set[str] = set()
        extras: dict[str, str] = {}

        names = split_multi(row.get("company_name"))
        if len(names) > 1:
            issues.add(IssueCode.COMPANY_NAME_MULTI)
            name: str | None = names[0]
        elif names:
            name = names[0]
        else:
            issues.add(IssueCode.COMPANY_NAME_MISSING)
            name = None

        uscc_raw = normalize_uscc(row.get("uscc"))
        uscc: str | None = None
        if uscc_raw:
            if uscc_is_valid(uscc_raw):
                uscc = uscc_raw
            else:
                issues.add(IssueCode.USCC_INVALID)

        industry_raw = clean_text(row.get("industry"))
        industry_code: str | None = None
        if industry_raw:
            industry_code = self.industries.resolve(industry_raw)
            if industry_code is None:
                issues.add(IssueCode.INDUSTRY_UNMAPPED)

        headcount_raw = clean_text(row.get("headcount"))
        headcount_range = parse_headcount(headcount_raw)
        if headcount_raw and headcount_range is None:
            issues.add(IssueCode.HEADCOUNT_UNPARSED)

        company = None
        if name:
            company = Company(
                org_id=self.org_id,
                site_id=self.site_id,
                name=name,
                uscc=uscc,
                legacy_reg_no=None,
                industry_code=industry_code,
                industry_raw=industry_raw,
                headcount_range=headcount_range,
            )

        match_key: str | None = None
        if uscc:
            match_key = f"uscc:{uscc}"
        elif name:
            match_key = f"name:{normalize_match_key_part(name)}"

        memberships: list[Membership] = []
        if name:
            memberships.append(self._build_membership(row, issues))

        contacts = self._build_contacts(row, issues)

        account_manager_raw = clean_text(row.get("account_manager"))
        account_manager_user_id: str | None = None
        if account_manager_raw:
            account_manager_user_id = self.staff_directory.find_user_id_by_name(
                self.org_id, account_manager_raw
            )
            if account_manager_user_id is None:
                issues.add(IssueCode.STAFF_UNMATCHED)

        for key in ("seat_no", "remarks"):
            value = clean_text(row.get(key))
            if value:
                extras[key] = value

        return RowResult(
            row_no=row_no,
            match_key=match_key,
            company=company,
            memberships=memberships,
            contacts=contacts,
            account_manager_user_id=account_manager_user_id,
            extras=extras,
            issues=issues,
        )

    def _build_membership(self, row: Mapping[str, str | None], issues: set[str]) -> Membership:
        tier_raw = clean_text(row.get("tier"))
        tier_code = self.tiers.resolve(tier_raw)
        if tier_raw and tier_code is None:
            issues.add(IssueCode.TIER_UNMAPPED)

        joined_raw = clean_text(row.get("joined_on"))
        joined_on = parse_date(joined_raw)
        if joined_raw and joined_on is None:
            issues.add(IssueCode.JOINED_ON_INVALID)

        expires_raw = clean_text(row.get("expires_on"))
        expires_on = parse_date(expires_raw)
        if expires_raw and expires_on is None:
            issues.add(IssueCode.EXPIRES_ON_INVALID)

        status_raw = clean_text(row.get("status"))
        status: str | None = None
        status_derived = False
        if status_raw:
            lowered = status_raw.lower()
            status = STATUS_SYNONYMS.get(status_raw) or (
                lowered if lowered in MEMBERSHIP_STATUSES else None
            )
            if status is None:
                issues.add(IssueCode.STATUS_UNKNOWN)
        elif expires_on is None:
            issues.add(IssueCode.STATUS_UNDERIVABLE)
        else:
            status = "expired" if expires_on < self.import_date else "active"
            status_derived = True

        return Membership(
            org_id=self.org_id,
            site_id=self.site_id,
            tier_code=tier_code,
            joined_on=joined_on,
            expires_on=expires_on,
            status=status,
            status_derived=status_derived,
        )

    def _build_contacts(self, row: Mapping[str, str | None], issues: set[str]) -> list[Contact]:
        names = split_multi(row.get("contact_name"))
        if not names:
            if clean_text(row.get("contact_mobile")) or clean_text(row.get("contact_email")):
                issues.add(IssueCode.CONTACT_NAME_MISSING)
            return []

        mobile_parts = split_multi(row.get("contact_mobile"))
        mobiles: list[str | None] = []
        for part in mobile_parts:
            cleaned = clean_mobile(part)
            if cleaned is None:
                issues.add(IssueCode.MOBILE_INVALID)
            mobiles.append(cleaned)

        email_parts = split_multi(row.get("contact_email"))
        emails: list[str | None] = []
        for part in email_parts:
            cleaned = clean_email(part)
            if cleaned is None:
                issues.add(IssueCode.EMAIL_INVALID)
            emails.append(cleaned)

        wechats = split_multi(row.get("contact_wechat"))
        titles = split_multi(row.get("contact_title"))

        if mobile_parts and len(mobiles) != len(names):
            issues.add(IssueCode.CONTACT_SPLIT_MISMATCH)

        contacts: list[Contact] = []
        for index, contact_name in enumerate(names):
            contacts.append(
                Contact(
                    org_id=self.org_id,
                    site_id=self.site_id,
                    name=contact_name,
                    title=titles[index] if index < len(titles) else None,
                    mobile=mobiles[index] if index < len(mobiles) else None,
                    email=emails[index] if index < len(emails) else None,
                    wechat_id=wechats[index] if index < len(wechats) else None,
                    is_primary=index == 0,
                )
            )
        return contacts
