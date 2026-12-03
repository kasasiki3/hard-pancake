import os

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def grep_block(path, kw, before=0, after=30, max_hits=5):
    print(f"\n=== {os.path.basename(path)} [{kw}] ===")
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    hits = 0
    for i, l in enumerate(lines):
        if kw in l:
            print(f"[L{i+1}] " + "".join(lines[max(0,i-before):min(len(lines),i+after)]).strip())
            print("-"*40)
            hits += 1
            if hits >= max_hits:
                break

grep_block(os.path.join(base, "iso.txt"), "Device Functional Modes", 0, 60, 2)
grep_block(os.path.join(base, "iso.txt"), "Power Supply Recommendations", 0, 30, 2)
grep_block(os.path.join(base, "lmr.txt"), "Minimum On-Time", 2, 10, 3)
grep_block(os.path.join(base, "lmr.txt"), "TON-MIN", 2, 10, 3)
grep_block(os.path.join(base, "lmr.txt"), "Minimum on", 2, 10, 3)
grep_block(os.path.join(base, "l78.txt"), "Table 2. Thermal data", 0, 25, 1)
grep_block(os.path.join(base, "l78.txt"), "Typical application", 0, 30, 2)
grep_block(os.path.join(base, "dl/rt9013.txt"), "Application Information", 0, 50, 2)
