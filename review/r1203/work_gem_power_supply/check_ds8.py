import os, re, xml.etree.ElementTree as ET

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

# 1. Check STM32G431 decoupling & current consumption
with open(os.path.join(base, "stm.txt"), encoding="utf-8", errors="ignore") as f:
    stm = f.readlines()
print("=== STM32G431 Decoupling / Power supply scheme ===")
for i, l in enumerate(stm):
    if re.search(r"Power supply scheme|4\.7 µF|100 nF.*VDD|VREF\+.*1 µF", l, re.I):
        print(f"[L{i+1}] " + "".join(stm[max(0,i-1):min(len(stm),i+6)]).strip())
        print("-"*30)

# 2. Check FET Ciss, Vth, Zth, Body diode
with open(os.path.join(base, "fet.txt"), encoding="utf-8", errors="ignore") as f:
    fet = f.readlines()
print("\n=== NTMFS5C628NL Ciss, Vth, Body diode, Thermal ===")
for i, l in enumerate(fet):
    if re.search(r"CISS|VGS\(TH\)|VSD|IS |Pulse|Thermal Response", l, re.I):
        print(f"[L{i+1}] " + "".join(fet[max(0,i-1):min(len(fet),i+4)]).strip())
        print("-"*30)

# 3. Check L78M05 notes on capacitors / stability / reverse protection
with open(os.path.join(base, "l78.txt"), encoding="utf-8", errors="ignore") as f:
    l78 = f.readlines()
print("\n=== L78M05 capacitor / stability / diode notes ===")
for i, l in enumerate(l78):
    if re.search(r"capacitor|0\.33|0\.1|stability|diode|ESR|ceramic|oscillat", l, re.I):
        print(f"[L{i+1}] " + "".join(l78[max(0,i-1):min(len(l78),i+3)]).strip())
        print("-"*30)
