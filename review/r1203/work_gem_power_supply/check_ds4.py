import os, re, fitz

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def show_lines(path, start, end):
    print(f"\n=== {os.path.basename(path)} L{start}-{end} ===")
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    print("".join(lines[start-1:min(len(lines), end)]))

# LMR16006 Table 2 and FB resistor / tON_min
show_lines(os.path.join(base, "lmr.txt"), 1265, 1340)
with open(os.path.join(base, "lmr.txt"), encoding="utf-8", errors="ignore") as f:
    lmr = f.readlines()
print("\n=== LMR16006 tON / FB / Output voltage setting ===")
for i, l in enumerate(lmr):
    if any(k in l for k in ["Minimum on-time", "tON", "8.3.", "Output Voltage", "RFB", "10 k"]):
        if i < 1200:
            print(f"[L{i+1}] " + "".join(lmr[max(0,i-1):min(len(lmr),i+4)]).strip())
            print("-"*30)

# ISO1044 Function Tables (Device Functional Modes)
with open(os.path.join(base, "iso.txt"), encoding="utf-8", errors="ignore") as f:
    iso = f.readlines()
print("\n=== ISO1044 Functional Modes / Decoupling ===")
for i, l in enumerate(iso):
    if any(k in l for k in ["Device Functional Modes", "Table 8-", "Table 9-", "Power Supply Recommendations", "bypass", "decoupling", "PU", "PD"]):
        if "Table 8-" in l or "Power Supply" in l or "Device Functional" in l or "decoupling" in l.lower():
            print(f"[L{i+1}] " + "".join(iso[i:min(len(iso),i+35)]).strip())
            print("="*40)

# DRV8323R VREF & Buck & Power Supply Recommendations
with open(os.path.join(base, "drv.txt"), encoding="utf-8", errors="ignore") as f:
    drv = f.readlines()
print("\n=== DRV8323R Buck & Power Supply Recommendations ===")
for i, l in enumerate(drv):
    if any(k in l for k in ["Power Supply Recommendations", "8.3.5", "Buck Regulator", "VREF", "Table 7-"]):
        if "Power Supply Recommendations" in l or "9.2.1.2" in l or "10 Power Supply" in l or "8.3.4" in l:
            print(f"[L{i+1}] " + "".join(drv[i:min(len(drv),i+35)]).strip())
            print("="*40)
