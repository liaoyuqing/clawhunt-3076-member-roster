"""内存接口桩：仅用于本单的预演、测试与证据，不承担生产存储职责。"""

from __future__ import annotations

import hashlib
from contextlib import contextmanager
from typing import Iterator, Mapping

from importers.cleaning import clean_text

DEFAULT_STAFF = {
    "\u738b\u654f": "usr-0101",
    "\u674e\u5f3a": "usr-0102",
    "\u8d75\u96ea": "usr-0103",
}


def _det_id(prefix: str, key: str) -> str:
    """确定性 ID：同一自然键重复导入得到同一 ID，便于断言查重是否复用。"""
    digest = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


class InMemoryStore:
    """三张目标表的内存镜像，外加查重索引。"""

    def __init__(self) -> None:
        self.companies: dict[str, dict[str, object]] = {}
        self.memberships: dict[str, dict[str, object]] = {}
        self.contacts: dict[str, dict[str, object]] = {}
        self.company_by_key: dict[str, str] = {}
        self.membership_by_key: dict[str, str] = {}
        self.contact_by_key: dict[str, str] = {}

    def snapshot(self) -> tuple[dict, dict, dict, dict, dict, dict]:
        return (
            dict(self.companies),
            dict(self.memberships),
            dict(self.contacts),
            dict(self.company_by_key),
            dict(self.membership_by_key),
            dict(self.contact_by_key),
        )

    def restore(self, snapshot: tuple[dict, dict, dict, dict, dict, dict]) -> None:
        (
            self.companies,
            self.memberships,
            self.contacts,
            self.company_by_key,
            self.membership_by_key,
            self.contact_by_key,
        ) = (dict(part) for part in snapshot)


class InMemoryUnitOfWork:
    """按行开事务：异常时把三张表恢复到事务开始前的快照。"""

    def __init__(self, store: InMemoryStore) -> None:
        self.store = store
        self.committed = 0
        self.rolled_back = 0

    @contextmanager
    def transaction(self) -> Iterator[None]:
        snapshot = self.store.snapshot()
        try:
            yield
        except Exception:
            self.store.restore(snapshot)
            self.rolled_back += 1
            raise
        self.committed += 1


class InMemoryCompanyAPI:
    """企业查重 + 创建；返回确定性 ID。"""

    def __init__(self, store: InMemoryStore) -> None:
        self.store = store

    def find_id_by_match_key(self, org_id: str, match_key: str) -> str | None:
        return self.store.company_by_key.get(f"{org_id}|{match_key}")

    def create(self, org_id: str, match_key: str, payload: Mapping[str, object]) -> str:
        company_id = _det_id("cmp", f"{org_id}|{match_key}")
        self.store.companies[company_id] = {"id": company_id, **payload}
        self.store.company_by_key[f"{org_id}|{match_key}"] = company_id
        return company_id


class InMemoryMembershipAPI:
    """会员资格查重 + 创建。"""

    def __init__(self, store: InMemoryStore) -> None:
        self.store = store

    def find_id(self, company_id: str, tier_code: str | None, joined_on: str | None) -> str | None:
        return self.store.membership_by_key.get(f"{company_id}|{tier_code}|{joined_on}")

    def create(self, company_id: str, payload: Mapping[str, object]) -> str:
        key = f"{company_id}|{payload.get('tier_code')}|{payload.get('joined_on')}"
        membership_id = _det_id("mem", key)
        self.store.memberships[membership_id] = {"id": membership_id, "company_id": company_id, **payload}
        self.store.membership_by_key[key] = membership_id
        return membership_id


class InMemoryContactAPI:
    """联系人在企业范围内查重：优先手机号，无手机号退回姓名。"""

    def __init__(self, store: InMemoryStore) -> None:
        self.store = store

    def find_id(self, company_id: str, mobile: str | None, name: str) -> str | None:
        return self.store.contact_by_key.get(self._key(company_id, mobile, name))

    def create(self, company_id: str, payload: Mapping[str, object]) -> str:
        key = self._key(company_id, payload.get("mobile"), str(payload.get("name") or ""))
        contact_id = _det_id("con", key)
        self.store.contacts[contact_id] = {"id": contact_id, "company_id": company_id, **payload}
        self.store.contact_by_key[key] = contact_id
        return contact_id

    @staticmethod
    def _key(company_id: str, mobile: object, name: str) -> str:
        if mobile:
            return f"{company_id}|mobile|{mobile}"
        return f"{company_id}|name|{name}"


class InMemoryStaffDirectory:
    """员工目录桩：默认 3 名员工，只做姓名精确匹配。"""

    def __init__(self, staff: Mapping[str, str] | None = None) -> None:
        self.staff = dict(staff or DEFAULT_STAFF)

    def find_user_id_by_name(self, org_id: str, name: str) -> str | None:
        text = clean_text(name)
        if text is None:
            return None
        return self.staff.get(text)
