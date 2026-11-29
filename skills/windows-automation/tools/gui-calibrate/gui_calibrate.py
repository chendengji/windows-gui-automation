#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gui_calibrate.py — 屏幕坐标标定工具（红点靶区 + 本地色掩码定位 + 仿射标定）

思路（与"每次截图肉眼推断"相对）：主动在已知屏幕坐标 (X,Y) 画一个纯红圆点
（点击穿透、置顶、不抢焦点的 layered 窗口），截图后用 numpy 色掩码求红色区域
质心，得到「屏幕坐标 -> 图像像素」的实测对应点；布一个网格点做仿射拟合，
输出 scale / offset / 残差。用途：

  1. 标定截图像素与屏幕点击坐标的映射——DPI 缩放、多显示器、窗口未最大化
     造成的静默偏移，一次量出来，不再靠"截图像素=屏幕坐标"的假设。
  2. 点击前 dry-run 带真值复核（click-check）：把红点放到打算点击的位置，
     截图看它是否落在目标正中，量出"如果现在点下去会点偏多少像素"。
  3. 把 OCR 给出的图像像素框中心映射成屏幕坐标用于点击（transform）。
  4. 主动靶定位按钮（locate）：本地 OCR（rapidocr）找目标文字 -> transform
     到屏幕坐标 -> 可选画红点复核，**直接输出屏幕坐标 JSON，LLM 无需看图片**。

坐标约定：
  - 屏幕坐标 = 虚拟桌面像素（原点 = GetSystemMetrics(SM_X/YVIRTUALSCREEN)，可为负），
    CreateWindowExW / SetCursorPos 同系。进程设为 DPI-aware（PER_MONITOR_AWARE_V2）。
  - 图像坐标 = PIL ImageGrab.grab(all_screens=True) 的像素，原点 = 虚拟桌面左上角。
  - 标定输出：screen = A @ image + b（仿射，A 为 2x2 矩阵）。残差越小越好。

复用 wmcp_reminder/flash_overlay 的 Win32 layered 窗口原语（点击穿透 + 置顶 +
不抢焦点）。注意 flash_overlay 未设 WDA_EXCLUDEFROMCAPTURE，所以红点会被截图
捕获——正是本工具需要的；control_overlay._Layer 设了排除，不可用。

依赖：numpy + pillow（缺省时自动经 `uv run --no-project --with ...` 重新执行）；
`locate` 额外需要 rapidocr_onnxruntime（按需附带）。
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
import time
from ctypes import wintypes

# ---------------------------------------------------------------------------
# 依赖守卫：缺 numpy/PIL 时经 uv 临时环境重跑（本机默认 python 无这两包）
# ---------------------------------------------------------------------------
_REEXEC = os.environ.get("GUI_CALIBRATE_UV", "")
try:
    import numpy as np
    from PIL import ImageGrab
except ImportError:
    if not _REEXEC:
        import subprocess

        os.environ["GUI_CALIBRATE_UV"] = "1"
        # 用 `python`（经 PATH 解析），让 uv 把临时环境的 site-packages 注入；
        # 传绝对解释器路径时 uv 不会注入 ephemeral 环境，导致再次 ImportError。
        # 仅 `locate`/`scan` 需要 OCR（rapidocr_onnxruntime），按需附加以不拖慢其他命令。
        extra = (["--with", "rapidocr_onnxruntime"]
                 if any(c in sys.argv for c in ("locate", "scan")) else [])
        proc = subprocess.run(
            ["uv", "run", "--no-project", "--with", "numpy", "--with", "pillow"]
            + extra
            + ["python", __file__]
            + sys.argv[1:],
        )
        sys.exit(proc.returncode)
    print("需要 numpy 与 pillow：uv run --no-project --with numpy --with pillow python gui_calibrate.py ...",
          file=sys.stderr)
    sys.exit(2)

# 复用 flash_overlay 原语（点击穿透 + 置顶 + 不抢焦点）
# 包重组后 wmcp_reminder 位于 ../screen-reminder/，须显式加入 sys.path（引用漂移修复）
_SR_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "screen-reminder")
if _SR_DIR not in sys.path:
    sys.path.insert(0, _SR_DIR)
