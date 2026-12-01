import csv
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import pcbnew

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
JLC_DIR = os.path.join(ROOT, "review", "r1130", "jlc")
R1130_DIR = os.path.join(ROOT, "review", "r1130")
EDA_CACHE = os.path.join(ROOT, "tools", "build", "eda")

sys.path.insert(0, os.path.join(ROOT, "tools"))
import export_jlc

def check_files_sync():
    print("=== 1. JLC CSVとr1130 netlist/pos/xml の整合性チェック ===")
    xml_path = os.path.join(R1130_DIR, "pancake.xml")
    pos_path = os.path.join(R1130_DIR, "pos.csv")

    groups, missing = {}, []
    for c in ET.parse(xml_path).getroot().find("components"):
        p = {x.get("name"): x.get("value") for x in c.findall("property")}
        if "dnp" in p or "exclude_from_bom" in p:
            continue
        ref, val = c.get("ref"), c.findtext("value")
        fp = (c.findtext("footprint") or "").split(":")[-1]
        lcsc = p.get("LCSC", "")
        if not lcsc:
            missing.append(ref)
        g = groups.setdefault((lcsc, val, fp), [])
        g.append(ref)

    key = lambda r: (re.sub(r"\d", "", r), int(re.sub(r"\D", "", r) or 0))
    order = lambda t: key(sorted(t[1], key=key)[0])
    merged = {}
    for (lcsc, val, fp), refs in sorted(groups.items(), key=lambda t: -len(t[1])):
        k = next((m for m in merged if lcsc and m[0] == lcsc and m[2] == fp), (lcsc, val, fp))
        merged.setdefault(k, []).extend(refs)
    groups = merged
    hand = {k: v for k, v in groups.items() if k[0] in export_jlc.HAND}
    groups = {k: v for k, v in groups.items() if k[0] not in export_jlc.HAND}

    exp_bom = [["Comment", "Designator", "Footprint", "LCSC Part #"]]
    for (lcsc, val, fp), refs in sorted(groups.items(), key=order):
        exp_bom.append([val, ",".join(sorted(refs, key=key)), fp, lcsc])

    exp_hand = [["Comment", "Designator", "Qty", "Footprint", "LCSC Part #"]]
    for (lcsc, val, fp), refs in sorted(hand.items(), key=order):
        exp_hand.append([val, ",".join(sorted(refs, key=key)), str(len(refs)), fp, lcsc])

    with open(os.path.join(JLC_DIR, "pancake_bom_jlc.csv"), encoding="utf-8-sig") as f:
        act_bom = list(csv.reader(f))
    with open(os.path.join(JLC_DIR, "pancake_bom_hand.csv"), encoding="utf-8-sig") as f:
        act_hand = list(csv.reader(f))

    print("BOM一致:", exp_bom == act_bom, f"(行数: {len(act_bom)-1})")
    if exp_bom != act_bom:
        print("BOM不一致詳細:")
        for e, a in zip(exp_bom, act_bom):
            if e != a:
                print("  exp:", e, "act:", a)

    print("Hand BOM一致:", exp_hand == act_hand, f"(行数: {len(act_hand)-1})")
    if exp_hand != act_hand:
        print("Hand BOM不一致詳細:", exp_hand, act_hand)

    bom_refs = {r for refs in groups.values() for r in refs}
    ref_lcsc = {r: k[0] for k, refs in groups.items() for r in refs}

    rows, unknown = [], set()
    with open(pos_path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ref = r["Ref"]
            if ref not in bom_refs:
                continue
            rot = float(r["Rot"])
            lc = ref_lcsc.get(ref, "")
            px, py = float(r["PosX"]), float(r["PosY"])
            if lc in export_jlc.OFS:
                a = math.radians(rot)
                dx, dy = export_jlc.OFS[lc]
                bx, by = dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)
                px, py = px + bx, py - by
            if lc in export_jlc.ROT:
                rot += export_jlc.ROT[lc]
            elif not re.match(r"^[RC]\d", ref):
                unknown.add(ref)
            rows.append([ref, "%.4fmm" % px, "%.4fmm" % py,
                         "Top" if r["Side"] == "top" else "Bottom", "%g" % (rot % 360)])
    exp_cpl = [["Designator", "Mid X", "Mid Y", "Layer", "Rotation"]] + sorted(rows, key=lambda t: key(t[0]))
    with open(os.path.join(JLC_DIR, "pancake_cpl_jlc.csv"), encoding="utf-8-sig") as f:
        act_cpl = list(csv.reader(f))

    print("CPL一致:", exp_cpl == act_cpl, f"(部品数: {len(act_cpl)-1})")
    if exp_cpl != act_cpl:
        for e, a in zip(exp_cpl, act_cpl):
            if e != a:
                print("  CPL diff:", e, a)
    print("Missing LCSC:", missing)
    print("Unknown ROT:", unknown)

