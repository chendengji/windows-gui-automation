# -*- coding: utf-8 -*-
"""
Windows 原生鼠标/键盘输入(ctypes + user32)，替代 macOS-only 的 computer-control-mcp。
用法(作为模块或命令行):
  python win_input.py click <x> <y>
  python win_input.py dblclick <x> <y>
  python win_input.py rclick <x> <y>
  python win_input.py move <x> <y>
  python win_input.py type "<文本>"
  python win_input.py key <按键>          (如 enter, tab, esc, f1..f12)
  python win_input.py hotkey <mod1>+<key> (如 ctrl+v, alt+tab, ctrl+shift+s)
  python win_input.py paste "<文本>"      (写剪贴板后 Ctrl+V)
坐标是物理屏幕像素。
"""
import ctypes, sys, time
import ctypes.wintypes

user32 = ctypes.windll.user32

# --- mouse_event flags ---
LEFTDOWN, LEFTUP = 0x02, 0x04
RIGHTDOWN, RIGHTUP = 0x08, 0x10
MIDDLEDOWN, MIDDLEUP = 0x20, 0x40
MOVE = 0x0001

# --- virtual key codes (常用) ---
VK = {
    "back": 0x08, "tab": 0x09, "enter": 0x0D, "shift": 0x10, "ctrl": 0x11,
    "alt": 0x12, "esc": 0x1B, "space": 0x20, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28, "delete": 0x2E, "home": 0x24, "end": 0x23,
}
for i in range(1, 13):
    VK["f%d" % i] = 0x6F + i


def move(x, y):
    user32.SetCursorPos(int(x), int(y))


def _mouse(flag):
    user32.mouse_event(flag, 0, 0, 0, 0)


def click(x, y, button="left"):
    move(x, y)
    time.sleep(0.05)
    if button == "left":
        _mouse(LEFTDOWN); time.sleep(0.04); _mouse(LEFTUP)
    elif button == "right":
        _mouse(RIGHTDOWN); time.sleep(0.04); _mouse(RIGHTUP)
    elif button == "middle":
        _mouse(MIDDLEDOWN); time.sleep(0.04); _mouse(MIDDLEUP)


def dblclick(x, y):
    click(x, y); time.sleep(0.08); click(x, y)


def key_press(vk):
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.03)
    user32.keybd_event(vk, 0, 2, 0)  # KEYUP


def _vk_of(ch):
    """单字符 -> 正确 VK 码。字母用大写(VK_A=65=ord('A')), 数字/符号用 ord。"""
    if len(ch) == 1:
        if ch.isalpha():
            return ord(ch.upper())
        return ord(ch)
    return VK.get(ch, 0)


def key(name):
    key_press(VK.get(name.lower(), 0x0D) if name.lower() not in "abcdefghijklmnopqrstuvwxyz0123456789" else ord(name.lower()))


def hotkey(combo):
    """combo: 'ctrl+v', 'alt+tab', 'ctrl+shift+s'"""
    parts = [p.strip().lower() for p in combo.split("+")]
    mods, main = parts[:-1], parts[-1]
    vks = []
    for m in mods:
        vks.append(VK.get(m, 0))
    main_vk = VK.get(main, _vk_of(main) if len(main) == 1 else 0)
    for v in vks:
        user32.keybd_event(v, 0, 0, 0)
    if main_vk:
        user32.keybd_event(main_vk, 0, 0, 0)
        time.sleep(0.03)
        user32.keybd_event(main_vk, 0, 2, 0)
    for v in reversed(vks):
        user32.keybd_event(v, 0, 2, 0)


def set_clipboard(text):
    CF_UNICODETEXT = 13
    kernel32 = ctypes.windll.kernel32
    # 关键: 64 位下指针必须用 c_void_p, 否则被截断为 32 位
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.OpenClipboard.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    user32.CloseClipboard.argtypes = []
    user32.EmptyClipboard.argtypes = []

    user32.OpenClipboard(0)
    user32.EmptyClipboard()
    data = text.encode("utf-16-le") + b"\x00\x00"
    hmem = kernel32.GlobalAlloc(0x0042, len(data))
    if not hmem:
        user32.CloseClipboard()
        raise OSError("GlobalAlloc failed")
    p = kernel32.GlobalLock(hmem)
    if not p:
        kernel32.GlobalFree(hmem)
        user32.CloseClipboard()
        raise OSError("GlobalLock failed")
    ctypes.memmove(p, data, len(data))
    kernel32.GlobalUnlock(hmem)
    user32.SetClipboardData(CF_UNICODETEXT, hmem)
    user32.CloseClipboard()


