import os

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def show(path, s, e):
    print(f"\n=== {os.path.basename(path)} L{s}-{e} ===")
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    print("".join(lines[s-1:min(len(lines), e)]))

show(os.path.join(base, "iso.txt"), 2175, 2290)
show(os.path.join(base, "lmr.txt"), 340, 490)
show(os.path.join(base, "l78.txt"), 70, 155)
show(os.path.join(base, "fet.txt"), 1, 140)
