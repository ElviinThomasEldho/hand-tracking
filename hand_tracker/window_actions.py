"""OS window actions triggered by hand gestures."""

from __future__ import annotations

import os
import sys
import time

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.windll.user32
    _kernel32 = ctypes.windll.kernel32

    _KEYEVENTF_KEYUP = 0x0002
    _KEYEVENTF_EXTENDEDKEY = 0x0001
    _VK_TAB = 0x09
    _VK_MENU = 0x12
    _VK_LMENU = 0xA4
    _VK_RMENU = 0xA5
    _VK_SHIFT = 0x10
    _VK_LSHIFT = 0xA0
    _VK_RSHIFT = 0xA1
    _VK_CONTROL = 0x11
    _VK_LCONTROL = 0xA2
    _VK_RCONTROL = 0xA3
    _INPUT_KEYBOARD = 1

    _GW_HWNDNEXT = 2
    _GW_OWNER = 4
    _GWL_EXSTYLE = -20
    _WS_EX_TOOLWINDOW = 0x00000080
    _WS_EX_APPWINDOW = 0x00040000
    _SW_SHOW = 5
    _SW_RESTORE = 9
    _ASFW_ANY = 0xFFFFFFFF

    _ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", _ULONG_PTR),
        ]

    class HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wintypes.DWORD),
            ("wParamL", wintypes.WORD),
            ("wParamH", wintypes.WORD),
        ]

    class INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", MOUSEINPUT),
            ("ki", KEYBDINPUT),
            ("hi", HARDWAREINPUT),
        ]

    class INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wintypes.DWORD),
            ("union", INPUT_UNION),
        ]

    _ENUM_WINDOWS = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


_EXCLUDED_WINDOW_TITLES = frozenset({"Hand Tracking"})
_own_process_id: int | None = None
_cycle_index: int = -1
_last_window_handles: tuple[int, ...] = ()
_alt_tab_held = False


def release_stuck_modifiers() -> None:
    """Release modifier keys that may have been left down by synthetic input."""
    global _alt_tab_held
    if sys.platform != "win32":
        return

    end_alt_tab_cycle()

    for vk in (
        _VK_LMENU,
        _VK_RMENU,
        _VK_MENU,
        _VK_LSHIFT,
        _VK_RSHIFT,
        _VK_SHIFT,
        _VK_LCONTROL,
        _VK_RCONTROL,
        _VK_CONTROL,
    ):
        _user32.keybd_event(vk, 0, _KEYEVENTF_KEYUP, 0)

    _alt_tab_held = False


def begin_alt_tab_cycle() -> bool:
    """Hold Alt to enter the Windows task-switcher cycle."""
    global _alt_tab_held
    if sys.platform != "win32":
        return False
    if _alt_tab_held:
        return True

    if hasattr(_user32, "AllowSetForegroundWindow"):
        _user32.AllowSetForegroundWindow(_ASFW_ANY)

    _user32.keybd_event(_VK_LMENU, 0, 0, 0)
    _alt_tab_held = True
    return True


def _send_tab_press() -> bool:
    """Send one Tab key press."""
    if sys.platform != "win32":
        return False
    if _send_vk(_VK_TAB) and _send_vk(_VK_TAB, key_up=True):
        return True
    _user32.keybd_event(_VK_TAB, 0, 0, 0)
    _user32.keybd_event(_VK_TAB, 0, _KEYEVENTF_KEYUP, 0)
    return True


def start_alt_tab_cycle() -> bool:
    """Hold Alt and press Tab once to open the task switcher."""
    if not begin_alt_tab_cycle():
        return False
    time.sleep(0.05)
    return _send_tab_press()


def alt_tab_cycle_step() -> bool:
    """Advance one entry in the Alt+Tab switcher while Alt stays held."""
    if sys.platform != "win32":
        return False
    if not _alt_tab_held and not begin_alt_tab_cycle():
        return False

    time.sleep(0.03)
    return _send_tab_press()


