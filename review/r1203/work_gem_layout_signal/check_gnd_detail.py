import pcbnew, math, sys
sys.path.insert(0, "review/r1203/work_layout_signal")
from lib import *

b = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
to_mm = pcbnew.ToMM

print("=== U2 EP (Pad 49) THERMAL VIAS / PADS DETAIL ===")
u2 = b.FindFootprintByReference("U2")
th_pads = [p for p in u2.Pads() if p.GetNumber() == "49" and p.GetDrillSize().x > 0]
smd_pads = [p for p in u2.Pads() if p.GetNumber() == "49" and p.GetDrillSize().x == 0]
print(f"U2.49 SMD pads: {len(smd_pads)}, TH pads: {len(th_pads)}")
for p in smd_pads:
    print(f"  SMD: pos=({to_mm(p.GetPosition().x):.2f},{to_mm(p.GetPosition().y):.2f}) size=({to_mm(p.GetSize().x):.2f}x{to_mm(p.GetSize().y):.2f}) layers={p.GetLayerSet().CuStack()}")
if th_pads:
    p0 = th_pads[0]
    print(f"  TH sample: size=({to_mm(p0.GetSize().x):.2f}x{to_mm(p0.GetSize().y):.2f}) drill={to_mm(p0.GetDrillSize().x):.2f}mm attr={p0.GetAttribute()}")

# Check how U2 GND pins (2, 27, 29, 35, 43) connect to GND / EP
print("\n=== U2 GND PINS CONNECTION CHECK ===")
for pnum in ("2", "27", "29", "35", "43"):
    p = u2.FindPadByNumber(pnum)
    px, py = to_mm(p.GetPosition().x), to_mm(p.GetPosition().y)
    # Find tracks touching this pad
    t_touch = []
    for t in G["layers"]["F"]["tracks"]:
        if t["net"] == "GND":
            ls = LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])
            if ls.distance(Point(px, py)) < 0.6:
                t_touch.append((round(t["x1"],2), round(t["y1"],2), round(t["x2"],2), round(t["y2"],2), t["w"]))
    # Find nearest GND via (excluding U2.49 TH pads)
    v_near = min(G["vias"], key=lambda v: math.hypot(v["x"]-px, v["y"]-py) if v["net"]=="GND" else 1e9)
    vd = math.hypot(v_near["x"]-px, v_near["y"]-py)
    print(f"  U2.{pnum:2s} ({px:5.2f},{py:5.2f}): nearest_GND_via=({v_near['x']:.2f},{v_near['y']:.2f}) d={vd:.2f}mm | F.Cu GND tracks near={len(t_touch)} {t_touch[:3]}")

print("\n=== PA11 / PA12 EXACT PATHS & ADJACENT LAYER ===")
cu = build()
adj = {"F": "In1", "B": "In2"}
def ref_at(l, x, y):
    pt = Point(x, y)
    for n, g in cu[l].items():
        if g.contains(pt) or g.distance(pt) < 1e-6:
            return n
    return "VOID"

for net in ("Net-(U3-PA11)", "Net-(U3-PA12)"):
    print(f"\n--- {net} ---")
    for l in ("F", "B"):
        for t in G["layers"][l]["tracks"]:
            if t["net"] == net:
                L = math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"])
                if L < 0.2: continue
                mx, my = (t["x1"]+t["x2"])/2, (t["y1"]+t["y2"])/2
                r1 = ref_at(adj[l], t["x1"], t["y1"])
                rm = ref_at(adj[l], mx, my)
                r2 = ref_at(adj[l], t["x2"], t["y2"])
                print(f"  {l} ({t['x1']:5.2f},{t['y1']:5.2f})->({t['x2']:5.2f},{t['y2']:5.2f}) L={L:4.1f} w={t['w']} | {adj[l]}: {r1} / {rm} / {r2}")

print("\n=== GND_ISO F.Cu ISLANDS & PATHS FROM C41/C43/D6/U10/U6 ===")
for l in ("F", "In1", "In2", "B"):
    zs = [z for z in G["layers"][l]["zones"] if z["net"] == "GND_ISO"]
    polys = [zpoly(p) for z in zs for p in z["polys"]]
    u = unary_union(polys) if polys else None
    comps = [] if u is None else ([u] if isinstance(u, Polygon) else list(u.geoms))
    print(f"Layer {l} GND_ISO components: {len(comps)}")
    for i, c in enumerate(comps):
        b0 = c.bounds
        vs = [v for v in G["vias"] if v["net"] == "GND_ISO" and c.intersects(Point(v["x"], v["y"]).buffer(v["d"]/2))]
        ps = [f"{p['ref']}.{p['num']}" for p in G["pads"] if p["net"] == "GND_ISO" and l in p["polys"] and c.intersects(Polygon(p["polys"][l]).buffer(0))]
        print(f"  comp#{i}: area={c.area:6.1f} bbox=({b0[0]:.1f},{b0[1]:.1f})-({b0[2]:.1f},{b0[3]:.1f}) vias={len(vs)} pads={ps}")