def paste_text(text):
    set_clipboard(text)
    time.sleep(0.05)
    hotkey("ctrl+v")


def type_text(text):
    paste_text(text)  # 剪贴板粘贴最可靠


def type_keys(text):
    """逐字符直接按键输入(keybd_event), 不依赖剪贴板/Ctrl+V。
    适用于数字/字母等。选中文本时输入会替换选中内容。"""
    for ch in text:
        vk = _vk_of(ch)
        if not vk:
            continue
        need_shift = ch.isupper()
        if need_shift:
            user32.keybd_event(VK["shift"], 0, 0, 0)
        user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(vk, 0, 2, 0)
        if need_shift:
            user32.keybd_event(VK["shift"], 0, 2, 0)
        time.sleep(0.02)


def type_unicode(text):
    """用 SendInput + KEYEVENTF_UNICODE 输入文本。
    直接按 Unicode 码点送字符, 绕过键盘布局/输入法(IME), 对数字/字母/符号均可靠。"""
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort),
                    ("dwFlags", ctypes.c_uint), ("time", ctypes.c_uint),
                    ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long),
                    ("mouseData", ctypes.c_uint), ("dwFlags", ctypes.c_uint),
                    ("time", ctypes.c_uint), ("dwExtraInfo", ctypes.POINTER(ctypes.c_ulong))]
    class INPUT_UNION(ctypes.Union):
        _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]
    class INPUT(ctypes.Structure):
        _fields_ = [("type", ctypes.c_uint), ("u", INPUT_UNION)]

    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002
    INPUT_KEYBOARD = 1

    items = []
    for ch in text:
        items.append(INPUT(INPUT_KEYBOARD, INPUT_UNION(ki=KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE, 0, None))))
        items.append(INPUT(INPUT_KEYBOARD, INPUT_UNION(ki=KEYBDINPUT(0, ord(ch), KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, None))))
    n = len(items)
    if n == 0:
        return
    Arr = INPUT * n
    arr = Arr(*items)
    sent = user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    print("type_unicode sent", sent, "/", n)


def setfield(x, y, value):
    """点击字段 -> Ctrl+A 全选 -> 输入值 -> 回车"""
    click(int(x), int(y))
    time.sleep(0.25)
    hotkey("ctrl+a")
    time.sleep(0.15)
    paste_text(str(value))
    time.sleep(0.15)
    key_press(VK["enter"])
    time.sleep(0.2)


def setfield_keys(x, y, value):
    """可靠序列: 双击(进编辑态) -> Ctrl+A(全选) -> 逐字符输入 -> 回车"""
    dblclick(int(x), int(y))
    time.sleep(0.3)
    hotkey("ctrl+a")
    time.sleep(0.25)
    type_keys(str(value))
    time.sleep(0.15)
    key_press(VK["enter"])
    time.sleep(0.2)


def _find_windows(title_substr):
    """枚举顶层窗口, 返回标题包含 title_substr 的句柄列表"""
    hwnds = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    @WNDENUMPROC
    def cb(hwnd, lparam):
        n = user32.GetWindowTextLengthW(hwnd)
        if n:
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if title_substr in buf.value:
                hwnds.append(hwnd)
        return True
    user32.EnumWindows(cb, 0)
    return hwnds


def focus(title_substr):
    """按标题子串找到窗口并置前(恢复+激活), 返回句柄"""
    hwnds = _find_windows(title_substr)
    if not hwnds:
        print("focus: window not found for", title_substr)
        return None
    hwnd = hwnds[0]
    user32.ShowWindow(hwnd, 9)   # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.3)
    print("focus: activated", hex(hwnd))
    return hwnd