from wmcp_reminder import flash_overlay as _fo  # noqa: E402

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------
_SM_XVIRTUALSCREEN = 76
_SM_YVIRTUALSCREEN = 77
_SM_CXVIRTUALSCREEN = 78
_SM_CYVIRTUALSCREEN = 79

# 红点几何（窗口半径含描边；红色核心半径较小）
DOT_CORE_R = 12          # 纯红圆盘半径（检测用）
DOT_OUTLINE = 3          # 黑色描边厚度（人眼对比用，不影响红色检测）
DOT_R = DOT_CORE_R + DOT_OUTLINE
DOT_SIZE = 2 * DOT_R

# 色掩码阈值（纯红 255,0,0；收紧以避开界面上的"红"）
RED_MIN = 200
G_MAX = 70
B_MAX = 70
MIN_BLOB_AREA = 40       # 红色连通域最小面积（滤噪声）
SETTLE_SECONDS = 0.18    # 置顶窗口合成到桌面所需时间
_SEARCH_MAX_DIST = 160   # 红点质心离期望位置的允许偏差（超出视为未找到）


def set_dpi_aware() -> None:
    """进程 DPI-aware：让 CreateWindowExW/截图用物理像素，标定才有意义。"""
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        ctypes.windll.shcore.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def get_virtual_screen() -> tuple[int, int, int, int]:
    """虚拟桌面 bbox = (origin_x, origin_y, width, height)。"""
    u = ctypes.windll.user32
    ox = u.GetSystemMetrics(_SM_XVIRTUALSCREEN)
    oy = u.GetSystemMetrics(_SM_YVIRTUALSCREEN)
    w = u.GetSystemMetrics(_SM_CXVIRTUALSCREEN)
    h = u.GetSystemMetrics(_SM_CYVIRTUALSCREEN)
    return ox, oy, w, h


# ---------------------------------------------------------------------------
# 红点窗口（自绘 premultiplied BGRA，不依赖 PIL 画图）
# ---------------------------------------------------------------------------
def _marker_bgra(size: int, core_r: int, outline: int) -> bytes:
    """生成纯红圆盘 + 黑描边的 premultiplied BGRA（top-down）。"""
    center = size / 2.0
    buf = bytearray(size * size * 4)
    for yy in range(size):
        for xx in range(size):
            d = ((xx + 0.5 - center) ** 2 + (yy + 0.5 - center) ** 2) ** 0.5
            i = (yy * size + xx) * 4
            if d <= core_r - 0.5:
                a = 255
            elif d <= core_r + 0.5:
                a = int(255 * (core_r + 0.5 - d))
            else:
                # 描边：黑色半透明环，提供红底对比
                if d <= core_r + outline:
                    a = 200
                    # BGRA 黑（描边）
                    buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = 0, 0, 0, a
                continue
            # 纯红 (255,0,0) premultiplied：B=0,G=0,R=alpha,A=alpha
            buf[i], buf[i + 1], buf[i + 2], buf[i + 3] = 0, 0, a, a
    return bytes(buf)


class Marker:
    """一个置顶穿透的纯红圆点窗口，圆心在屏幕坐标 (x, y)。"""

    def __init__(self, x: int, y: int) -> None:
        self.hwnd, self.instance = _fo._create_layered_window(
            f"GuiCalibrateDot_{id(self):x}", x - DOT_R, y - DOT_R, DOT_SIZE, DOT_SIZE
        )
        try:
            _fo._push_bitmap(
                self.hwnd,
                x - DOT_R,
                y - DOT_R,
                DOT_SIZE,
                DOT_SIZE,
                _marker_bgra(DOT_SIZE, DOT_CORE_R, DOT_OUTLINE),
            )
            ctypes.windll.user32.ShowWindow(self.hwnd, _fo._SW_SHOWNA)
            ctypes.windll.user32.SetWindowPos(
                self.hwnd,
                _fo._HWND_TOPMOST,
                0, 0, 0, 0,
                _fo._SWP_NOSIZE | _fo._SWP_NOMOVE | _fo._SWP_NOACTIVATE | _fo._SWP_SHOWWINDOW,
            )
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self.hwnd:
            ctypes.windll.user32.DestroyWindow(self.hwnd)
            ctypes.windll.user32.UnregisterClassW(
                f"GuiCalibrateDot_{id(self):x}", self.instance
            )
            self.hwnd = None


