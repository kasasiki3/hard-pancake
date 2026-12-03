import csv, json, math, os, re, xml.etree.ElementTree as ET
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
PROD = os.path.join(ROOT, "kicad", "production")
R1203 = os.path.join(ROOT, "review", "r1203")
EDA_CACHE = os.path.join(ROOT, "tools", "build", "eda")

print("=== 1. XML & BOM CONSISTENCY ===")
def parse_xml_comps(path):
    comps = {}
    for c in ET.parse(path).getroot().find("components"):
        ref = c.get("ref")
        p = {x.get("name"): x.get("value") for x in c.findall("property")}
        comps[ref] = {
            "val": c.findtext("value") or "",
            "fp": (c.findtext("footprint") or "").split(":")[-1],
            "lcsc": p.get("LCSC", ""),
            "dnp": "dnp" in p,
            "excl": "exclude_from_bom" in p,
        }
    return comps

xml_r = parse_xml_comps(os.path.join(R1203, "pancake.xml"))
xml_p = parse_xml_comps(os.path.join(PROD, "pancake.xml"))
if xml_r == xml_p:
    print(f"pancake.xml matches exactly between review/r1203 and kicad/production ({len(xml_r)} components).")
else:
    print("DIFF between review/r1203/pancake.xml and kicad/production/pancake.xml!")
    for k in sorted(set(xml_r) | set(xml_p)):
        if xml_r.get(k) != xml_p.get(k):
            print(f"  {k}: r1203={xml_r.get(k)} vs prod={xml_p.get(k)}")