def _get_window_pid(hwnd):
    """取窗口所属进程 PID"""
    pid = ctypes.c_ulong(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _get_pid_by_process_name(proc_name):
    """按进程名(如 'AE_DS5')取 PID 列表(可能多个实例)"""
    pids = []
    kernel32 = ctypes.windll.kernel32
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    kernel32.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    arr = (ctypes.c_ulong * 4096)()
    cb = ctypes.c_ulong()
    PSAPI = ctypes.windll.psapi
    if PSAPI.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(cb)):
        n = cb.value // ctypes.sizeof(ctypes.c_ulong)
        for i in range(n):
            pid = arr[i]
            if not pid:
                continue
            h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if h:
                try:
                    size = ctypes.c_ulong(260)
                    img = ctypes.create_unicode_buffer(size.value)
                    if kernel32.QueryFullProcessImageNameW(h, 0, img, ctypes.byref(size)):
                        exe = img.value
                        base = exe.replace("\\", "/").rsplit("/", 1)[-1]
                        if base.lower() in (proc_name.lower(), proc_name.lower() + ".exe"):
                            pids.append(pid)
                finally:
                    kernel32.CloseHandle(h)
    return pids


def find_proc_window(process_name):
    """按进程名找到主窗口(可见、有标题、非工具窗), 取面积最大者。通用, 不依赖标题。
    返回主窗口句柄(多个则取面积最大者, 避免弹窗被误当主窗)。"""
    pids = set(_get_pid_by_process_name(process_name))
    if not pids:
        print("find_proc_window: process not found:", process_name)
        return None
    GWL_STYLE = -16
    GWL_EXSTYLE = -20
    WS_VISIBLE = 0x10000000
    WS_EX_TOOLWINDOW = 0x00000080
    candidates = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @WNDENUMPROC
    def cb(hwnd, lparam):
        if _get_window_pid(hwnd) in pids and user32.IsWindowVisible(hwnd):
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            n = user32.GetWindowTextLengthW(hwnd)
            if (style & WS_VISIBLE) and n > 0 and not (ex & WS_EX_TOOLWINDOW):
                candidates.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    if not candidates:
        print("find_proc_window: no visible main window for", process_name)
        return None
    # 取面积最大者作为主窗口(弹窗出现时 z 序最前可能是弹窗, 主窗面积最大)
    def _area(h):
        r = ctypes.wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        return (r.right - r.left) * (r.bottom - r.top)
    hwnd = max(candidates, key=_area)
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    print("find_proc_window: main window", hex(hwnd), "title=", buf.value)
    return hwnd


def focus_hwnd(hwnd):
    """稳健把指定句柄置前: 恢复 + 若被禁用先 EnableWindow + 多法激活 + 验证。"""
    if not hwnd:
        return False
    GA_ROOT = 2
    root = user32.GetAncestor(hwnd, GA_ROOT) or hwnd
    if user32.IsWindowEnabled(root) == 0:
        user32.EnableWindow(root, True)   # DS5 有时会自禁用主窗导致激活失败/错误框
        time.sleep(0.1)
    user32.ShowWindow(root, 9)   # SW_RESTORE
    time.sleep(0.15)
    ok = user32.SetForegroundWindow(root)
    if not ok:
        # 备选: 先最小化再恢复, 强制引发激活
        user32.ShowWindow(root, 6)   # SW_MINIMIZE
        time.sleep(0.2)
        user32.ShowWindow(root, 9)   # SW_RESTORE
        time.sleep(0.2)
        ok = user32.SetForegroundWindow(root)
    if not ok:
        # 备选: AttachThreadInput 借前台线程输入队列来激活
        fg = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg, None)
        cur_tid = ctypes.windll.kernel32.GetCurrentThreadId()
        tgt_tid = user32.GetWindowThreadProcessId(root, None)
        if fg_tid and tgt_tid and fg_tid != tgt_tid:
            user32.AttachThreadInput(cur_tid, fg_tid, True)
            user32.AttachThreadInput(cur_tid, tgt_tid, True)
            user32.BringWindowToTop(root)
            user32.SetForegroundWindow(root)
            user32.AttachThreadInput(cur_tid, fg_tid, False)
            user32.AttachThreadInput(cur_tid, tgt_tid, False)
            ok = user32.GetForegroundWindow() == root
    time.sleep(0.3)
    return user32.GetForegroundWindow() == root


