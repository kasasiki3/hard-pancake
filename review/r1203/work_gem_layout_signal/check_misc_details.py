import pcbnew, math, sys
sys.path.insert(0, "review/r1203/work_layout_signal")
from lib import *
from collections import defaultdict

b = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
to_mm = pcbnew.ToMM
cu = build()
adj = {"F": "In1", "B": "In2"}

def ref_at(l, x, y):
    pt = Point(x, y)
    for n, g in cu[l].items():
        if g.contains(pt) or g.distance(pt) < 1e-6:
            return n
    return "VOID"

print("=== 1. Q1-G, Q6-G, D7-K (B.Cu) IN2 REFERENCE DETAILS ===")
for net in ("Net-(Q1-G)", "Net-(Q6-G)", "Net-(D7-K)", "Net-(U2-GHA)"):
    print(f"\n--- {net} ---")
    for l in ("B",):
        for t in G["layers"][l]["tracks"]:
            if t["net"] == net:
                L = math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"])
                if L < 0.3: continue
                k = max(1, int(L / 0.25))
                refs = defaultdict(float)
                for i in range(k):
                    f = (i + 0.5) / k
                    x = t["x1"] + (t["x2"] - t["x1"]) * f
                    y = t["y1"] + (t["y2"] - t["y1"]) * f
                    refs[ref_at("In2", x, y)] += L / k
                non_gnd = {rk: round(rv, 2) for rk, rv in refs.items() if rk not in ("GND", net)}
                if non_gnd:
                    print(f"  B ({t['x1']:5.2f},{t['y1']:5.2f})->({t['x2']:5.2f},{t['y2']:5.2f}) L={L:5.2f} | In2 non-GND: {non_gnd}")

print("\n=== 2. CAN BUS (JP1/JP2/JP3/JP4) PAIR SEPARATION & VOIDS ===")
# Map net names to human names via pads
for ref in ("U6", "JP1", "JP2", "JP3", "JP4", "R29", "R30", "C44", "D6"):
    fp = b.FindFootprintByReference(ref)
    if fp:
        ps = [(p.GetNumber(), p.GetNetname(), round(to_mm(p.GetPosition().x),2), round(to_mm(p.GetPosition().y),2)) for p in fp.Pads()]
        print(f"  {ref:4s}: {ps}")

# Check JP1-A (CANH) & JP2-B (CANL) reference plane on In1/In2
for net in ("Net-(JP1-A)", "Net-(JP2-B)", "Net-(JP3-A)", "Net-(JP4-A)", "Net-(JP3-B)", "Net-(JP4-B)"):
    for l in ("F", "B"):
        trks = [t for t in G["layers"][l]["tracks"] if t["net"] == net]
        if not trks: continue
        refs = defaultdict(float)
        max_x = -999
        for t in trks:
            max_x = max(max_x, t["x1"], t["x2"])
            L = math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"])
            k = max(1, int(L / 0.25))
            for i in range(k):
                f = (i + 0.5) / k
                x = t["x1"] + (t["x2"] - t["x1"]) * f
                y = t["y1"] + (t["y2"] - t["y1"]) * f
                refs[ref_at(adj[l], x, y)] += L / k
        print(f"  {net:14s} [{l}->{adj[l]}] max_x={max_x:5.2f} | { {k:round(v,1) for k,v in refs.items()} }")

print("\n=== 3. U2 DECAP TRACK LENGTHS (C10, C12, C14, C15, C16, C17) ===")
for net in ("Net-(U2-DVDD)", "Net-(U2-VCP)", "Net-(U2-CPH)", "Net-(U2-CPL)", "Net-(U2-CB)"):
    tot = sum(math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"]) for l in LAY for t in G["layers"][l]["tracks"] if t["net"] == net)
    ws = sorted({round(t["w"],2) for l in LAY for t in G["layers"][l]["tracks"] if t["net"] == net})
    nv = sum(1 for v in G["vias"] if v["net"] == net)
    print(f"  {net:16s}: len={tot:5.1f}mm w={ws} vias={nv}")

print("\n=== 4. U2.49 (EP) IN2 LAYER CHECK ===")
# Check what is directly under U2 EP (41.48..46.62, 21.48..26.62) on In2
ep_box = Polygon([(41.48, 21.48), (46.62, 21.48), (46.62, 26.62), (41.48, 26.62)])
for n, g in cu["In2"].items():
    inter = ep_box.intersection(g)
    if not inter.is_empty and inter.area > 0.1:
        print(f"  In2 under U2 EP: {n:15s} area={inter.area:.2f}mm2 (of {ep_box.area:.2f}mm2)")

print("\n=== 5. MCU (U3) UNDERNEATH LAYERS CHECK ===")
# U3 LQFP-48 body: center (61.05, 19.05), 7x7mm -> (57.55..64.55, 15.55..22.55)
u3_box = Polygon([(57.55, 15.55), (64.55, 15.55), (64.55, 22.55), (57.55, 22.55)])
for l in LAY:
    areas = []
    for n, g in cu[l].items():
        inter = u3_box.intersection(g)
        if not inter.is_empty and inter.area > 0.2:
            areas.append((inter.area, n))
    top = ", ".join(f"{n}:{a:.1f}" for a, n in sorted(areas, reverse=True)[:5])
    print(f"  Under U3 (7x7=49mm2) [{l:3s}]: {top}")

print("\n=== 6. CHECK In1 GND BOUNDARY NEAR ISO GAP (x=28..36, y=0..42) ===")
in1_gnd = cu["In1"].get("GND")
in1_iso = cu["In1"].get("GND_ISO")
if in1_gnd and in1_iso:
    for y in (5, 10, 15, 20, 25, 30, 35, 40):
        # find leftmost x of in1_gnd around y
        line = LineString([(28, y), (38, y)])
        ig = line.intersection(in1_gnd)
        ii = line.intersection(in1_iso)
        gx = ig.bounds[0] if not ig.is_empty else None
        ix = ii.bounds[2] if not ii.is_empty else None
        print(f"  In1 y={y:2d}: GND_ISO max_x={ix} , GND min_x={gx} , gap={None if (gx is None or ix is None) else round(gx-ix,2)}mm")
