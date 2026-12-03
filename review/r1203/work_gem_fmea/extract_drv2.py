import fitz, re
from pathlib import Path

ds_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\datasheet")
out_dir = Path(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_fmea")

def clean(s):
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)

doc = fitz.open(ds_dir / "drv8323r.pdf")
lines = []
for p in [31, 32, 46, 47, 48, 49, 50]:
    lines.append(f"\n--- DRV8323R PAGE {p} ---")
    lines.append(clean(doc[p-1].get_text("text")))
(out_dir / "drv_pages2.txt").write_text("\n".join(lines), encoding="utf-8")
print("Done")