def minimize(title_substr):
    """按标题子串最小化窗口(多个则全部), 返回数量"""
    hwnds = _find_windows(title_substr)
    for hwnd in hwnds:
        user32.ShowWindow(hwnd, 6)   # SW_MINIMIZE
    print("minimize: minimized", len(hwnds), "window(s)")
    return len(hwnds)


def is_foreground(title_substr):
    """(保留兼容)指定标题的窗口是否为当前前台窗口"""
    hwnds = _find_windows(title_substr)
    if not hwnds:
        return False
    return user32.GetForegroundWindow() == hwnds[0]


def is_foreground_proc(process_name):
    """当前前台窗口是否属于指定进程(可执行名, 如 AE_DS5)。不依赖标题, 通用。"""
    fg = user32.GetForegroundWindow()
    if not fg:
        return False
    return _get_window_pid(fg) in set(_get_pid_by_process_name(process_name))


def minimize_terminal():
    """最小化 pi 终端(WindowsTerminal/OpenConsole), 避免遮挡 DS5 弹窗。按进程名定位。"""
    minimized = []
    for pname in ("WindowsTerminal", "WindowsTerminalPreview", "OpenConsole"):
        pids = set(_get_pid_by_process_name(pname))
        if not pids:
            continue
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        @WNDENUMPROC
        def cb(hwnd, lparam):
            if _get_window_pid(hwnd) in pids and user32.IsWindowVisible(hwnd):
                user32.ShowWindow(hwnd, 6)   # SW_MINIMIZE
                minimized.append(hwnd)
            return True

        user32.EnumWindows(cb, 0)
    total = len(minimized)
    print("minimize_terminal: minimized", total, "window(s)")
    return total


def ime_off():
    """关闭当前前台窗口的中文输入法(IME), 使键盘输入为英文/ASCII。
    在使用 keybd_event/粘贴 输入数字/字母前应先调用, 避免中文输入法拦截。"""
    try:
        imm32 = ctypes.windll.imm32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            print("ime_off: no foreground window")
            return
        hIMC = imm32.ImmGetContext(hwnd)
        if hIMC:
            imm32.ImmSetOpenStatus(hIMC, 0)   # 0 = 关闭(英文)
            imm32.ImmReleaseContext(hwnd, hIMC)
            print("ime_off: IME disabled (English)")
        else:
            print("ime_off: no IME context")
    except Exception as e:
        print("ime_off error:", e)


def ensure_focus(title_substr):
    """(旧)按标题聚焦。标题随软件状态变时不可靠, DS5 请改用 ensure_focus_proc。"""
    if is_foreground(title_substr):
        print("focus ok:", title_substr)
        return True
    focus(title_substr)
    time.sleep(0.2)
    ok = is_foreground(title_substr)
    print("focus", "ok" if ok else "FAIL", title_substr)
    return ok


def ensure_focus_proc(process_name):
    """窗口聚焦检查(按进程名定位, 不依赖标题): 不在前台则置前。通用。
    每次点击/输入前调用, 避免输入落到其他窗口(如终端)。"""
    if is_foreground_proc(process_name):
        print("focus ok:", process_name)
        return True
    hwnd = find_proc_window(process_name)
    if hwnd:
        focus_hwnd(hwnd)
    time.sleep(0.2)
    ok = is_foreground_proc(process_name)
    print("focus_proc", "ok" if ok else "FAIL", process_name)
    return ok


# --- 用户活动检测(避免自动化与用户抢鼠标/键盘) ---
_user_busy_count = 0   # 连续检测到用户活动的轮数


def _last_input_sec():
    """距系统最后一次键盘/鼠标输入经过的秒数(GetLastInputInfo)。"""
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii))
    now = ctypes.windll.kernel32.GetTickCount()
    # GetTickCount 32 位回绕处理
    diff = now - lii.dwTime
    if diff < 0:
        diff += 2 ** 32
    return diff / 1000.0


