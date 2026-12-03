import pcbnew
import json

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")

data = {}
for fp in board.GetFootprints():
    ref = fp.GetReference()
    val = fp.GetValue()
    fpid = str(fp.GetFPID().GetUniStringLibItemName())
    fplib = str(fp.GetFPID().GetUniStringLibId())
    pos = fp.GetPosition()
    x_mm = pcbnew.ToMM(pos.x)
    y_mm = pcbnew.ToMM(pos.y)
    rot = fp.GetOrientationDegrees()
    layer = board.GetLayerName(fp.GetLayer())
    
    pads = []
    for pad in fp.Pads():
        ppos = pad.GetPosition()
        psize = pad.GetSize()
        rel = pad.GetPosition() - pos
        pads.append({
            "num": pad.GetNumber(),
            "net": pad.GetNetname(),
            "x": round(pcbnew.ToMM(ppos.x), 3),
            "y": round(pcbnew.ToMM(ppos.y), 3),
            "dx": round(pcbnew.ToMM(rel.x), 3),
            "dy": round(pcbnew.ToMM(rel.y), 3),
            "w": round(pcbnew.ToMM(psize.x), 3),
            "h": round(pcbnew.ToMM(psize.y), 3),
            "attr": pad.GetAttribute(),
            "drill": round(pcbnew.ToMM(pad.GetDrillSize().x), 3),
        })
    data[ref] = {
        "ref": ref,
        "val": val,
        "fpid": fpid,
        "fplib": fplib,
        "x": round(x_mm, 3),
        "y": round(y_mm, 3),
        "rot": round(rot, 2),
        "layer": layer,
        "pads": pads,
    }

with open("review/r1203/work_gem_pins/pcb_pads.json", "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

# Print summary of key active/polarized/connector components
targets = [
    "U1", "U2", "U3", "U4", "U5", "U6", "U7", "U8", "U9", "U10",
    "D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9", "D10",
    "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7",
    "C1", "C2", "C3", "Y1", "SW1", "L1",
    "J1", "J5", "J6", "J7", "J8", "J9", "JP1", "JP2", "JP3", "JP4",
    "R11", "R13", "R15"
]

# Also check if any component is on B.Cu!
back_comps = [r for r, d in data.items() if d["layer"] != "F.Cu"]
print("Components NOT on F.Cu:", back_comps)

for ref in targets:
    if ref not in data:
        print(f"MISSING in PCB: {ref}")
        continue
    d = data[ref]
    print(f"\n=== {ref} ({d['val']}) | {d['fpid']} | pos=({d['x']}, {d['y']}) rot={d['rot']} layer={d['layer']} ===")
    # Group pads by num if many
    if len(d["pads"]) <= 12:
        for p in d["pads"]:
            print(f"  pad {p['num']:>3s}: board=({p['x']:6.2f},{p['y']:6.2f}) rel=({p['dx']:+6.2f},{p['dy']:+6.2f}) sz=({p['w']:.2f}x{p['h']:.2f}) drill={p['drill']:.2f} -> {p['net']}")
    else:
        nums = sorted(set(p["num"] for p in d["pads"]), key=lambda s: (int(s) if s.isdigit() else 999, s))
        print(f"  {len(d['pads'])} pads total, unique numbers: {nums[:10]} ... {nums[-5:]}")
        # Check pads with empty net or duplicate pad numbers
        by_num = {}
        for p in d["pads"]:
            by_num.setdefault(p["num"], []).append(p["net"])
        for n, nets in sorted(by_num.items(), key=lambda kv: (int(kv[0]) if kv[0].isdigit() else 999, kv[0])):
            if len(set(nets)) > 1:
                print(f"  WARNING pad {n} has multiple nets: {nets}")
            if "" in nets:
                print(f"  INFO pad {n} has empty net (count={len(nets)})")
