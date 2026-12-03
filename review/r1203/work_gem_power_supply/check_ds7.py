import os, re

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def show(path, s, e):
    print(f"\n=== {os.path.basename(path)} L{s}-{e} ===")
    with open(path, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    print("".join(lines[s-1:min(len(lines), e)]))

show(os.path.join(base, "lmr.txt"), 490, 560)
show(os.path.join(base, "dl/rt9013.txt"), 320, 460)

with open(os.path.join(base, "iso.txt"), encoding="utf-8", errors="ignore") as f:
    iso = f.readlines()
print("\n=== ISO1044 UVLO / VCC2 unpowered ===")
for i, l in enumerate(iso):
    if re.search(r"UVVCC|Undervoltage|VCC2.*0|default.*RXD|RXD.*high|fail-safe", l, re.I):
        print(f"[L{i+1}] " + "".join(iso[max(0,i-1):min(len(iso),i+4)]).strip())
        print("-"*30)

with open(os.path.join(base, "drv.txt"), encoding="utf-8", errors="ignore") as f:
    drv = f.readlines()
print("\n=== DRV8323R VREF mentions (outside tables) ===")
hits = 0
for i, l in enumerate(drv):
    if "VREF" in l and any(k in l.lower() for k in ["supply", "power", "cap", "sequence", "vm", "off", "sleep", "bias", "clamp", "0.1", "1 µf"]):
        print(f"[L{i+1}] " + "".join(drv[max(0,i-1):min(len(drv),i+3)]).strip())
        print("-"*30)
        hits += 1
        if hits >= 20: break
