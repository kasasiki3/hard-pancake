import os, re, fitz

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def grep_file(path, patterns, ctx=2, max_hits=30):
    print(f"\n================ {os.path.basename(path)} ================")
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    hits = 0
    for i, line in enumerate(lines):
        if any(re.search(p, line, re.I) for p in patterns):
            s = max(0, i-ctx)
            e = min(len(lines), i+ctx+1)
            print(f"[L{i+1}] " + "".join(lines[s:e]).strip())
            print("-"*40)
            hits += 1
            if hits >= max_hits:
                break

# 1. DRV8323R: Absolute max, VREF, nSHDN, Buck, DVDD, VCP, VM, VIN
grep_file(os.path.join(base, "drv.txt"), [r"Absolute Maximum|VREF.*6\.|VREF.*5\.|nSHDN|LMR16006|700 kHz|2\.1 MHz|DVDD.*capacitor|VCP.*capacitor"], ctx=3, max_hits=30)

# 2. LMR16006: FB resistor, Cout, L, diode, tON_min, nSHDN
grep_file(os.path.join(base, "lmr.txt"), [r"RFBT|RFBB|100 k|minimum on-time|Minimum On|schottky|output capacitor|inductor|COUT"], ctx=2, max_hits=25)
