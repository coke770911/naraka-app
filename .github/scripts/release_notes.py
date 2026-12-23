"""產生 GitHub Release 說明：下載步驟 + README「版本紀錄」中該版本的段落。

    python .github/scripts/release_notes.py v1.3.0 out.md
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

README: Path = Path(__file__).resolve().parents[2] / "README.md"


def version_section(readme: str, version: str) -> str:
    """取出 ``### <version>`` 到下一個標題之間的內容；找不到時回傳空字串。"""
    match = re.search(
        rf"^### {re.escape(version)}[ \t]*\n(.*?)(?=^#{{1,3}} |\Z)", readme, re.M | re.S
    )
    return match.group(1).strip() if match else ""


def build_notes(tag: str, readme: str) -> str:
    version = tag.removeprefix("v")
    changes = version_section(readme, version) or "詳見 README 的版本紀錄。"
    return (
        "## 下載與使用\n\n"
        "下載下方的 `NarakaStarMonitor.exe`，直接執行即可，不需要解壓縮或安裝。\n\n"
        "適用 Windows 10／11（64 位元），不需要另外安裝 Python。執行檔未經數位簽章，"
        "首次執行時 Windows SmartScreen 可能出現警告；啟動時需先自我解壓，約需數秒。\n\n"
        f"## {version}\n\n{changes}\n"
    )


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    tag, output = argv[1], Path(argv[2])
    output.write_text(
        build_notes(tag, README.read_text(encoding="utf-8")), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