def check_pad_alignment():
    print("\n=== 2. EasyEDAフットプリントとKiCad基板パッドの座標・回転・オフセット完全照合 ===")
    b = pcbnew.LoadBoard(PCB_PATH)
    with open(os.path.join(JLC_DIR, "pancake_cpl_jlc.csv"), encoding="utf-8-sig") as f:
        cpl_map = {r["Designator"]: r for r in csv.DictReader(f)}

    for fp in sorted(b.GetFootprints(), key=lambda f: (re.sub(r"\d", "", f.GetReference()), int(re.sub(r"\D", "", f.GetReference()) or 0))):
        ref = fp.GetReference()
        if ref not in cpl_map:
            continue
        f_lcsc = fp.GetField("LCSC") if hasattr(fp, "GetField") else None
        lcsc = f_lcsc.GetText() if f_lcsc else ""
        eda_file = os.path.join(EDA_CACHE, lcsc + ".json")
        if not os.path.exists(eda_file):
            print(f"  [WARN] {ref} ({lcsc}): EasyEDA JSON cache not found")
            continue

        d = json.load(open(eda_file, encoding="utf-8"))["result"]["packageDetail"]
        ds = d["dataStr"]
        hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
        epads = {}
        for s in ds["shape"]:
            if s.startswith("PAD~"):
                a = s.split("~")
                x, y, num = float(a[2]), float(a[3]), a[8]
                # EasyEDA coords in mm, y is down
                epads.setdefault(num, []).append(((x - hx) * 0.254, (y - hy) * 0.254))

        # CPL position & rotation
        cpl_row = cpl_map[ref]
        cpl_x = float(cpl_row["Mid X"].replace("mm", ""))
        cpl_y = -float(cpl_row["Mid Y"].replace("mm", "")) # convert back to KiCad board y (downward positive)
        cpl_rot = float(cpl_row["Rotation"])

        # When JLC places EasyEDA component at (cpl_x, cpl_y) with rotation cpl_rot (CCW in y-down):
        # EasyEDA pad (ex, ey) rotated by cpl_rot CCW around EasyEDA origin (hx, hy):
        rad = math.radians(cpl_rot)
        c, s = math.cos(rad), math.sin(rad)
        placed_epads = {}
        for num, pts in epads.items():
            placed_epads[num] = [(cpl_x + ex * c + ey * s, cpl_y - ex * s + ey * c) for ex, ey in pts]

        # Actual KiCad pads on board (mm, y-down):
        kpads = {}
        for p in fp.Pads():
            q = p.GetPosition()
            kpads.setdefault(p.GetNumber(), []).append((pcbnew.ToMM(q.x), pcbnew.ToMM(q.y)))

        # Compare placed_epads vs kpads
        name = fp.GetFPID().GetLibItemName().wx_str()
        is_2pin_passive = name.startswith(("R_0", "C_0", "C_1", "R_1", "R_2")) and not name.startswith("CP_")
        max_err = 0.0
        max_err_pin = ""
        for num, kpts in kpads.items():
            if not num:
                continue
            if is_2pin_passive:
                # 2-pin non-polar passive: compare against any pad
                all_epts = [pt for epts in placed_epads.values() for pt in epts]
                for kx, ky in kpts:
                    err = min(math.hypot(kx - ex, ky - ey) for ex, ey in all_epts)
                    if err > max_err:
                        max_err = err
                        max_err_pin = num
            else:
                # Polar / multi-pin: match by pad number (or special case for DPAK tab 2 vs 4, Q1-Q7 drain 5 vs 5,6,7,8, etc.)
                target_epts = placed_epads.get(num, [])
                if not target_epts and lcsc == "C58069" and num == "2":
                    target_epts = placed_epads.get("4", [])
                if not target_epts:
                    continue
                for kx, ky in kpts:
                    err = min(math.hypot(kx - ex, ky - ey) for ex, ey in target_epts)
                    if err > max_err:
                        max_err = err
                        max_err_pin = num

        if max_err > 0.25 or not is_2pin_passive:
            print(f"  {ref:<4} ({lcsc:<9} {name[:28]:<28}): CPL=({cpl_x:6.2f}, {-cpl_y:6.2f}) rot={cpl_rot:3.0f}° -> max_pad_err={max_err:.3f}mm (pin {max_err_pin})")

if __name__ == "__main__":
    check_files_sync()
    check_pad_alignment()
