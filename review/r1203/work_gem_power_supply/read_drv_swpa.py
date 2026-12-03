import os, fitz

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def show_lines(path, start, end):
    print(f"\n=== {os.path.basename(path)} L{start}-{end} ===")
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    print("".join(lines[start-1:end]))

# DRV8323R Abs Max & Recommended
show_lines(os.path.join(base, "drv.txt"), 2094, 2340)

# SWPA6045S220MT
show_lines(os.path.join(base, "dl/swpa.txt"), 1400, 1440)