# Read JLC BOM and Hand BOM
jlc_bom = {}
jlc_rows = 0
with open(os.path.join(PROD, "pancake_bom_jlc.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        jlc_rows += 1
        for ref in [x.strip() for x in r["Designator"].split(",") if x.strip()]:
            jlc_bom[ref] = (r["Comment"], r["Footprint"], r["LCSC Part #"])

hand_bom = {}
hand_rows = 0
with open(os.path.join(PROD, "pancake_bom_hand.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        hand_rows += 1
        refs = [x.strip() for x in r["Designator"].split(",") if x.strip()]
        if int(r["Qty"]) != len(refs):
            print(f"HAND BOM Qty mismatch: {r}")
        for ref in refs:
            hand_bom[ref] = (r["Comment"], r["Footprint"], r["LCSC Part #"])

print(f"JLC BOM: {jlc_rows} rows, {len(jlc_bom)} parts")
print(f"HAND BOM: {hand_rows} rows, {len(hand_bom)} parts")

# Check coverage of xml components
active_xml = {r: v for r, v in xml_r.items() if not v["dnp"] and not v["excl"]}
excluded_xml = {r: v for r, v in xml_r.items() if v["dnp"] or v["excl"]}
print(f"XML active: {len(active_xml)}, excluded/DNP: {len(excluded_xml)}")
print("Excluded/DNP refs:", sorted(excluded_xml.keys()))

overlap = set(jlc_bom) & set(hand_bom)
missing_from_boms = set(active_xml) - (set(jlc_bom) | set(hand_bom))
extra_in_boms = (set(jlc_bom) | set(hand_bom)) - set(active_xml)
print(f"Overlap JLC/HAND: {overlap}, Missing from BOMs: {missing_from_boms}, Extra in BOMs: {extra_in_boms}")

# Check LCSC & footprint consistency between XML and BOMs
lcsc_mismatch = []
for ref, v in active_xml.items():
    b_entry = jlc_bom.get(ref) or hand_bom.get(ref)
    if b_entry:
        if b_entry[2] != v["lcsc"] or b_entry[1] != v["fp"]:
            lcsc_mismatch.append((ref, v, b_entry))
print(f"XML vs BOM LCSC/FP mismatches: {lcsc_mismatch}")

# Check CPL vs pos.csv
print("\n=== 2. CPL vs POS.CSV CHECK ===")
pos_map = {}
with open(os.path.join(R1203, "pos.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        pos_map[r["Ref"]] = {
            "x": float(r["PosX"]),
            "y": float(r["PosY"]),
            "rot": float(r["Rot"]),
            "side": r["Side"],
            "val": r["Val"],
            "pkg": r["Package"],
        }

cpl_map = {}
with open(os.path.join(PROD, "pancake_cpl_jlc.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        cpl_map[r["Designator"]] = {
            "x": float(r["Mid X"].replace("mm", "")),
            "y": float(r["Mid Y"].replace("mm", "")),
            "layer": r["Layer"],
            "rot": float(r["Rotation"]),
        }

print(f"CPL count: {len(cpl_map)}, JLC BOM count: {len(jlc_bom)}")
print(f"In JLC BOM but not CPL: {set(jlc_bom) - set(cpl_map)}")
print(f"In CPL but not JLC BOM: {set(cpl_map) - set(jlc_bom)}")
non_top = [k for k, v in cpl_map.items() if v["layer"] != "Top"]
print(f"Non-Top in CPL: {non_top}")

# Check pos.csv vs CPL coordinates & rotation diffs
for ref in sorted(cpl_map):
    c = cpl_map[ref]
    p = pos_map.get(ref)
    if not p:
        print(f"  {ref} missing from pos.csv!")
        continue
    dx = c["x"] - p["x"]
    dy = c["y"] - p["y"]
    drot = (c["rot"] - p["rot"]) % 360
    if abs(dx) > 1e-4 or abs(dy) > 1e-4:
        print(f"  OFS applied {ref} ({jlc_bom[ref][2]}): pos=({p['x']:.3f},{p['y']:.3f},rot={p['rot']}) -> cpl=({c['x']:.3f},{c['y']:.3f},rot={c['rot']}) delta=({dx:+.3f},{dy:+.3f})")

# 3. Direct Pad-to-Pad verification: EasyEDA footprint placed at CPL (Mid X, Mid Y, Rotation) vs KiCad PCB pads!
print("\n=== 3. DIRECT PAD-TO-PAD VERIFICATION (EASYEDA AT CPL vs KICAD PCB) ===")
b = pcbnew.LoadBoard(PCB)
fp_map = {fp.GetReference(): fp for fp in b.GetFootprints()}

def load_eda_pads(lcsc):
    fp = os.path.join(EDA_CACHE, lcsc + ".json")
    if not os.path.exists(fp):
        return None, None
    d = json.load(open(fp, encoding="utf-8"))["result"]["packageDetail"]
    ds = d["dataStr"]
    hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    pads = {}
    for s in ds["shape"]:
        if s.startswith("PAD~"):
            a = s.split("~")
            # EasyEDA: 10mil units, Y downward -> convert to mm, Y upward to match CPL/pos.csv!
            x = (float(a[2]) - hx) * 0.254
            y = -(float(a[3]) - hy) * 0.254  # Y upward!
            num = a[8]
            pads.setdefault(num, []).append((x, y))
    return d["title"], pads

def rot_ccw_yup(x, y, deg):
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return (x * c - y * s, x * s + y * c)

checked_lcsc = set()
warnings = []
no_cache = set()
for ref in sorted(cpl_map):
    lcsc = jlc_bom[ref][2]
    title, epads = load_eda_pads(lcsc)
    if epads is None:
        no_cache.add((lcsc, jlc_bom[ref][0], jlc_bom[ref][1]))
        continue
    c = cpl_map[ref]
    fp = fp_map[ref]
    # KiCad PCB pad positions in Y-upward (matching pos.csv: X = pos.x, Y = -pos.y)
    kpads = {}
    for p in fp.Pads():
        q = p.GetPosition()
        kpads.setdefault(p.GetNumber(), []).append((pcbnew.ToMM(q.x), -pcbnew.ToMM(q.y)))

    # Place EasyEDA pads at CPL (Mid X, Mid Y) rotated CCW by CPL Rotation
    max_err = 0.0
    errs = []
    matched_pins = 0
    for num, elist in epads.items():
        if num not in kpads or not num:
            continue
        for ex, ey in elist:
            rx, ry = rot_ccw_yup(ex, ey, c["rot"])
            wx, wy = c["x"] + rx, c["y"] + ry
            dmin = min(math.hypot(wx - kx, wy - ky) for kx, ky in kpads[num])
            errs.append((num, dmin, (wx, wy), kpads[num][0]))
            if dmin > max_err:
                max_err = dmin
            matched_pins += 1

    # Also compute centroid distance regardless of pin number (for DPAK/2-pin etc)
    e_all = [rot_ccw_yup(ex, ey, c["rot"]) for v in epads.values() for ex, ey in v]
    e_all = [(c["x"] + x, c["y"] + y) for x, y in e_all]
    k_all = [pt for v in kpads.values() for pt in v]
    ec = (sum(x for x, y in e_all) / len(e_all), sum(y for x, y in e_all) / len(e_all))
    kc = (sum(x for x, y in k_all) / len(k_all), sum(y for x, y in k_all) / len(k_all))
    cdist = math.hypot(ec[0] - kc[0], ec[1] - kc[1])

    if max_err > 0.25 or ref in ("U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8", "U9", "U10", "Q1", "Q2", "Q7", "D1", "D2", "D3", "D4", "D6", "D7", "D8", "D9", "D10", "Y1", "L1", "SW1", "R11"):
        print(f"  {ref:4s} {lcsc:10s} ({jlc_bom[ref][0][:18]:18s}) rot={c['rot']:5.1f} matched={matched_pins:2d} max_pin_err={max_err:.3f}mm centroid_err={cdist:.3f}mm  [{title[:28]}]")
        if max_err > 0.35:
            warnings.append((ref, lcsc, max_err, cdist, errs[:4]))

print(f"\nComponents with NO EasyEDA cache ({len(no_cache)}):")
for item in sorted(no_cache):
    print(" ", item)

if warnings:
    print(f"\n!!! HIGH PAD ERROR WARNINGS ({len(warnings)}) !!!")
    for w in warnings:
        print(f"  {w[0]} ({w[1]}): max_err={w[2]:.3f}mm, centroid_err={w[3]:.3f}mm, sample={w[4][:2]}")
