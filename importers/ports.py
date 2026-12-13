"""S2-CRM / S2-IAM 的接口桩契约：正式服务就绪后按同一签名替换实现即可。"""

from __future__ import annotations

from contextlib import AbstractContextManager
from typing import Mapping, Protocol


class CompanyAPI(Protocol):
    """企业对象：按自然键查重，缺失才创建。"""

    def find_id_by_match_key(self, org_id: str, match_key: str) -> str | None:
        ...

    def create(self, org_id: str, match_key: str, payload: Mapping[str, object]) -> str:
        ...


class MembershipAPI(Protocol):
    """会员资格：按（企业、等级、入会日期）查重。"""

    def find_id(self, company_id: str, tier_code: str | None, joined_on: str | None) -> str | None:
        ...

    def create(self, company_id: str, payload: Mapping[str, object]) -> str:
        ...


class ContactAPI(Protocol):
    """联系人：企业内按手机号查重，无手机号时按姓名查重。"""

    def find_id(self, company_id: str, mobile: str | None, name: str) -> str | None:
        ...

    def create(self, company_id: str, payload: Mapping[str, object]) -> str:
        ...


class StaffDirectoryAPI(Protocol):
    """S2-IAM 员工目录：按姓名精确匹配，返回用户 ID。"""

    def find_user_id_by_name(self, org_id: str, name: str) -> str | None:
        ...


class UnitOfWork(Protocol):
    """事务边界：一行的企业、会员资格、联系人要么全部写入，要么全部回滚。"""

    def transaction(self) -> AbstractContextManager[None]:
        ...
