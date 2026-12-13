"""通用清洗器：日期、手机号、邮箱、信用代码、人数分档与多值单元格拆分。"""

from __future__ import annotations

import re
from datetime import date

ZERO_WIDTH = re.compile(r"[\u200b-\u200f\ufeff]")
WHITESPACE = re.compile(r"\s+")
MULTI_SEPARATORS = re.compile(r"[/\u3001\n\r\u2028\u2029;\uff1b\uff0c,]")
MOBILE = re.compile(r"^1[3-9]\d{9}$")
EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
USCC_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY"
USCC_WEIGHTS = (1, 3, 9, 27, 19, 26, 16, 17, 20, 29, 25, 13, 8, 24, 10, 30, 28)
HEADCOUNT_BUCKETS = ("1-10", "11-50", "51-200", "200+")


def clean_text(value: object) -> str | None:
    """去首尾空白、压缩内部空白、去零宽字符；空值统一为 None。"""
    if value is None:
        return None
    text = ZERO_WIDTH.sub("", str(value)).replace("\u3000", " ")
    text = WHITESPACE.sub(" ", text).strip()
    return text or None


def split_multi(value: object) -> list[str]:
    """按 / 、 换行 ; ； ， 分隔多值单元格，丢弃空片段。

    先按分隔符切分再逐段 clean_text：否则换行会被空白压缩折叠，多联系人粘成一个。
    """
    if value is None:
        return []
    raw = ZERO_WIDTH.sub("", str(value)).replace("\u3000", " ")
    parts: list[str] = []
    for chunk in MULTI_SEPARATORS.split(raw):
        text = clean_text(chunk)
        if text:
            parts.append(text)
    return parts


def clean_mobile(value: object) -> str | None:
    """去空格与短横线、去掉 +86/0086 前缀；只保留 1[3-9] 开头的 11 位号码。"""
    text = clean_text(value)
    if text is None:
        return None
    digits = re.sub(r"[\s\-\u2014\u2013\uff0d()\uff08\uff09]", "", text)
    if digits.startswith("+86"):
        digits = digits[3:]
    elif digits.startswith("0086"):
        digits = digits[4:]
    return digits if MOBILE.match(digits) else None


def clean_email(value: object) -> str | None:
    """小写化并做基本格式校验；不合法返回 None，由调用方记 EMAIL_INVALID。"""
    text = clean_text(value)
    if text is None:
        return None
    text = text.lower()
    return text if EMAIL.match(text) else None


def normalize_uscc(value: object) -> str | None:
    """去空白并转大写；不做合法性判断。"""
    text = clean_text(value)
    if text is None:
        return None
    return re.sub(r"\s+", "", text).upper() or None


def uscc_is_valid(uscc: str | None) -> bool:
    """18 位、字符集合规、GB 32100 校验码正确才算有效。"""
    if not uscc or len(uscc) != 18:
        return False
    if any(char not in USCC_CHARS for char in uscc):
        return False
    total = sum(USCC_CHARS.index(char) * weight for char, weight in zip(uscc[:17], USCC_WEIGHTS))
    check = 31 - total % 31
    if check == 31:
        check = 0
    return USCC_CHARS[check] == uscc[17]


def parse_date(value: object) -> date | None:
    """支持 2023-03-01、2023/3/1、2023.03.01、2023年3月1日、20230301。"""
    text = clean_text(value)
    if text is None:
        return None
    candidate = text.replace("\u5e74", "-").replace("\u6708", "-").replace("\u65e5", "")
    candidate = candidate.replace("/", "-").replace(".", "-")
    candidate = re.sub(r"\s+", "", candidate)
    match = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", candidate)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    if re.fullmatch(r"\d{8}", candidate):
        try:
            return date(int(candidate[0:4]), int(candidate[4:6]), int(candidate[6:8]))
        except ValueError:
            return None
    return None


def headcount_bucket(count: int | None) -> str | None:
    """人数归入 1-10、11-50、51-200、200+ 四档。"""
    if count is None or count <= 0:
        return None
    if count <= 10:
        return "1-10"
    if count <= 50:
        return "11-50"
    if count <= 200:
        return "51-200"
    return "200+"


def parse_headcount(value: object) -> str | None:
    """从自由文本取人数：区间取上限，含「以上」且不小于 200 归入 200+，含「以下」取下限。"""
    text = clean_text(value)
    if text is None:
        return None
    cleaned = text.replace(",", "").replace("\uff0c", "")
    numbers = [int(chunk) for chunk in re.findall(r"\d+", cleaned)]
    if not numbers:
        return None
    upper = max(numbers)
    if re.search(r"(\u4ee5\u4e0a|\u5927\u4e8e|\u8d85\u8fc7|\+)", cleaned):
        if upper >= 200:
            return "200+"
        return headcount_bucket(upper)
    if re.search(r"(\u4ee5\u4e0b|\u4ee5\u5185|\u4e0d\u8db3)", cleaned):
        return headcount_bucket(min(numbers))
    return headcount_bucket(upper)


def normalize_match_key_part(value: object) -> str:
    """企业名称归一化：去空白与常见标点、转大写，用于 name: 自然键。"""
    text = clean_text(value)
    if text is None:
        return ""
    return re.sub(r"[\s()\uff08\uff09\u00b7\u30fb,\uff0c.\u3002]", "", text).upper()