# ---------------------------------------------------------------------------
# 截图 + 红色质心定位
# ---------------------------------------------------------------------------
def capture() -> np.ndarray:
    """截取整个虚拟桌面，返回 HxWx(3|4) numpy 数组（物理像素）。"""
    img = ImageGrab.grab(all_screens=True)
    return np.asarray(img)


def _red_mask(arr: np.ndarray) -> np.ndarray:
    r = arr[..., 0].astype(np.int16)
    g = arr[..., 1].astype(np.int16)
    b = arr[..., 2].astype(np.int16)
    return (r >= RED_MIN) & (g <= G_MAX) & (b <= B_MAX)


def _label_blobs(mask: np.ndarray) -> list[tuple[float, float, int]]:
    """8 连通域标记，返回 [(cx, cy, area), ...]（面积降序）。"""
    h, w = mask.shape
    visited = np.zeros((h, w), dtype=bool)
    blobs: list[tuple[float, float, int]] = []
    ys, xs = np.nonzero(mask)
    for y0, x0 in zip(ys, xs):
        if visited[y0, x0]:
            continue
        stack = [(y0, x0)]
        visited[y0, x0] = True
        count = 0
        sum_y = 0.0
        sum_x = 0.0
        while stack:
            cy, cx = stack.pop()
            count += 1
            sum_y += cy
            sum_x += cx
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if dy == 0 and dx == 0:
                        continue
                    ny, nx = cy + dy, cx + dx
                    if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not visited[ny, nx]:
                        visited[ny, nx] = True
                        stack.append((ny, nx))
        if count >= MIN_BLOB_AREA:
            blobs.append((sum_x / count, sum_y / count, count))
    blobs.sort(key=lambda b: b[2], reverse=True)
    return blobs


def find_marker_at(
    arr: np.ndarray, expected: tuple[float, float], max_dist: int = _SEARCH_MAX_DIST
) -> tuple[float, float, int, float] | None:
    """在 *expected* 附近找红点质心。

    返回 (cx, cy, area, dist) 或 None。优先取面积最大的、质心落在 max_dist
    内的红色连通域（滤掉界面上恰好存在的红色元素）。
    """
    mask = _red_mask(arr)
    blobs = _label_blobs(mask)
    best: tuple[float, float, int, float] | None = None
    for cx, cy, area in blobs:
        d = ((cx - expected[0]) ** 2 + (cy - expected[1]) ** 2) ** 0.5
        if d <= max_dist and (best is None or area > best[2]):
            best = (cx, cy, area, d)
    return best


# ---------------------------------------------------------------------------
# 仿射拟合：screen = A @ image + b
# ---------------------------------------------------------------------------
def fit_affine(pts: list[tuple[float, float, float, float]]):
    """pts = [(image_u, image_v, screen_x, screen_y), ...] -> (A, b, residuals)."""
    U = np.array([[u, v, 1.0] for u, v, _, _ in pts], dtype=float)
    X = np.array([sx for _, _, sx, _ in pts], dtype=float)
    Y = np.array([sy for _, _, _, sy in pts], dtype=float)
    ax, *_ = np.linalg.lstsq(U, X, rcond=None)
    ay, *_ = np.linalg.lstsq(U, Y, rcond=None)
    A = np.array([[ax[0], ax[1]], [ay[0], ay[1]]])
    b = np.array([ax[2], ay[2]])
    resid = []
    for u, v, sx, sy in pts:
        est = A @ np.array([u, v]) + b
        resid.append(float(np.hypot(est[0] - sx, est[1] - sy)))
    return A, b, resid


def apply_affine(A: np.ndarray, b: np.ndarray, u: float, v: float) -> tuple[float, float]:
    p = A @ np.array([u, v]) + b
    return float(p[0]), float(p[1])


