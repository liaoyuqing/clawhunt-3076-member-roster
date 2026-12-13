"""列名别名表：把来源表头映射到目标对象的规范键。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

import yaml

from importers.cleaning import clean_text


def normalize_label(value: object) -> str:
    """表头归一化：去空白、转小写；中英文别名共用同一比较口径。"""
    text = clean_text(value)
    if text is None:
        return ""
    return re.sub(r"\s+", "", text).lower()


@dataclass(frozen=True)
class AliasTable:
    """从 YAML 读入的别名表；同一规范键按文件顺序优先取第一个命中的来源列。"""

    source_type: str
    version: int
    columns: dict[str, tuple[str, ...]]

    @classmethod
    def load(cls, path: str | Path) -> "AliasTable":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or "columns" not in data:
            raise ValueError(f"列名别名表格式不正确: {path}")
        columns = {
            str(key): tuple(str(alias) for alias in aliases)
            for key, aliases in data["columns"].items()
        }
        return cls(
            source_type=str(data.get("source_type", "")),
            version=int(data.get("version", 1)),
            columns=columns,
        )

    def reverse(self) -> dict[str, str]:
        """别名 → 规范键，规范键本身也算别名。"""
        mapping: dict[str, str] = {}
        for canonical, aliases in self.columns.items():
            for alias in (canonical, *aliases):
                label = normalize_label(alias)
                if label and label not in mapping:
                    mapping[label] = canonical
        return mapping

    def resolve(self, header: Iterable[str | None]) -> tuple[dict[str, str], list[str]]:
        """返回（规范键 → 来源列名, 未识别的来源列）。"""
        mapping = self.reverse()
        columns: dict[str, str] = {}
        unmapped: list[str] = []
        for name in header:
            label = normalize_label(name)
            if not label:
                continue
            canonical = mapping.get(label)
            if canonical is None:
                unmapped.append(clean_text(name) or str(name))
            elif canonical not in columns:
                columns[canonical] = str(name)
        return columns, unmapped
