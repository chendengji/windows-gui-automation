# -*- coding: utf-8 -*-
"""AE_DS5 回放宏关键检查点 — 宏 run 分段后主动检查, 对了才继续(防止带错参数继续工作)。

检查点(宏 105 步分段):
  settings — 设置页15参数(Win32读输入框值)+滤波通道/零相位勾选(像素) — 宏步骤93后, 设置页开着
  filename — 另存为文件名框=试样名 — 宏步骤100后(另存为弹窗开着)
  replay   — OCR读工作时间确认回放已启动 — 宏步骤105后

用法:
  python verify_checkpoint.py settings           # 检查设置页参数+勾选(需设置页开)
  python verify_checkpoint.py filename <试样名>  # 检查另存为文件名框
  python verify_checkpoint.py replay             # OCR读工作时间确认回放
"""
import sys, os, json, re, ctypes, ctypes.wintypes, time

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS = r"C:\Users\hello\.agents\skills\windows-automation\tools"
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import win_input as wi
from ds5_win import find_ds5_window

user32 = ctypes.windll.user32
MACRO = os.path.join(_HERE, "回放.json")
# 预期填参值(键=宏填参 label, 值=key_type 文本)
EXPECTED = {
    "CH1": "50", "CH2": "50", "CH3": "50", "CH4": "50",
    "CH5": "50", "CH6": "50", "CH7": "50", "CH8": "50",
    "最小峰值": "63", "PDT": "150", "HDT": "150", "HLT": "300",
    "下限频率": "20000", "上限频率": "400000", "滤波门限": "33",
}
# 勾选检查(像素): 滤波通道CH01-08 + 零相位 — 宏 ensure_check 相对坐标(2026-11-29 校准: x=1110 框中心, 行距13)
# ⚠️设置页左右列勿混淆: 左侧=门限通道(阈值), 右侧=滤波通道(带通); 本检查只读【右侧】滤波通道CH01-08+零相位。
CHECK_COORDS = [
    ("CH01", 1110, 586), ("CH02", 1110, 599), ("CH03", 1110, 612), ("CH04", 1110, 625),
    ("CH05", 1110, 638), ("CH06", 1110, 651), ("CH07", 1110, 664), ("CH08", 1110, 677),
    ("零相位", 1118, 485),
]


def _dialog(title_kw):
    """找标题含 title_kw 的弹窗(排除主窗)。"""
    main = find_ds5_window()
    pids = set(wi._get_pid_by_process_name("AE_DS5"))
    out = []
    WND = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @WND
    def cb(hwnd, lp):
        if wi._get_window_pid(hwnd) in pids and user32.IsWindowVisible(hwnd) and hwnd != main:
            t = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(hwnd, t, 128)
            if title_kw in t.value:
                out.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return out[0] if out else None


