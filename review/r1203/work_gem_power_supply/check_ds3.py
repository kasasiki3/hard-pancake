import os, re, fitz

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def grep_file(path, patterns, ctx=2, max_hits=25):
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

# 1. LMR16006: FB resistors, Cout, Diode, Cin, tON_min
with open(os.path.join(base, "lmr.txt"), encoding="utf-8", errors="ignore") as f:
    lmr = f.readlines()
print("=== LMR16006 Section 9.2.2 ===")
for i, l in enumerate(lmr):
    if "9.2.2.1" in l or "9.2.2.3" in l or "9.2.2.4" in l or "9.2.2.5" in l or "9.2.2.6" in l or "tON_MIN" in l or "Minimum On" in l:
        print(f"[L{i+1}] " + "".join(lmr[i:min(len(lmr), i+22)]).strip())
        print("="*40)

# 2. ISO1044: unpowered / fail-safe / decoupling / supply sequencing
grep_file(os.path.join(base, "iso.txt"), [r"unpowered|fail-safe|power-up|decoupling|bypass|0\.1|VCC1.*0|VCC2.*0|UVLO"], ctx=2, max_hits=20)

# 3. SMBJ2.pdf
doc = fitz.open(os.path.join(base, "dl/smbj2.pdf"))
print("\n=== smbj2.pdf ===")
for p in range(len(doc)):
    txt = doc[p].get_text()
    if "SMBJ30A" in txt or "Maximum" in txt or "Derating" in txt or p == 0:
        print(f"--- Page {p+1} ---")
        for line in txt.splitlines():
            if any(k in line for k in ["SMBJ30A", "SMBJ28A", "SMBJ33A", "Peak", "VRWM", "VBR", "VC", "IPP", "IR", "CJ", "Temp", "600"]):
                print(line)
