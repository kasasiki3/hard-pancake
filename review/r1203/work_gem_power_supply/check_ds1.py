import os, re, fitz

base = r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/review/r1203/work_power_supply"

def grep_file(path, patterns, ctx=2, max_hits=30):
    print(f"=== {os.path.basename(path)} ===")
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

grep_file(os.path.join(base, "dl/rt9013.txt"), [r"capacitor|Cin|Cout|dropout|thermal|Rth|junction|ESR|X5R|X7R|1uF|minimum|enable"], ctx=1, max_hits=20)
grep_file(os.path.join(base, "dl/swpa.txt"), [r"6045S220|220MT"], ctx=2, max_hits=10)
grep_file(os.path.join(base, "l78.txt"), [r"0\.33|0\.1|capacitor|dropout|quiescent|Rth|junction|thermal|DPAK|TO-252|minimum"], ctx=1, max_hits=20)
