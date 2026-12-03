import fitz, re
from pathlib import Path

ds_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet")
out_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_fmea")

def clean(s):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)

doc = fitz.open(ds_dir / "drv8323r.pdf")
lines = []
for p in [12, 13, 18, 19, 30, 31, 41, 42, 43, 44]:
    lines.append(f"\n--- DRV8323R PAGE {p} ---")
    lines.append(clean(doc[p-1].get_text("text")))
(out_dir / "drv_pages.txt").write_text("\n".join(lines), encoding="utf-8")

# Also search drv8323r for "6x PWM" section and "Buck" protection section
for i, page in enumerate(doc, 1):
    t = clean(page.get_text("text"))
    for kw in ["Table 8-3.", "Table 8-4.", "Table 8-5.", "8.3.1.1", "8.3.2.1", "8.3.5", "8.3.6", "Buck Regulator"]:
        if kw in t:
            print(f"DRV p.{i}: {kw}")
