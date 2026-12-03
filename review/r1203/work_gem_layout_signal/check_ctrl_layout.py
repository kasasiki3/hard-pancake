import pcbnew, math, sys
sys.path.insert(0, "review/r1203/work_layout_signal")
from lib import *
from collections import defaultdict

b = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
to_mm = pcbnew.ToMM

def pad_xy(ref, num):
    fp = b.FindFootprintByReference(ref)
    if not fp: return None, None
    p = fp.FindPadByNumber(str(num))
    if not p: return None, None
    return p.GetNetname(), (to_mm(p.GetPosition().x), to_mm(p.GetPosition().y))

def net_len_by_layer(net):
    d = defaultdict(float)
    v = sum(1 for x in G["vias"] if x["net"] == net)
    for l in LAY:
        for t in G["layers"][l]["tracks"]:
            if t["net"] == net:
                d[l] += math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"])
    return dict(d), v

print("=== 1. CRYSTAL (Y1, C35, C36, PF0, PF1) ===")
y1 = b.FindFootprintByReference("Y1")
y1p = (to_mm(y1.GetPosition().x), to_mm(y1.GetPosition().y))
print(f"Y1 pos=({y1p[0]:.2f},{y1p[1]:.2f}) rot={y1.GetOrientationDegrees()}")
for ref in ("Y1", "C35", "C36"):
    fp = b.FindFootprintByReference(ref)
    for p in fp.Pads():
        px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
        print(f"  {ref}.{p.GetNumber()} net={p.GetNetname():18s} ({px:5.2f},{py:5.2f})")
for net in ("Net-(U3-PF0)", "Net-(U3-PF1)"):
    dl, nv = net_len_by_layer(net)
    print(f"  track {net}: total={sum(dl.values()):.2f}mm {dl} vias={nv}")

# Check any tracks passing under or within 2.5mm of Y1 on ANY layer
y1_box = Point(y1p[0], y1p[1]).buffer(2.2)
print("Tracks passing under/near Y1 (R=2.2mm):")
for l in LAY:
    nets_near = defaultdict(float)
    for t in G["layers"][l]["tracks"]:
        ls = LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])
        inter = ls.intersection(y1_box)
        if not inter.is_empty:
            nets_near[t["net"]] += inter.length
    if nets_near:
        print(f"  Layer {l}: { {k: round(v,2) for k,v in nets_near.items()} }")

# Check GND vias near Y1/C35/C36
gnd_vias = [(v["x"], v["y"]) for v in G["vias"] if v["net"] == "GND"]
near_y1_vias = [(round(x,2), round(y,2), round(math.hypot(x-y1p[0], y-y1p[1]),2)) for x,y in gnd_vias if math.hypot(x-y1p[0], y-y1p[1]) < 4.5]
print("GND vias within 4.5mm of Y1:", sorted(near_y1_vias, key=lambda x: x[2]))

print("\n=== 2. SWD (J7) & ENCODER (J5, J6, U4, U5, U7-U9) ===")
for ref in ("J7", "J5", "J6", "U4", "U5", "U7", "U8", "U9"):
    fp = b.FindFootprintByReference(ref)
    if fp:
        p = fp.GetPosition()
        print(f"  {ref:3s} pos=({to_mm(p.x):5.2f},{to_mm(p.y):5.2f}) rot={fp.GetOrientationDegrees()}")
for ref in ("U4", "U5"):
    fp = b.FindFootprintByReference(ref)
    for p in fp.Pads():
        if p.GetNetname() == "GND":
            px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
            nv = min(gnd_vias, key=lambda g: math.hypot(g[0]-px, g[1]-py))
            print(f"  {ref}.{p.GetNumber()} GND ({px:.2f},{py:.2f}) -> nearest GND via ({nv[0]:.2f},{nv[1]:.2f}) d={math.hypot(nv[0]-px, nv[1]-py):.2f}mm")

for net in ("Net-(J7-Pin_2)", "Net-(J7-Pin_3)", "Net-(J7-Pin_4)",
            "Net-(U3-PB3)", "Net-(U3-PB4)", "Net-(U3-PB5)", "Net-(U3-PB6)", "Net-(U3-PB7)",
            "Net-(U3-PA4)", "Net-(U3-PA5)", "Net-(U3-PA6)",
            "Net-(U3-PA11)", "Net-(U3-PA12)"):
    dl, nv = net_len_by_layer(net)
    if dl:
        print(f"  {net:18s}: tot={sum(dl.values()):5.1f}mm { {k:round(v,1) for k,v in dl.items()} } vias={nv}")

print("\n=== 3. CSA RC FILTERS (SOA/SOB/SOC -> ISENSE_A/B/C) ===")
for fp in b.GetFootprints():
    ref = fp.GetReference()
    nets = {p.GetNetname() for p in fp.Pads()}
    if any(k in n for n in nets for k in ("ISENSE_", "Net-(U2-SOA)", "Net-(U2-SOB)", "Net-(U2-SOC)")):
        if ref not in ("U2", "U3") and not ref.startswith("TP"):
            pos = fp.GetPosition()
            print(f"  {ref:4s} ({fp.GetValue():8s}) pos=({to_mm(pos.x):5.2f},{to_mm(pos.y):5.2f}) nets={sorted(nets)}")

for net_k in ("ISENSE_A", "ISENSE_B", "ISENSE_C"):
    full_n = [t["net"] for l in LAY for t in G["layers"][l]["tracks"] if t["net"].endswith("/"+net_k)]
    if full_n:
        n = full_n[0]
        dl, nv = net_len_by_layer(n)
        print(f"  track {net_k:10s}: tot={sum(dl.values()):5.1f}mm { {k:round(v,1) for k,v in dl.items()} } vias={nv}")

print("\n=== 4. DRV8323 (U2) DECOUPLING & CHARGE PUMP CAPS ===")
for ref in ("C10", "C11", "C12", "C13", "C14", "C15", "C16", "C17", "C18"):
    fp = b.FindFootprintByReference(ref)
    if not fp: continue
    pos = fp.GetPosition()
    pinfo = [(p.GetNumber(), p.GetNetname(), round(to_mm(p.GetPosition().x),2), round(to_mm(p.GetPosition().y),2)) for p in fp.Pads()]
    print(f"  {ref:4s} ({fp.GetValue():10s}) pos=({to_mm(pos.x):5.2f},{to_mm(pos.y):5.2f}) pads={pinfo}")

print("\n=== 5. CAN BUS DIFF PAIRS (ISO SIDE) ===")
can_nets = sorted({t["net"] for l in LAY for t in G["layers"][l]["tracks"] if any(k in t["net"] for k in ("CAN", "JP1", "JP2", "JP3", "JP4", "J8", "J9", "U6", "D6"))})
for cn in can_nets:
    dl, nv = net_len_by_layer(cn)
    if dl:
        print(f"  {cn:24s}: tot={sum(dl.values()):5.1f}mm { {k:round(v,1) for k,v in dl.items()} } vias={nv}")
