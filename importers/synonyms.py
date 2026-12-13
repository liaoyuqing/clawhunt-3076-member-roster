"""会员等级与行业门类的同义词表（YAML）。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from importers.cleaning import clean_text


@dataclass(frozen=True)
class TierSynonyms:
    """等级同义词：标签 → tier_code；标签与代码都接受直接命中。"""

    codes: dict[str, str]

    @classmethod
    def load(cls, path: str | Path) -> "TierSynonyms":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        mapping: dict[str, str] = {}
        for code, labels in (data.get("tier_codes") or {}).items():
            code_text = str(code)
            mapping[code_text.lower()] = code_text
            for label in labels or []:
                key = clean_text(label)
                if key:
                    mapping[key.lower()] = code_text
        return cls(codes=mapping)

    def resolve(self, raw: object) -> str | None:
        text = clean_text(raw)
        if text is None:
            return None
        return self.codes.get(text.lower())


@dataclass(frozen=True)
class IndustrySynonyms:
    """行业同义词：命中最长的关键词，返回国民经济行业分类门类代码（单字母）。"""

    keywords: tuple[tuple[str, str], ...]

    @classmethod
    def load(cls, path: str | Path) -> "IndustrySynonyms":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        pairs: list[tuple[str, str]] = []
        for category in data.get("categories") or []:
            code = str(category.get("code", "")).strip().upper()
            for keyword in category.get("keywords") or []:
                key = clean_text(keyword)
                if key and code:
                    pairs.append((key, code))
        return cls(keywords=tuple(pairs))

    def resolve(self, raw: object) -> str | None:
        text = clean_text(raw)
        if text is None:
            return None
        best: tuple[int, str] | None = None
        for order, (keyword, code) in enumerate(self.keywords):
            if keyword in text:
                candidate = (len(keyword), code)
                if best is None or candidate[0] > best[0]:
                    best = candidate
        return best[1] if best else None
