"""逐行比对预演结果与预期答案文件，输出 diff 计数（用于 AC 5 的硬证据）。"""

from __future__ import annotations

import argparse
import difflib
import json
from pathlib import Path
from typing import Sequence


def canonical(line: str) -> str:
    """把一行 JSON 规范化，避免键顺序与空白造成假差异。"""
    return json.dumps(json.loads(line), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def load_rows(path: str | Path) -> list[str]:
    text = Path(path).read_text(encoding="utf-8")
    return [canonical(line) for line in text.splitlines() if line.strip()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="预演结果与预期答案逐行比对")
    parser.add_argument("--actual", required=True, help="预演结果文件")
    parser.add_argument("--expected", required=True, help="预期答案文件")
    parser.add_argument("--log", help="比对日志输出路径")
    args = parser.parse_args(argv)

    actual = load_rows(args.actual)
    expected = load_rows(args.expected)
    report: list[str] = [
        "# 逐行比对：预演结果 vs 预期答案",
        f"actual={Path(args.actual).as_posix()}",
        f"expected={Path(args.expected).as_posix()}",
        f"actual_rows={len(actual)}",
        f"expected_rows={len(expected)}",
    ]
    mismatch = 0
    for index in range(max(len(actual), len(expected))):
        left = actual[index] if index < len(actual) else "<missing-line>"
        right = expected[index] if index < len(expected) else "<missing-line>"
        if left == right:
            report.append(f"line {index + 1:02d} equal")
        else:
            mismatch += 1
            report.append(f"line {index + 1:02d} differ")

    if mismatch:
        report.append("")
        report.extend(
            difflib.unified_diff(
                expected,
                actual,
                fromfile="expected",
                tofile="actual",
                lineterm="",
            )
        )
        report.append(f"diff={mismatch}")
    else:
        report.append(f"diff=0 rows={len(expected)}")

    text = "\n".join(report)
    if args.log:
        log_path = Path(args.log)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if mismatch == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
