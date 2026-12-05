# -*- coding: utf-8 -*-
"""
截图辅助。过程记录图存 D:\DS5_DATA_SendWave\<试样名>\, 临时检查图存技能目录 shots\check\, 自动编号。
子文件夹约定:
  check        —— 检查/临时截图(验证状态用, 不保留) -> 技能目录 shots\check\
  <试样名>      —— 该试样的过程记录截图, 如 S0-1 / S0-2 / S100-1 ... -> D:\DS5_DATA_SendWave\<试样名>\
用法:
  python shot.py <标签> [子文件夹] [坐标json]
  例如: python shot.py state_after_fill            # -> shots/check/(临时)
        python shot.py state_after_fill S0-1       # -> D:\DS5_DATA_SendWave\S0-1\(过程记录)
        python shot.py state_after_fill S0-1 coords/settings_dialog.json
默认子文件夹 = check；文件名: NN_标签_HHMMSS.png（按子文件夹内编号）

【截图预算】读图每次对话限 50 张, 不可浪费。只在关键节点截图:
  1. CP5 参数填完(由 fill_settings.py 自动截 1 张校验图);
  2. CP7 另存为已填名后截 1 张;
  3. 异常/弹窗诊断时(按需)。
一个页面只在参数全部设好后截 1 张作为过程记录, 不要逐字段/频繁截图。
"""
import sys, os, json, glob, time
from PIL import ImageGrab, ImageDraw

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# 过程记录图根目录(D:\DS5_DATA_SendWave\PICTURE, 统一存放避免与 .par 同名文件夹冲突), 临时图仍在技能目录 shots\check\
SENDWAVE_ROOT = "D:\\DS5_DATA_SendWave"
PICTURE_DIR = os.path.join(SENDWAVE_ROOT, "PICTURE")

label = sys.argv[1] if len(sys.argv) > 1 else "shot"
sub = sys.argv[2] if len(sys.argv) > 2 else "check"
coords = sys.argv[3] if len(sys.argv) > 3 else None

# 允许 "S0-1 check" 这种写法: 若第二个参数是 check 且第三个是目录名, 自动交换
if sub == "check" and coords and os.path.isdir(os.path.join(SKILL_DIR, "shots", coords)):
    sub, coords = coords, None

# 过程记录(试样名) -> D:\DS5_DATA_SendWave\PICTURE(统一, 文件名带试样名前缀); 临时(check) -> 技能 shots\check\
if sub == "check":
    BASE = os.path.join(SKILL_DIR, "shots", "check")
else:
    BASE = PICTURE_DIR
os.makedirs(BASE, exist_ok=True)

# 子文件夹内自动编号
seq = 1
for f in glob.glob(os.path.join(BASE, "*.png")):
    try:
        n = int(os.path.basename(f).split("_")[0])
        seq = max(seq, n + 1)
    except Exception:
        pass

stamp = time.strftime("%H%M%S")
tag = "" if sub == "check" else f"{sub}_"
out = os.path.join(BASE, f"{seq:03d}_{tag}{label}_{stamp}.png")

img = ImageGrab.grab().convert("RGB")
if coords and os.path.exists(coords):
    pts = json.load(open(coords, encoding="utf-8"))
    d = ImageDraw.Draw(img)
    for i, (x, y) in enumerate(pts, 1):
        d.ellipse([x - 10, y - 10, x + 10, y + 10], outline="red", width=2)
        d.text((x + 12, y - 12), str(i), fill="red")

img.save(out)
print("saved", out, img.size)