def end_alt_tab_cycle() -> None:
    """Release Alt and confirm the highlighted window."""
    global _alt_tab_held
    if sys.platform != "win32" or not _alt_tab_held:
        return

    _user32.keybd_event(_VK_LMENU, 0, _KEYEVENTF_KEYUP, 0)
    _alt_tab_held = False
    time.sleep(0.01)


def _get_own_process_id() -> int:
    global _own_process_id
    if _own_process_id is None:
        _own_process_id = os.getpid()
    return _own_process_id


def _window_title(hwnd: int) -> str:
    length = _user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def _window_process_id(hwnd: int) -> int:
    pid = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _is_excluded_window(hwnd: int) -> bool:
    title = _window_title(hwnd)
    if title in _EXCLUDED_WINDOW_TITLES:
        return True
    return _window_process_id(hwnd) == _get_own_process_id()


def _is_switchable_window(hwnd: int) -> bool:
    """True for normal visible top-level application windows."""
    if not hwnd or not _user32.IsWindowVisible(hwnd):
        return False
    if _is_excluded_window(hwnd):
        return False
    if not _window_title(hwnd):
        return False

    owner = _user32.GetWindow(hwnd, _GW_OWNER)
    if owner and _user32.IsWindowVisible(owner):
        return False

    ex_style = _user32.GetWindowLongW(hwnd, _GWL_EXSTYLE)
    if (ex_style & _WS_EX_TOOLWINDOW) and not (ex_style & _WS_EX_APPWINDOW):
        return False

    return True


def _collect_switchable_windows() -> list[int]:
    """Collect visible application windows in front-to-back z-order."""
    if sys.platform != "win32":
        return []

    candidates: list[int] = []

    def callback(hwnd: int, _lparam: int) -> bool:
        if _is_switchable_window(hwnd):
            candidates.append(hwnd)
        return True

    _user32.EnumWindows(_ENUM_WINDOWS(callback), 0)

    candidate_set = set(candidates)
    z_ordered: list[int] = []
    hwnd = _user32.GetTopWindow(0)
    while hwnd:
        if hwnd in candidate_set:
            z_ordered.append(hwnd)
        hwnd = _user32.GetWindow(hwnd, _GW_HWNDNEXT)

    for hwnd in candidates:
        if hwnd not in z_ordered:
            z_ordered.append(hwnd)

    return z_ordered


def _sync_cycle_index(windows: list[int]) -> None:
    """Keep the round-robin index valid when the window list changes."""
    global _cycle_index, _last_window_handles

    if windows == list(_last_window_handles):
        return

    if not windows:
        _cycle_index = -1
        _last_window_handles = ()
        return

    if _last_window_handles and 0 <= _cycle_index < len(_last_window_handles):
        previous_hwnd = _last_window_handles[_cycle_index]
        if previous_hwnd in windows:
            _cycle_index = windows.index(previous_hwnd)
        else:
            _cycle_index = min(_cycle_index, len(windows) - 1)
    elif _cycle_index >= len(windows):
        _cycle_index = len(windows) - 1

    _last_window_handles = tuple(windows)


def _activate_window(hwnd: int) -> bool:
    """Bring a window to the foreground."""
    if sys.platform != "win32" or not hwnd:
        return False

    if _user32.IsIconic(hwnd):
        _user32.ShowWindow(hwnd, _SW_RESTORE)
    else:
        _user32.ShowWindow(hwnd, _SW_SHOW)

    if hasattr(_user32, "SwitchToThisWindow"):
        _user32.SwitchToThisWindow(hwnd, True)

    foreground = _user32.GetForegroundWindow()
    target_thread = _user32.GetWindowThreadProcessId(hwnd, None)
    foreground_thread = _user32.GetWindowThreadProcessId(foreground, None)
    current_thread = _kernel32.GetCurrentThreadId()

    attached = False
    if foreground_thread and target_thread and foreground_thread != target_thread:
        attached = bool(
            _user32.AttachThreadInput(current_thread, foreground_thread, True)
            and _user32.AttachThreadInput(current_thread, target_thread, True)
        )

    try:
        _user32.SetForegroundWindow(hwnd)
        _user32.BringWindowToTop(hwnd)
    finally:
        if attached:
            _user32.AttachThreadInput(current_thread, foreground_thread, False)
            _user32.AttachThreadInput(current_thread, target_thread, False)

    return _user32.GetForegroundWindow() == hwnd