def _edit_values(hwnd):
    """枚举 hwnd 的 Edit 子窗, 返回 [(绝对x, 绝对y, 文本)]。"""
    vals = []
    CHILD = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @CHILD
    def cb(ch, lp):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(ch, cls, 64)
        if cls.value in ("Edit", "TEdit", "TRichEdit"):
            txt = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(ch, txt, 128)
            r = ctypes.wintypes.RECT()
            user32.GetWindowRect(ch, ctypes.byref(r))
            if txt.value.strip():
                vals.append(((r.left + r.right) // 2, (r.top + r.bottom) // 2, txt.value.strip()))
        return True

    user32.EnumChildWindows(hwnd, cb, 0)
    return vals


def _fill_plan():
    """读宏 JSON 填参步骤: 返回 [(x_rel, y_rel, 预期值, label)]。"""
    d = json.load(open(MACRO, encoding="utf-8"))
    plan = []
    cur = None
    for s in d["steps"]:
        if s.get("type") == "x_click" and s.get("x_rel") is not None:
            cur = (s["x_rel"], s["y_rel"], (s.get("label") or ""))
        elif s.get("type") == "key_type" and s.get("text") and cur:
            plan.append((cur[0], cur[1], s["text"], cur[2]))
    return plan


def _ocr_bbox(bbox):
    """裁剪截图(bbox) → OCR 读文本(winrt ocr_region, 放大2x)。
    用户建议: 只OCR目标区域, 避免其他数据混入。"""
    import asyncio, io
    from PIL import ImageGrab
    img = ImageGrab.grab(bbox=bbox).convert("RGB")
    img = img.resize((img.width * 2, img.height * 2))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    from ocr_progress import ocr_region
    return asyncio.run(ocr_region(buf.getvalue()))


def verify_settings():
    """检查设置页15参数(截图OCR裁剪目标框)+滤波通道/零相位勾选(像素)。需设置页开着。"""
    dlg = _dialog("回放设置")
    if not dlg:
        return {"ok": False, "errors": ["未找到回放设置对话框(需宏 run 到步骤93后设置页开)"]}
    from PIL import ImageGrab
    main = find_ds5_window()
    r = ctypes.wintypes.RECT()
    user32.GetWindowRect(main, ctypes.byref(r))
    ox, oy = r.left, r.top
    plan = _fill_plan()
    errors = []
    checked = 0
    # 逐个参数框裁剪OCR读值(用户建议: 只OCR目标区域)
    for x_rel, y_rel, exp, label in plan:
        if not exp or exp in ("${sample}",):
            continue
        ax, ay = ox + x_rel, oy + y_rel
        bbox = (ax - 45, ay - 12, ax + 45, ay + 12)
        try:
            txt = _ocr_bbox(bbox)
        except Exception as e:
            errors.append(f"{label or '参数'}: OCR失败:{e}")
            continue
        got = "".join(ch for ch in txt if ch.isdigit())
        # OCR 常把字段左侧通道标签数字拼进(如 'H01 50'→'0150'), 取末位数字组; 若全数字串以期望结尾也认
        groups = re.findall(r"\d+", txt)
        got_last = groups[-1] if groups else ""
        if got != exp:
            if got_last == exp or got.endswith(exp):
                got = exp
        checked += 1
        if got != exp:
            errors.append(f"{label or '参数'}: 期望={exp} 实际OCR={got!r}(原始{txt!r})")
    # 勾选检查(像素)
    chk_errs = []
    for name, x_rel, y_rel in CHECK_COORDS:
        ax, ay = ox + x_rel, oy + y_rel
        try:
            from PIL import ImageGrab as _ig
            img = _ig.grab(bbox=(ax - 2, ay - 2, ax + 3, ay + 3)).convert("RGB")
            data = list(img.getdata())
            lum = sum(sum(p) for p in data) // len(data)
            if lum >= 690:
                chk_errs.append(f"{name}未勾选(lum={lum})")
        except Exception as e:
            chk_errs.append(f"{name}读取像素失败:{e}")
    ok = (not errors) and (not chk_errs)
    return {"ok": ok, "checked": checked, "errors": errors, "check_errors": chk_errs,
            "note": "参数(截图OCR裁剪)+勾选(像素)检查"}


def verify_filename(sample):
    """检查另存为文件名框=试样名。用精确坐标(用户量)OCR读文件名框区域, 不依赖弹窗枚举(某些弹窗枚举不到)。
    文件名框坐标由宏步骤96(x_rel,y_rel)提供。需另存为弹窗开着。"""
    d = json.load(open(MACRO, encoding="utf-8"))
    # 找宏里点文件名框的 x_click 步骤
    fx, fy = 680, 654
    for s in d["steps"]:
        if s.get("type") == "x_click" and s.get("label") == "点文件名框":
            fx, fy = s.get("x_rel", fx), s.get("y_rel", fy)
            break
    main = find_ds5_window()
    r = ctypes.wintypes.RECT()
    user32.GetWindowRect(main, ctypes.byref(r))
    ax, ay = r.left + fx, r.top + fy
    bbox = (ax - 60, ay - 14, ax + 120, ay + 14)
    try:
        txt = _ocr_bbox(bbox)
    except Exception as e:
        return {"ok": False, "errors": [f"文件名框OCR失败:{e}"]}
    got = txt.replace(" ", "").replace("\n", "").strip()
    ok = (got == sample) or (got.endswith(sample + ".par")) or (sample in got)
    return {"ok": ok, "filename": got, "expect": sample,
            "errors": [] if ok else [f"文件名={got!r} != {sample!r}"]}


def verify_replay():
    """OCR 读工作时间确认回放已启动。"""
    import subprocess
    here = _HERE
    cmd = ["uv", "run", "--with", "pillow",
           "--with", "winrt-runtime", "--with", "winrt-Windows.Foundation",
           "--with", "winrt-Windows.Globalization", "--with", "winrt-Windows.Media.Ocr",
           "--with", "winrt-Windows.Graphics.Imaging", "--with", "winrt-Windows.Storage.Streams",
           "python", os.path.join(here, "ocr_progress.py"), "--worktime"]
    out = subprocess.run(cmd, capture_output=True, text=True, cwd=here).stdout
    wt = ""
    for line in out.splitlines():
        if "worktime=" in line:
            wt = line.split("worktime=", 1)[-1].strip()
    ok = bool(wt) and wt not in ("?", "0", "0.0")
    return {"ok": ok, "worktime": wt, "errors": [] if ok else ["OCR 未读到工作时间(回放未启动?)"]}


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "settings"
    if cmd == "settings":
        res = verify_settings()
    elif cmd == "filename":
        res = verify_filename(a[1] if len(a) > 1 else "")
    elif cmd == "replay":
        res = verify_replay()
    else:
        print("usage: verify_checkpoint.py <settings|filename <试样名>|replay>")
        sys.exit(1)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    sys.exit(0 if res.get("ok") else 2)
