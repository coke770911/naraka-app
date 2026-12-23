"""Naraka 星格監控工具 - 進入點。

    python main.py
"""

from __future__ import annotations

import sys
import traceback

from naraka import WINDOW_TITLE
from naraka.single_instance import SingleInstance, focus_existing_window, notify_already_running


def main() -> int:
    # 必須在整個程式執行期間持有；已有執行個體時切到既有視窗後直接結束
    guard = SingleInstance()
    if not guard.acquire():
        if not focus_existing_window(WINDOW_TITLE):
            notify_already_running(WINDOW_TITLE)
        return 0

    from naraka.ui.app import NarakaApp  # 延後載入：重複啟動時不必初始化介面

    try:
        app = NarakaApp()
    except Exception:
        traceback.print_exc()
        return 1
    try:
        app.mainloop()
    except KeyboardInterrupt:
        app._on_close()
    finally:
        guard.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())