def _switch_window_zorder(*, reverse: bool = False) -> bool:
    """Switch focus through all app windows in round-robin order."""
    global _cycle_index
    if sys.platform != "win32":
        return False

    windows = _collect_switchable_windows()
    if len(windows) < 1:
        return False

    _sync_cycle_index(windows)

    current = _user32.GetForegroundWindow()
    step = -1 if reverse else 1
    attempts = len(windows) if len(windows) > 1 else 1

    for _ in range(attempts):
        _cycle_index = (_cycle_index + step) % len(windows)
        target = windows[_cycle_index]
        if len(windows) == 1 or target != current:
            return _activate_window(target)

    return False


def _send_vk(vk: int, *, key_up: bool = False, extended: bool = False) -> bool:
    """Send a key event with SendInput."""
    if sys.platform != "win32":
        return False

    flags = _KEYEVENTF_KEYUP if key_up else 0
    if extended:
        flags |= _KEYEVENTF_EXTENDEDKEY

    event = INPUT(
        type=_INPUT_KEYBOARD,
        union=INPUT_UNION(
            ki=KEYBDINPUT(
                wVk=vk,
                dwFlags=flags,
            ),
        ),
    )
    return _user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) == 1


def _alt_tab_sendinput(*, reverse: bool = False) -> bool:
    """Fallback Alt+Tab using SendInput."""
    if sys.platform != "win32":
        return False

    try:
        if hasattr(_user32, "AllowSetForegroundWindow"):
            _user32.AllowSetForegroundWindow(_ASFW_ANY)

        if not _send_vk(_VK_LMENU, extended=True):
            return False
        if reverse and not _send_vk(_VK_LSHIFT):
            return False

        time.sleep(0.05)
        if not _send_vk(_VK_TAB):
            return False
        if not _send_vk(_VK_TAB, key_up=True):
            return False

        time.sleep(0.15)

        if reverse:
            _send_vk(_VK_LSHIFT, key_up=True)
        _send_vk(_VK_LMENU, key_up=True, extended=True)
        return True
    finally:
        time.sleep(0.01)
        release_stuck_modifiers()


def _alt_tab(*, reverse: bool = False) -> bool:
    """Switch windows using direct activation, then Alt+Tab as fallback."""
    if _switch_window_zorder(reverse=reverse):
        return True
    return _alt_tab_sendinput(reverse=reverse)


def close_focused_window() -> bool:
    """Close the currently focused window (same as clicking the close button)."""
    if sys.platform != "win32":
        return False

    hwnd = _user32.GetForegroundWindow()
    if not hwnd or _is_excluded_window(hwnd):
        return False

    wm_close = 0x0010
    return bool(_user32.PostMessageW(hwnd, wm_close, 0, 0))


def minimize_focused_window() -> bool:
    """Minimize the currently focused window. Returns True if the action was sent."""
    if sys.platform != "win32":
        return False

    hwnd = _user32.GetForegroundWindow()
    if not hwnd:
        return False

    sw_minimize = 6
    return bool(_user32.ShowWindow(hwnd, sw_minimize))


def switch_window_next() -> bool:
    """Switch to the next window in the full app list."""
    return _alt_tab(reverse=False)


def switch_window_previous() -> bool:
    """Switch to the previous window in the full app list."""
    return _alt_tab(reverse=True)