# ---------------------------------------------------------------------------
# 子命令实现
# ---------------------------------------------------------------------------
def _load_transform(path: str | None, origin: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    if path:
        data = json.load(open(path, encoding="utf-8"))
        A = np.array(data["A"])
        b = np.array(data["b"])
        return A, b
    # 默认：假设截图像素=屏幕坐标（仅原点平移）
    return np.eye(2), np.array([float(origin[0]), float(origin[1])])


def emit(result, json_out=None):
    """输出结果。--json-out 时写 UTF-8 JSON 文件（供 read 工具读取，免码页乱码），
    stdout 只打印 ASCII 指针；否则打印完整 JSON 到 stdout。
    """
    text = json.dumps(result, ensure_ascii=False)
    if json_out:
        with open(json_out, "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
        print(f"OK -> {json_out}")
    else:
        print(text)


def cmd_probe(args) -> int:
    """单点实测：在屏幕 (X,Y) 画红点，截图定位，报告实测/期望/偏差。"""
    set_dpi_aware()
    ox, oy, w, h = get_virtual_screen()
    marker = Marker(args.x, args.y)
    try:
        time.sleep(SETTLE_SECONDS)
        arr = capture()
        if args.png:
            from PIL import Image

            Image.fromarray(arr).save(args.png)
        expected = (args.x - ox, args.y - oy)
        found = find_marker_at(arr, expected)
    finally:
        marker.close()
    if found is None:
        emit({"ok": False, "reason": "red_marker_not_found",
                          "expected_image": [round(expected[0], 1), round(expected[1], 1)],
                          "screen": [args.x, args.y]}, args.json_out)
        return 1
    cx, cy, area, dist = found
    dx, dy = cx - expected[0], cy - expected[1]
    emit({
        "ok": True,
        "screen": [args.x, args.y],
        "image": [round(cx, 2), round(cy, 2)],
        "expected_image": [round(expected[0], 1), round(expected[1], 1)],
        "delta_image": [round(dx, 2), round(dy, 2)],   # 图像坐标里的偏差
        "delta_screen": [round(dx, 2), round(dy, 2)],  # 默认 1:1，等同图像偏差
        "area": area, "dist": round(dist, 2),
        "origin": [ox, oy], "virtual_size": [w, h],
    }, args.json_out)
    return 0


def cmd_calibrate(args) -> int:
    """网格标定：布 CxR 个红点，一次截图全部定位，仿射拟合 + 残差报告。"""
    set_dpi_aware()
    ox, oy, w, h = get_virtual_screen()
    cols = args.cols
    rows = args.rows
    m = args.margin
    pts_screen = []
    for r in range(rows):
        for c in range(cols):
            fx = m + (1 - 2 * m) * (c / max(cols - 1, 1))
            fy = m + (1 - 2 * m) * (r / max(rows - 1, 1))
            pts_screen.append((int(ox + fx * w), int(oy + fy * h)))
    markers = [Marker(x, y) for x, y in pts_screen]
    try:
        time.sleep(SETTLE_SECONDS)
        arr = capture()
        if args.png:
            from PIL import Image

            Image.fromarray(arr).save(args.png)
        correspondences = []
        misses = []
        for (sx, sy) in pts_screen:
            expected = (sx - ox, sy - oy)
            found = find_marker_at(arr, expected, max_dist=_SEARCH_MAX_DIST)
            if found is None:
                misses.append([sx, sy])
                continue
            cx, cy, area, dist = found
            correspondences.append((cx, cy, float(sx), float(sy)))
    finally:
        for mk in markers:
            mk.close()
    if len(correspondences) < 4:
        emit({"ok": False, "reason": "too_few_points",
                          "found": len(correspondences), "misses": misses},
                         args.json_out)
        return 1
    A, b, resid = fit_affine(correspondences)
    sx_ = float(np.hypot(A[0, 0], A[0, 1]))
    sy_ = float(np.hypot(A[1, 0], A[1, 1]))
    rot = float(np.degrees(np.arctan2(A[1, 0], A[0, 0])))
    result = {
        "ok": True,
        "n": len(correspondences),
        "origin": [ox, oy],
        "virtual_size": [w, h],
        "A": A.tolist(), "b": b.tolist(),
        "scale": [round(sx_, 4), round(sy_, 4)],
        "rotation_deg": round(rot, 3),
        "residual_max_px": round(max(resid), 3),
        "residual_mean_px": round(sum(resid) / len(resid), 3),
        "misses": misses,
        "points": [[round(u, 2), round(v, 2), round(sx, 1), round(sy, 1), round(r_, 3)]
                   for (u, v, sx, sy), r_ in zip(correspondences, resid)],
    }
    if args.out:
        json.dump(result, open(args.out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"已保存变换 -> {args.out}", file=sys.stderr)
    emit(result, args.json_out)
    return 0


def cmd_transform(args) -> int:
    """把图像像素坐标映射成屏幕坐标（用标定结果；缺省按 1:1+原点）。"""
    set_dpi_aware()
    ox, oy, w, h = get_virtual_screen()
    A, b = _load_transform(args.load, (ox, oy))
    sx, sy = apply_affine(A, b, args.u, args.v)
    emit({"ok": True, "image": [args.u, args.v],
                      "screen": [round(sx, 2), round(sy, 2)],
                      "A": A.tolist(), "b": b.tolist()}, args.json_out)
    return 0


def cmd_click_check(args) -> int:
    """dry-run 带真值复核：红点放屏幕 (X,Y)，截图定位回投屏幕坐标，报点击误差。"""
    set_dpi_aware()
    ox, oy, w, h = get_virtual_screen()
    A, b = _load_transform(args.load, (ox, oy))
    marker = Marker(args.x, args.y)
    try:
        time.sleep(SETTLE_SECONDS)
        arr = capture()
        if args.png:
            from PIL import Image

            Image.fromarray(arr).save(args.png)
        expected = (args.x - ox, args.y - oy)
        found = find_marker_at(arr, expected)
    finally:
        marker.close()
    if found is None:
        emit({"ok": False, "reason": "red_marker_not_found",
                          "target_screen": [args.x, args.y]}, args.json_out)
        return 1
    cx, cy, area, dist = found
    back_sx, back_sy = apply_affine(A, b, cx, cy)
    err_x, err_y = back_sx - args.x, back_sy - args.y
    err = float(np.hypot(err_x, err_y))
    verdict = "PASS" if err <= (args.tol or 2.0) else "FAIL"
    emit({
        "ok": True, "verdict": verdict,
        "target_screen": [args.x, args.y],
        "measured_screen": [round(back_sx, 2), round(back_sy, 2)],
        "click_error_px": [round(err_x, 2), round(err_y, 2)],
        "click_error_norm": round(err, 2),
        "tolerance_px": args.tol,
        "image": [round(cx, 2), round(cy, 2)], "area": area,
    }, args.json_out)
    return 0 if verdict == "PASS" else 1


def cmd_draw(args) -> int:
    """仅显示红点（人眼/复核用），默认 3 秒后自动消失。"""
    set_dpi_aware()
    marker = Marker(args.x, args.y)
    try:
        time.sleep(args.hold)
    finally:
        marker.close()
    emit({"ok": True, "screen": [args.x, args.y], "held": args.hold},
                     args.json_out)
    return 0


def _norm_text(s) -> str:
    return "".join(str(s).split()).lower()


def cmd_locate(args) -> int:
    """主动靶定位按钮：本地 OCR 找目标文字 -> transform 到屏幕坐标 -> 红点复核。

    输出结构化 JSON（LLM 直接可用，无需看图片）：每个命中给出
    text / score / image_center / screen_center / box。--verify 时对首选命中
    再画红点复核一次，报回投误差（click-error），把"人眼复核"变成数值判据。
    """
    set_dpi_aware()
    ox, oy, w, h = get_virtual_screen()
    A, b = _load_transform(args.load, (ox, oy))
    arr = capture()
    region_origin = (0, 0)
    sub = arr
    if args.region:
        rx, ry, rw, rh = args.region
        rx, ry, rw, rh = int(rx), int(ry), int(rw), int(rh)
        sub = arr[ry : ry + rh, rx : rx + rw]
        region_origin = (rx, ry)
    if args.png:
        from PIL import Image

        Image.fromarray(arr).save(args.png)

    try:
        from rapidocr_onnxruntime import RapidOCR

        ocr = RapidOCR()
        result, _ = ocr(sub)
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "reason": f"ocr_failed: {exc}"},
                         args.json_out)
        return 1

    target = _norm_text(args.target)
    matches = []
    for line in result or []:
        box, text, score = line[0], line[1], float(line[2])
        t = _norm_text(text)
        if not (target in t or t in target):
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        cu = sum(xs) / 4 + region_origin[0]
        cv = sum(ys) / 4 + region_origin[1]
        sx, sy = apply_affine(A, b, cu, cv)
        matches.append({
            "text": str(text), "score": score, "exact": bool(t == target),
            "image_center": [round(cu, 1), round(cv, 1)],
            "screen_center": [round(sx, 1), round(sy, 1)],
            "box": [[round(px, 0), round(py, 0)] for px, py in box],
        })
    matches.sort(key=lambda m: (not m["exact"], -m["score"]))
    matches = matches[: args.topk]

    verify = None
    if args.verify and matches:
        sx, sy = matches[0]["screen_center"]
        marker = Marker(int(round(sx)), int(round(sy)))
        try:
            time.sleep(SETTLE_SECONDS)
            arr2 = capture()
            expected = (int(round(sx)) - ox, int(round(sy)) - oy)
            found = find_marker_at(arr2, expected)
            if found:
                cx, cy, area, dist = found
                bsx, bsy = apply_affine(A, b, cx, cy)
                ex, ey = bsx - sx, bsy - sy
                verify = {
                    "click_error_px": [round(ex, 2), round(ey, 2)],
                    "click_error_norm": round(float(np.hypot(ex, ey)), 2),
                    "verdict": "PASS" if np.hypot(ex, ey) <= args.tol else "FAIL",
                    "tolerance_px": args.tol,
                }
            else:
                verify = {"verdict": "NOT_FOUND", "reason": "red_marker_not_found"}
        finally:
            marker.close()

    emit({
        "ok": True,
        "target": args.target,
        "count": len(matches),
        "matches": matches,
        "chosen": matches[0] if matches else None,
        "verify": verify,
        "origin": [ox, oy],
        "virtual_size": [w, h],
    }, args.json_out)
    return 0 if matches else 1


def cmd_scan(args) -> int:
    """发现原语：OCR 整个屏幕/区域，列出所有文字 + 图像/屏幕坐标。

    这是"减少 LLM 看图"的第一步——LLM 直接读结构化清单，不截屏肉眼判断。
    """
    set_dpi_aware()
    ox, oy, w, h = get_virtual_screen()
    A, b = _load_transform(args.load, (ox, oy))
    arr = capture()
    region_origin = (0, 0)
    sub = arr
    if args.region:
        rx, ry, rw, rh = args.region
        rx, ry, rw, rh = int(rx), int(ry), int(rw), int(rh)
        sub = arr[ry : ry + rh, rx : rx + rw]
        region_origin = (rx, ry)
    if args.png:
        from PIL import Image

        Image.fromarray(arr).save(args.png)
    try:
        from rapidocr_onnxruntime import RapidOCR

        ocr = RapidOCR()
        result, _ = ocr(sub)
    except Exception as exc:  # noqa: BLE001
        emit({"ok": False, "reason": f"ocr_failed: {exc}"},
                         args.json_out)
        return 1
    lines = []
    for line in result or []:
        box, text, score = line[0], line[1], float(line[2])
        if score < args.min_score:
            continue
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        cu = sum(xs) / 4 + region_origin[0]
        cv = sum(ys) / 4 + region_origin[1]
        sx, sy = apply_affine(A, b, cu, cv)
        lines.append({
            "text": str(text), "score": round(score, 3),
            "image_center": [round(cu, 1), round(cv, 1)],
            "screen_center": [round(sx, 1), round(sy, 1)],
            "box": [[round(px, 0), round(py, 0)] for px, py in box],
        })
    lines.sort(key=lambda m: -m["score"])
    emit({"ok": True, "count": len(lines), "lines": lines,
                      "origin": [ox, oy], "virtual_size": [w, h]}, args.json_out)
    return 0


def main() -> int:
    p = argparse.ArgumentParser(
        description="屏幕坐标标定：红点靶区 + 色掩码定位 + 仿射拟合",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  gui_calibrate.py probe 800 600                 # 单点实测（画红点+截图+定位）\n"
            "  gui_calibrate.py calibrate --cols 3 --rows 3   # 网格标定，输出仿射+残差\n"
            "  gui_calibrate.py calibrate --cols 3 --rows 3 --out tf.json\n"
            "  gui_calibrate.py transform 800 600 --load tf.json   # 图像像素->屏幕坐标\n"
            "  gui_calibrate.py click-check 800 600 --load tf.json # 点击位置 dry-run 复核\n"
            "  gui_calibrate.py locate 保存 --verify --load tf.json # 主动靶定位按钮\n"
            "  gui_calibrate.py draw 800 600 --hold 5              # 仅显示红点 5 秒\n"
        ),
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    # 公共参数：所有子命令都接受 --json-out（写 UTF-8 JSON 文件，免码页乱码）
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json-out",
                        help="把结果 JSON 写到该文件（UTF-8，供 read 工具读取，免码页乱码）")

    def add_xy(sp):
        sp.add_argument("x", type=int)
        sp.add_argument("y", type=int)
        return sp

    sp = sub.add_parser("probe", parents=[common], help="单点实测：画红点->截图->定位质心")
    add_xy(sp)
    sp.add_argument("--png", help="同时保存截图到该文件")
    sp.set_defaults(func=cmd_probe)

    sp = sub.add_parser("calibrate", parents=[common], help="网格标定：多点仿射拟合+残差")
    sp.add_argument("--cols", type=int, default=3)
    sp.add_argument("--rows", type=int, default=3)
    sp.add_argument("--margin", type=float, default=0.10, help="边距比例(0-0.5)")
    sp.add_argument("--out", help="保存变换 JSON 文件")
    sp.add_argument("--png", help="同时保存带红点的截图")
    sp.set_defaults(func=cmd_calibrate)

    sp = sub.add_parser("transform", parents=[common], help="图像像素坐标 -> 屏幕坐标")
    sp.add_argument("u", type=float, help="图像 x（OCR 质心，可为小数）")
    sp.add_argument("v", type=float, help="图像 y")
    sp.add_argument("--load", help="标定输出的 JSON 文件（缺省=1:1+原点）")
    sp.set_defaults(func=cmd_transform)

    sp = sub.add_parser("click-check", parents=[common], help="点击位置 dry-run 带真值复核")
    add_xy(sp)
    sp.add_argument("--load", help="标定输出的 JSON 文件")
    sp.add_argument("--tol", type=float, default=2.0, help="通过阈值(px)")
    sp.add_argument("--png", help="同时保存截图")
    sp.set_defaults(func=cmd_click_check)

    sp = sub.add_parser("draw", parents=[common], help="仅显示红点若干秒")
    add_xy(sp)
    sp.add_argument("--hold", type=float, default=3.0)
    sp.set_defaults(func=cmd_draw)

    sp = sub.add_parser("locate", parents=[common], help="主动靶定位按钮：OCR找文字->transform->红点复核")
    sp.add_argument("target", help="目标按钮文字，如 保存 / OK / 确定")
    sp.add_argument("--load", help="标定输出的 JSON 文件（缺省=1:1+原点）")
    sp.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"),
                    help="只 OCR 该屏幕区域(px)，更快")
    sp.add_argument("--topk", type=int, default=5, help="最多返回命中文框数")
    sp.add_argument("--verify", action="store_true", help="对首选命中画红点复核回投误差")
    sp.add_argument("--tol", type=float, default=3.0, help="复核通过阈值(px)")
    sp.add_argument("--png", help="同时保存截图")
    sp.set_defaults(func=cmd_locate)

    sp = sub.add_parser("scan", parents=[common], help="发现原语：OCR 全屏/区域列出所有文字+坐标")
    sp.add_argument("--load", help="标定输出的 JSON 文件（缺省=1:1+原点）")
    sp.add_argument("--region", nargs=4, type=int, metavar=("X", "Y", "W", "H"),
                    help="只 OCR 该屏幕区域(px)")
    sp.add_argument("--min-score", type=float, default=0.5, help="最低置信度")
    sp.add_argument("--png", help="同时保存截图")
    sp.set_defaults(func=cmd_scan)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
