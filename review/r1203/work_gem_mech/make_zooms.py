from PIL import Image
import os

work = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_mech"
img = Image.open(os.path.join(work, "crop_F.Cu.png"))
W, H = img.size
# Board is roughly 92x73mm mapped onto WxH
def mm2px(x, y):
    return (int(x / 92.0 * W), int(y / 73.0 * H))

# 1. CAN / J8 / U10 / JP1-4 / Silk area: x=0..38, y=0..42
x0, y0 = mm2px(0, 0)
x1, y1 = mm2px(38, 42)
img.crop((x0, y0, x1, y1)).save(os.path.join(work, "zoom_can.png"))

# 2. DRV / R44-R49 / D7-D9 / TP10-20 area: x=26..72, y=15..42
x0, y0 = mm2px(26, 15)
x1, y1 = mm2px(72, 42)
img.crop((x0, y0, x1, y1)).save(os.path.join(work, "zoom_drv.png"))

# 3. Bottom power / J1 / Q7 / J2-J4 / TH1-3 area: x=0..70, y=44..73
x0, y0 = mm2px(0, 44)
x1, y1 = mm2px(70, 73)
img.crop((x0, y0, x1, y1)).save(os.path.join(work, "zoom_pwr.png"))

print("Saved 3 zoom images")
