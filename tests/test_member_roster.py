"""member_roster 映射器用例：AC 点名场景、清洗边界与落库事务。"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Mapping, Sequence

import pytest

from importers.cleaning import (
    clean_email,
    clean_mobile,
    parse_date,
    parse_headcount,
    split_multi,
    uscc_is_valid,
)
from importers.mappers.member_roster import MemberRosterMapper
from importers.pipeline import persist
from importers.stubs import (
    InMemoryCompanyAPI,
    InMemoryContactAPI,
    InMemoryMembershipAPI,
    InMemoryStaffDirectory,
    InMemoryStore,
    InMemoryUnitOfWork,
)
from scripts.preview import build_mapper, load_table

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_CSV = PROJECT_ROOT / "fixtures" / "member_roster_30rows.csv"
FIXTURE_EXPECTED = PROJECT_ROOT / "fixtures" / "member_roster_expected.json"
BOUNDARY_CSV = PROJECT_ROOT / "fixtures" / "member_roster_boundary_5rows.csv"
BOUNDARY_EXPECTED = PROJECT_ROOT / "fixtures" / "member_roster_boundary_expected.json"
IMPORT_DATE = date(2026, 11, 20)


def run_rows(
    rows: Sequence[Mapping[str, str]],
    import_date: date = IMPORT_DATE,
    staff: InMemoryStaffDirectory | None = None,
) -> list[dict]:
    """用给定行跑一次映射，返回逐行预演结果（与 fixtures 的 JSON 结构一致）。"""
    header: list[str] = []
    for row in rows:
        for key in row:
            if key not in header:
                header.append(key)
    mapper = build_mapper(import_date)
    if staff is not None:
        mapper.staff_directory = staff
    batch = mapper.run(header, rows)
    return batch.to_preview()


def row(**fields: str) -> dict[str, str]:
    """构造一行源数据：缺省的企业名称与信用代码都给合法值，避免无关问题代码干扰。"""
    base = {
        "企业名称": "北京云岭数据科技有限公司",
        "统一社会信用代码": "91110108MA01000010",
        "会员等级": "高级版",
        "入会日期": "2023-03-01",
        "到期日期": "2026-03-01",
        "会员状态": "",
        "工位号": "A-101",
        "所属行业": "软件和信息技术服务业",
        "企业人数": "32",
    }
    base.update(fields)
    return base


# AC2：一行 2 个联系人 + 2 个手机号，拆成 2 条联系人且号码按出现顺序一一对应。
CONTACT_SPLIT_CASES = [
    ("斜杠分隔", "陈立/周桐", "13800138001/13900139002", "13800138001", "13900139002"),
    ("顿号分隔", "陈立、周桐", "13800138001、13900139002", "13800138001", "13900139002"),
    ("换行分隔", "陈立\n周桐", "13800138001\n13900139002", "13800138001", "13900139002"),
    ("分号分隔", "陈立;周桐", "138 0013 8001; 139-0013-9002", "13800138001", "13900139002"),
]


def test_contact_split_two_contacts_two_mobiles() -> None:
    """AC2：2 个联系人 + 2 个手机号 → 2 条 contact，号码与姓名按下标一一对应。"""
    for label, names, mobiles, first_mobile, second_mobile in CONTACT_SPLIT_CASES:
        result = run_rows([row(**{"联系人": names, "职务": "技术总监/财务经理", "手机": mobiles})])[0]
        contacts = result["contacts"]
        assert len(contacts) == 2, f"{label}: 应拆成 2 个联系人，实际 {len(contacts)}"
        assert [contact["name"] for contact in contacts] == ["陈立", "周桐"], label
        assert [contact["mobile"] for contact in contacts] == [first_mobile, second_mobile], label
        assert [contact["is_primary"] for contact in contacts] == [True, False], label
        assert [contact["title"] for contact in contacts] == ["技术总监", "财务经理"], label
        assert "CONTACT_SPLIT_MISMATCH" not in result["issues"], f"{label}: 号码与姓名数量相等，不应报错"


# AC3：status 为空时按到期日与导入日期推导，且只在这种情况下置 status_derived。
STATUS_DERIVED_CASES = [
    ("到期早于导入日", {"会员状态": "", "到期日期": "2026-03-01"}, "expired", True),
    ("到期晚于导入日", {"会员状态": "", "到期日期": "2027-06-30"}, "active", True),
    ("到期日等于导入日", {"会员状态": "", "到期日期": "2026-11-20"}, "active", True),
    ("无到期日无法推导", {"会员状态": "", "到期日期": ""}, None, False),
    ("已有状态不被覆盖", {"会员状态": "正常", "到期日期": "2026-03-01"}, "active", False),
]


def test_status_derived_expired_when_expires_before_import() -> None:
    """AC3：状态为空且到期日早于导入日 → status=expired 且 status_derived=true。"""
    for label, overrides, expected_status, expected_flag in STATUS_DERIVED_CASES:
        result = run_rows([row(**overrides)])[0]
        membership = result["memberships"][0]
        assert membership["status"] == expected_status, label
        assert membership["status_derived"] is expected_flag, label
        if expected_status is None:
            assert "STATUS_UNDERIVABLE" in result["issues"], label
        else:
            assert "STATUS_UNKNOWN" not in result["issues"], label


# AC4：客户经理只按姓名精确匹配员工目录；匹配不到记 STAFF_UNMATCHED 且字段留空。
STAFF_CASES = [
    ("目录内员工", "王敏", "usr-0101", False),
    ("目录内员工", "赵雪", "usr-0103", False),
    ("姓名不存在", "孙倩", None, True),
    ("姓名多了空格", "王 敏", None, True),
    ("同名不同写法", "李强强", None, True),
]


def test_staff_unmatched_keeps_account_manager_empty() -> None:
    """AC4：客户经理匹配不到员工 → issues 含 STAFF_UNMATCHED 且 account_manager_user_id 为 None。"""
    for label, manager, expected_id, expect_issue in STAFF_CASES:
        result = run_rows([row(**{"客户经理": manager})])[0]
        assert result["account_manager_user_id"] == expected_id, f"{label}: {manager}"
        if expect_issue:
            assert "STAFF_UNMATCHED" in result["issues"], f"{label}: {manager}"
        else:
            assert "STAFF_UNMATCHED" not in result["issues"], f"{label}: {manager}"


def test_fixture_preview_matches_expected_line_by_line() -> None:
    """AC5：30 行样例的预演结果与预期答案文件逐行一致（一行一对象，逐行比对）。

    预期答案文件是手写在前、代码跑在后的对照物，因此逐行比对按 JSON 语义相等进行，
    键序不参与判定；行数、行序与每行内容都必须一致。
    """
    header, data_rows = load_table(FIXTURE_CSV)
    mapper = build_mapper(IMPORT_DATE)
    batch = mapper.run(header, data_rows)
    actual_rows = batch.to_preview()
    expected_lines = [
        line.strip()
        for line in FIXTURE_EXPECTED.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(actual_rows) == 30, "样例应有 30 行预演结果"
    assert len(actual_rows) == len(expected_lines), "预演行数与预期答案行数不一致"
    for index, (actual, expected_line) in enumerate(zip(actual_rows, expected_lines), start=1):
        expected = json.loads(expected_line)
        assert actual == expected, f"第 {index} 行与预期答案不一致"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("13800138001", "13800138001"),
        ("138 0013 8001", "13800138001"),
        ("138-0013-8001", "13800138001"),
        ("+86 13800138001", "13800138001"),
        ("008613800138001", "13800138001"),
        ("12345678901", None),
        ("1380013800", None),
        ("", None),
    ],
)
def test_clean_mobile(raw: str, expected: str | None) -> None:
    assert clean_mobile(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("ChenLi@YL.example.com", "chenli@yl.example.com"),
        (" shaoge@zd ", None),
        ("a@b", None),
        ("", None),
    ],
)
def test_clean_email(raw: str, expected: str | None) -> None:
    assert clean_email(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2023-03-01", date(2023, 3, 1)),
        ("2023/3/1", date(2023, 3, 1)),
        ("2023.03.01", date(2023, 3, 1)),
        ("2023年3月1日", date(2023, 3, 1)),
        ("20230301", date(2023, 3, 1)),
        ("2023-13-01", None),
        ("待定", None),
    ],
)
def test_parse_date(raw: str, expected: date | None) -> None:
    assert parse_date(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("8", "1-10"),
        ("10人", "1-10"),
        ("32", "11-50"),
        ("150人", "51-200"),
        ("200", "51-200"),
        ("480人", "200+"),
        ("200以上", "200+"),
        ("10以下", "1-10"),
        ("50以下", "11-50"),
        ("未知", None),
        ("", None),
    ],
)
def test_parse_headcount(raw: str, expected: str | None) -> None:
    assert parse_headcount(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("陈立/周桐", ["陈立", "周桐"]),
        ("陈立、周桐", ["陈立", "周桐"]),
        ("陈立\n周桐", ["陈立", "周桐"]),
        ("陈立；周桐", ["陈立", "周桐"]),
        ("陈立，周桐", ["陈立", "周桐"]),
        ("  ", []),
    ],
)
def test_split_multi(raw: str, expected: list[str]) -> None:
    assert split_multi(raw) == expected


@pytest.mark.parametrize(
    ("uscc", "expected"),
    [
        ("91110108MA01000010", True),
        ("91110108MA0100001X", False),
        ("91110108MA0100001", False),
        ("", False),
    ],
)
def test_uscc_is_valid(uscc: str, expected: bool) -> None:
    assert uscc_is_valid(uscc) is expected


@pytest.mark.parametrize(
    ("tier", "expected"),
    [
        ("基础版", "ESSENTIAL"),
        ("标准会员", "STANDARD"),
        ("银卡", "STANDARD"),
        ("高级版", "PREMIUM"),
        ("企业版", "ENTERPRISE"),
        ("钻石卡", "ENTERPRISE"),
        ("PREMIUM", "PREMIUM"),
        ("皇冠会员", None),
    ],
)
def test_tier_synonyms(tier: str, expected: str | None) -> None:
    result = run_rows([row(**{"会员等级": tier})])[0]
    assert result["memberships"][0]["tier_code"] == expected
    if expected is None:
        assert "TIER_UNMAPPED" in result["issues"]


@pytest.mark.parametrize(
    ("industry", "code", "issue"),
    [
        ("软件和信息技术服务业", "I", False),
        ("智能制造", "C", False),
        ("新能源储能", "C", False),
        ("物流运输", "G", False),
        ("生物医药", "Q", False),
        ("综合服务", None, True),
    ],
)
def test_industry_mapping(industry: str, code: str | None, issue: bool) -> None:
    result = run_rows([row(**{"所属行业": industry})])[0]
    assert result["company"]["industry_code"] == code
    assert result["company"]["industry_raw"] == industry
    assert ("INDUSTRY_UNMAPPED" in result["issues"]) is issue


def test_uscc_invalid_falls_back_to_name_match_key() -> None:
    """信用代码校验失败视为无效：uscc 留空、记 USCC_INVALID、自然键回落到企业名称。"""
    result = run_rows([row(**{"统一社会信用代码": "91110108MA0100001"})])[0]
    assert result["company"]["uscc"] is None
    assert "USCC_INVALID" in result["issues"]
    assert result["match_key"] == "name:北京云岭数据科技有限公司"


def test_multi_company_name_takes_first_and_warns() -> None:
    result = run_rows([row(**{"企业名称": "北京云岭数据科技有限公司，北京云岭信息技术有限公司"})])[0]
    assert result["company"]["name"] == "北京云岭数据科技有限公司"
    assert "COMPANY_NAME_MULTI" in result["issues"]


def test_contact_count_mismatch_flags_issue() -> None:
    """3 个姓名只配 2 个手机号：记 CONTACT_SPLIT_MISMATCH，多出的联系人手机号留空。"""
    result = run_rows([
        row(**{"联系人": "方岚/郑海/许宁", "手机": "13800138005/13800138006"})
    ])[0]
    assert len(result["contacts"]) == 3
    assert [contact["mobile"] for contact in result["contacts"]] == [
        "13800138005",
        "13800138006",
        None,
    ]
    assert "CONTACT_SPLIT_MISMATCH" in result["issues"]


def test_unmapped_columns_are_reported() -> None:
    """表头里别名表未登记的列不静默丢弃，进 unmapped_columns。"""
    header = ["企业名称", "统一社会信用代码", "合同编号", "签约渠道"]
    mapper = build_mapper(IMPORT_DATE)
    batch = mapper.run(header, [{"企业名称": "北京云岭数据科技有限公司", "统一社会信用代码": "", "合同编号": "C-1", "签约渠道": "官网"}])
    assert batch.unmapped_columns == ["合同编号", "签约渠道"]


def test_blank_row_is_skipped_and_counted() -> None:
    header = ["企业名称", "统一社会信用代码", "联系人"]
    mapper = build_mapper(IMPORT_DATE)
    batch = mapper.run(header, [{"企业名称": "", "统一社会信用代码": "", "联系人": ""}])
    assert batch.skipped_rows == 1
    assert batch.rows == []


class FailingContactAPI(InMemoryContactAPI):
    """联系人写入必失败，用来验证整行回滚。"""

    def create(self, company_id: str, payload: Mapping[str, object]) -> str:
        raise RuntimeError("contact insert failed")


def test_transaction_rolls_back_whole_row() -> None:
    """写库中途失败：企业、会员资格、联系人四张目标表都不留半条记录。"""
    header, data_rows = load_table(FIXTURE_CSV)
    batch = build_mapper(IMPORT_DATE).run(header, data_rows[:1])
    store = InMemoryStore()
    unit_of_work = InMemoryUnitOfWork(store)
    with pytest.raises(RuntimeError):
        persist(
            batch,
            unit_of_work=unit_of_work,
            company_api=InMemoryCompanyAPI(store),
            membership_api=InMemoryMembershipAPI(store),
            contact_api=FailingContactAPI(store),
        )
    assert store.companies == {}
    assert store.memberships == {}
    assert store.contacts == {}
    assert unit_of_work.rolled_back == 1
    assert unit_of_work.committed == 0


def test_reimport_is_idempotent_by_natural_key() -> None:
    """同一文件重复导入：按自然键复用既有 id，三张表行数不变。"""
    header, data_rows = load_table(FIXTURE_CSV)
    store = InMemoryStore()
    unit_of_work = InMemoryUnitOfWork(store)
    company_api = InMemoryCompanyAPI(store)
    membership_api = InMemoryMembershipAPI(store)
    contact_api = InMemoryContactAPI(store)

    def run_once():
        batch = build_mapper(IMPORT_DATE).run(header, data_rows)
        return persist(
            batch,
            unit_of_work=unit_of_work,
            company_api=company_api,
            membership_api=membership_api,
            contact_api=contact_api,
        )

    first = run_once()
    sizes_first = (len(store.companies), len(store.memberships), len(store.contacts))
    second = run_once()
    sizes_second = (len(store.companies), len(store.memberships), len(store.contacts))
    assert sizes_second == sizes_first
    assert second.created_companies == 0
    assert second.created_memberships == 0
    assert second.created_contacts == 0
    assert second.reused_companies == first.created_companies + first.reused_companies
    assert first.created_companies == 29  # 30 行里有 1 行与第 1 行同企业，按自然键复用
    assert unit_of_work.rolled_back == 0


def test_fixture_first_row_pairs_two_contacts_with_two_mobiles() -> None:
    """AC2 在 30 行样例上的落地：第 1 行两个联系人、两个号码按序对应（不独占 -k contact_split）。"""
    header, data_rows = load_table(FIXTURE_CSV)
    batch = build_mapper(IMPORT_DATE).run(header, data_rows)
    first = batch.to_preview()[0]
    assert [contact["name"] for contact in first["contacts"]] == ["陈立", "周桐"]
    assert [contact["mobile"] for contact in first["contacts"]] == ["13800138001", "13900139002"]
    assert "CONTACT_SPLIT_MISMATCH" not in first["issues"]



# 5 行边界数据：空单元格、重复企业、错位联系人、无手机号、整行全空。
def test_boundary_rows_preview_matches_expected() -> None:
    """5 行边界数据：整行全空跳过计数，其余逐行与预期答案一致。"""
    header, data_rows = load_table(BOUNDARY_CSV)
    batch = build_mapper(IMPORT_DATE).run(header, data_rows)
    assert batch.skipped_rows == 1
    actual_rows = batch.to_preview()
    expected_lines = [
        line.strip()
        for line in BOUNDARY_EXPECTED.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(actual_rows) == 4
    assert len(actual_rows) == len(expected_lines)
    for index, (actual, expected_line) in enumerate(zip(actual_rows, expected_lines), start=1):
        assert actual == json.loads(expected_line), f"边界数据第 {index} 行与预期答案不一致"
    cases = {row["row_no"]: row for row in actual_rows}
    assert cases[1]["issues"] == ["STATUS_UNDERIVABLE"]
    assert cases[2]["match_key"] == "uscc:91110108MA01000010"
    assert len(cases[3]["contacts"]) == 3 and cases[3]["issues"] == ["CONTACT_SPLIT_MISMATCH"]
    assert cases[4]["match_key"] == "name:杭州拾光文化创意有限公司"
    assert cases[4]["issues"] == ["STAFF_UNMATCHED"]