def user_active(threshold=1.5):
    """用户最近 threshold 秒内是否有键盘/鼠标输入(正在操作电脑)。True=用户在动。"""
    try:
        return _last_input_sec() < threshold
    except Exception:
        return False


def wait_user_idle(timeout=8.0, threshold=1.5):
    """等待用户停下(最多 timeout 秒)。返回 True=已空闲可操作; False=超时用户仍占用。"""
    if not user_active(threshold):
        return True
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not user_active(threshold):
            return True
        time.sleep(0.3)
    return False


def check_user_busy(timeout=8.0, threshold=1.5, pause_after=3):
    """点击/输入前守卫: 若用户最近在操作, 等待其停下。
    连续 pause_after 次检测到用户活动→返回 False(调用方应暂停本轮操作, 等下轮)。
    返回 True=可以操作。"""
    global _user_busy_count
    if not user_active(threshold):
        _user_busy_count = 0
        return True
    _user_busy_count += 1
    if _user_busy_count >= pause_after:
        print("check_user_busy: 用户连续 %d 次占用, 暂停本轮操作" % _user_busy_count)
        return False
    if wait_user_idle(timeout, threshold):
        _user_busy_count = 0
        return True
    print("check_user_busy: 用户仍占用(超时), 跳过本次")
    return False


def setfield_clear(x, y, value):
    """点击字段 -> Backspace x5 + Del x5 清空默认值 -> Unicode输入 -> 回车"""
    click(int(x), int(y))
    time.sleep(0.25)
    for _ in range(5):
        key_press(VK["back"])
        time.sleep(0.03)
    for _ in range(5):
        key_press(VK["delete"])
        time.sleep(0.03)
    type_unicode(str(value))
    time.sleep(0.12)
    key_press(VK["enter"])
    time.sleep(0.2)


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0]
    if cmd == "click":
        click(int(a[1]), int(a[2])); print("clicked", a[1], a[2])
    elif cmd == "dblclick":
        dblclick(int(a[1]), int(a[2])); print("dblclicked", a[1], a[2])
    elif cmd == "rclick":
        click(int(a[1]), int(a[2]), "right"); print("right clicked", a[1], a[2])
    elif cmd == "move":
        move(int(a[1]), int(a[2])); print("moved", a[1], a[2])
    elif cmd == "type":
        type_text(a[1]); print("typed:", a[1])
    elif cmd == "typekeys":
        type_keys(a[1]); print("typekeys:", a[1])
    elif cmd == "key":
        key(a[1]); print("pressed", a[1])
    elif cmd == "hotkey":
        hotkey(a[1]); print("hotkey", a[1])
    elif cmd == "paste":
        paste_text(a[1]); print("pasted:", a[1])
    elif cmd == "setfield":
        setfield(a[1], a[2], a[3]); print(f"setfield ({a[1]},{a[2]}) -> {a[3]}")
    elif cmd == "setfieldkeys":
        setfield_keys(a[1], a[2], a[3]); print(f"setfieldkeys ({a[1]},{a[2]}) -> {a[3]}")
    elif cmd == "setclear":
        setfield_clear(a[1], a[2], a[3]); print(f"setclear ({a[1]},{a[2]}) -> {a[3]}")
    elif cmd == "focus":
        focus(a[1])
    elif cmd == "minimize":
        minimize(a[1])
    elif cmd == "minimize_terminal":
        minimize_terminal()
    elif cmd == "ensure_focus":
        ensure_focus(a[1])
    elif cmd == "ensure_focus_proc":
        ensure_focus_proc(a[1])
    elif cmd == "is_foreground":
        print("foreground:", is_foreground(a[1]))
    elif cmd == "is_foreground_proc":
        print("foreground_proc:", is_foreground_proc(a[1]))
    elif cmd == "ime_off":
        ime_off()
    elif cmd == "typeu":
        type_unicode(a[1])
    elif cmd == "user_active":
        print("user_active:", user_active(float(a[1]) if len(a) > 1 else 1.5))
    elif cmd == "wait_user_idle":
        print("wait_user_idle:", wait_user_idle(float(a[1]) if len(a) > 1 else 8.0))
    elif cmd == "check_user_busy":
        print("check_user_busy:", check_user_busy())
