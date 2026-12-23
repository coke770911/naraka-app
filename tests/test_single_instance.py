"""單一執行個體保護測試。"""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from naraka.single_instance import SingleInstance, focus_existing_window

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="具名 Mutex 僅限 Windows")

ROOT = Path(__file__).resolve().parents[1]


def _name() -> str:
    return f"Local\\NarakaStarMonitor.Test.{uuid.uuid4().hex}"


def test_second_acquire_is_refused_until_release():
    name = _name()
    first = SingleInstance(name)
    second = SingleInstance(name)
    try:
        assert first.acquire() is True
        assert first.acquire() is True  # 重複呼叫不會把自己擋掉
        assert second.acquire() is False
        first.release()
        assert second.acquire() is True
    finally:
        first.release()
        second.release()


def test_other_process_is_refused_and_lock_frees_when_holder_exits():
    name = _name()
    code = (
        "import sys; from naraka.single_instance import SingleInstance; "
        "print(SingleInstance(sys.argv[1]).acquire())"
    )

    def run() -> str:
        return subprocess.run(
            [sys.executable, "-c", code, name],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.strip()

    holder = SingleInstance(name)
    assert holder.acquire() is True
    try:
        assert run() == "False"
    finally:
        holder.release()
    assert run() == "True"  # 前一個子行程結束後鎖已自動釋放
    assert run() == "True"


def test_focus_existing_window_returns_false_when_no_window():
    assert focus_existing_window(f"不存在的視窗 {uuid.uuid4().hex}") is False
