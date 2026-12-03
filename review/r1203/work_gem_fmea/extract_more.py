import fitz, re
from pathlib import Path

ds_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet")
out_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_fmea")

def clean(s):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)

# 1. C145537 MOSFET pages 1-6
doc = fitz.open(ds_dir / "C145537(MOSFET).pdf")
lines = []
for i, page in enumerate(doc, 1):
    lines.append(f"--- MOSFET p.{i} ---")
    lines.append(clean(page.get_text("text")))
(out_dir / "mosfet_all.txt").write_text("\n".join(lines), encoding="utf-8")

# 2. DRV8323R buck specs (p.18-19) and Smart Gate Drive deadtime (p.35-39)
doc = fitz.open(ds_dir / "drv8323r.pdf")
lines = []
for p in [18, 19, 36, 37, 38, 39]:
    lines.append(f"--- DRV p.{p} ---")
    lines.append(clean(doc[p-1].get_text("text")))
(out_dir / "drv_buck_sgd.txt").write_text("\n".join(lines), encoding="utf-8")

# 3. ISO1044 TXD DTO & Table 8-1
doc = fitz.open(ds_dir / "ISO1044(絶縁CANトランシーバ).pdf")
lines = []
for p in [11, 12, 19, 20]:
    lines.append(f"--- ISO1044 p.{p} ---")
    lines.append(clean(doc[p-1].get_text("text")))
(out_dir / "iso1044_extra.txt").write_text("\n".join(lines), encoding="utf-8")

print("Extracted.")
