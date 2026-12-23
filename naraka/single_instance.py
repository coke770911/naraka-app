"""單一執行個體保護：同一位使用者同時只能開一個視窗。

兩個視窗會同時寫入同一份 ``config.json`` 與 ``monitor.db``，並各自掃描、重複通知。
以 Windows 具名 Mutex 判斷是否已有執行個體；Mutex 由作業系統在行程結束時自動釋放，
程式當掉也不會留下過期的鎖檔。非 Windows 或 API 不可用時一律放行，不影響啟動。
"""

from __future__ import annotations

import ctypes
import sys
from typing import Any, Optional

#: ``Local\`` 前綴表示範圍為目前登入工作階段，與每位使用者各自的資料目錄一致
MUTEX_NAME = "Local\\NarakaStarMonitor.SingleInstance"
ERROR_ALREADY_EXISTS = 183
SW_RESTORE = 9
MB_ICONINFORMATION = 0x40


class SingleInstance:
    """持有具名 Mutex；物件存活期間其他行程的 :meth:`acquire` 會回傳 False。"""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self._name: str = name
        self._kernel32: Optional[Any] = _load_library("kernel32")
        self._handle: Optional[int] = None

    def acquire(self) -> bool:
        """取得鎖；已有其他執行個體時回傳 False。"""
        if self._handle is not None:
            return True
        api = self._kernel32
        if api is None:
            return True
        handle: Optional[int] = api.CreateMutexW(None, False, self._name)
        if not handle:
            return True  # 無法建立 Mutex 時寧可放行，不能因此擋住使用者啟動程式
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            api.CloseHandle(handle)
            return False
        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is not None and self._kernel32 is not None:
            self._kernel32.CloseHandle(self._handle)
        self._handle = None


def focus_existing_window(title: str) -> bool:
    """把既有執行個體的視窗還原並帶到前景；找不到視窗時回傳 False。"""
    api = _load_library("user32")
    if api is None:
        return False
    hwnd: Optional[int] = api.FindWindowW(None, title)
    if not hwnd:
        return False
    if api.IsIconic(hwnd):
        api.ShowWindow(hwnd, SW_RESTORE)
    api.SetForegroundWindow(hwnd)
    return True


def notify_already_running(title: str) -> None:
    """找不到既有視窗可切換時（例如舊版本仍在執行），以訊息框告知使用者。"""
    api = _load_library("user32")
    if api is None:
        return
    api.MessageBoxW(None, "程式已經在執行中，請切換到已開啟的視窗。", title, MB_ICONINFORMATION)


def _load_library(name: str) -> Optional[Any]:
    if sys.platform != "win32":
        return None
    try:
        api = ctypes.WinDLL(name, use_last_error=True)
    except OSError:
        return None
    # HANDLE／HWND 是指標，未設型別會被截斷成 32 位元
    if name == "kernel32":
        api.CreateMutexW.restype = ctypes.c_void_p
        api.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
        api.CloseHandle.argtypes = (ctypes.c_void_p,)
    else:
        api.FindWindowW.restype = ctypes.c_void_p
        api.FindWindowW.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p)
        api.IsIconic.argtypes = (ctypes.c_void_p,)
        api.ShowWindow.argtypes = (ctypes.c_void_p, ctypes.c_int)
        api.SetForegroundWindow.argtypes = (ctypes.c_void_p,)
        api.MessageBoxW.argtypes = (
            ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint,
        )
    return api
