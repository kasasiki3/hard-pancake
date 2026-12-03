import pcbnew, math, collections

b = pcbnew.LoadBoard(r"C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/kicad/pancake.kicad_pcb")
mm = pcbnew.ToMM

fps = {f.GetReference(): f for f in b.GetFootprints()}

def pad_pos(ref, num):
    for p in fps[ref].Pads():
        if p.GetNumber() == str(num):
            pt = p.GetPosition()
            return (mm(pt.x), mm(pt.y))
    return None

def dist(a, c):
    return math.hypot(a[0]-c[0], a[1]-c[1])

print("=== 1. Key Power Components Positions ===")
for ref in ["J1", "Q7", "D1", "D10", "R40", "C1", "C2", "C3", "U2", "C12", "C13", "C14", "C15", "C16", "C17", "C10", "C11", "D3", "L1", "C18", "R9", "R10", "R39", "D2", "U1", "C4", "C5", "U10", "C43", "C41", "C42", "U6", "C39", "C40", "U7", "U8", "U9", "C48", "U4", "C49", "J5", "U5", "C50", "J6"]:
    if ref in fps:
        f = fps[ref]
        p = f.GetPosition()
        print(f"{ref:4s} ({f.GetValue():15s}) @ ({mm(p.x):5.1f}, {mm(p.y):5.1f}) rot={f.GetOrientationDegrees():5.1f} layer={f.GetLayerName()}")

print("\n=== 2. Buck Regulator Hot Loop & Key Distances ===")
pairs = [
    ("U2", "47", "C14", "1", "VIN-C14(2.2uF)"),
    ("U2", "47", "C13", "1", "VIN-C13(10uF)"),
    ("U2", "6",  "C12", "1", "VM-C12(100nF)"),
    ("U2", "45", "D3",  "1", "SW-D3.K"),
    ("U2", "45", "L1",  "1", "SW-L1.1"),
    ("D3", "1",  "L1",  "1", "D3.K-L1.1"),
    ("D3", "2",  "U2",  "43", "D3.A-BGND"),
    ("D3", "2",  "C14", "2", "D3.A-C14.GND"),
    ("C14","2",  "U2",  "43", "C14.GND-BGND"),
    ("L1", "2",  "C18", "1", "L1.2-C18(22uF)"),
    ("C18","2",  "D3",  "2", "C18.GND-D3.A"),
    ("U2", "1",  "R9",  "2", "FB-R9"),
    ("U2", "1",  "R10", "1", "FB-R10"),
    ("U2", "44", "C17", "1", "CB-C17"),
    ("U2", "45", "C17", "2", "SW-C17"),
    ("J1", "1",  "D1",  "1", "XT60+-D1.K(TVS)"),
    ("Q7", "1",  "D1",  "2", "Q7.S-D1.A(TVS)"),
    ("Q7", "4",  "D10", "1", "Q7.G-D10.K"),
    ("Q7", "4",  "R40", "2", "Q7.G-R40"),
]
for r1, p1, r2, p2, label in pairs:
    a, c = pad_pos(r1, p1), pad_pos(r2, p2)
    if a and c:
        print(f"{label:18s}: {r1}.{p1}({a[0]:.1f},{a[1]:.1f}) <-> {r2}.{p2}({c[0]:.1f},{c[1]:.1f}) = {dist(a,c):.2f} mm")

print("\n=== 3. Tracks & Vias for Selected Power Nets ===")
target_nets = ["+5V", "Net-(U1-EN)", "Net-(D3-K)", "Net-(U2-FB)", "Net-(U10-IN)", "Net-(U10-OUT)", "Net-(D10-K)", "Net-(U2-DVDD)", "Net-(U2-VCP)", "/制御 (MCU・CAN・エンコーダ)/SWD_5V"]
for net in target_nets:
    tracks = [t for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() != "PCB_VIA"]
    vias = [t for t in b.GetTracks() if t.GetNetname() == net and t.GetClass() == "PCB_VIA"]
    widths = sorted(set(round(mm(t.GetWidth()), 3) for t in tracks))
    tot_len = sum(mm(t.GetLength()) for t in tracks)
    via_info = [(round(mm(v.GetPosition().x),1), round(mm(v.GetPosition().y),1), round(mm(v.GetDrillValue()),2)) for v in vias]
    print(f"{net:35s}: segs={len(tracks):2d} len={tot_len:5.1f}mm widths={widths} vias={len(vias)} {via_info[:5]}")

print("\n=== 4. Vias near D1 (TVS), D3 (SS16), C14, C18, U10 (L78M05), U1 (RT9013) ===")
all_vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
for ref, padn in [("D1","1"),("D1","2"),("D3","2"),("C14","2"),("C18","2"),("U10","2"),("U1","2"),("C4","2"),("C5","2"),("U2","43"),("U2","49")]:
    pt = pad_pos(ref, padn)
    if not pt: continue
    net = [p.GetNetname() for p in fps[ref].Pads() if p.GetNumber()==padn][0]
    near_v = []
    for v in all_vias:
        if v.GetNetname() == net:
            vp = (mm(v.GetPosition().x), mm(v.GetPosition().y))
            d = dist(pt, vp)
            if d < 5.0:
                near_v.append((round(d,2), round(mm(v.GetDrillValue()),2), round(vp[0],1), round(vp[1],1)))
    near_v.sort()
    print(f"{ref}.{padn} ({net:10s}) @ ({pt[0]:.1f},{pt[1]:.1f}): {len(near_v)} vias <5mm -> {near_v[:6]}")

print("\n=== 5. U10 (L78M05) Tab & Pads Details ===")
for p in fps["U10"].Pads():
    pt = p.GetPosition()
    sz = p.GetSize()
    print(f"U10 pad {p.GetNumber()} net={p.GetNetname()} pos=({mm(pt.x):.2f},{mm(pt.y):.2f}) size=({mm(sz.x):.2f}x{mm(sz.y):.2f}) thermal={p.GetZoneConnection()}")

print("\n=== 6. Check FB net proximity to SW net ===")
fb_tracks = [t for t in b.GetTracks() if t.GetNetname() == "Net-(U2-FB)" and t.GetClass() != "PCB_VIA"]
sw_tracks = [t for t in b.GetTracks() if t.GetNetname() == "Net-(D3-K)" and t.GetClass() != "PCB_VIA"]
for t in fb_tracks:
    s, e = t.GetStart(), t.GetEnd()
    print(f"FB track ({t.GetLayerName()}): ({mm(s.x):.2f},{mm(s.y):.2f})->({mm(e.x):.2f},{mm(e.y):.2f}) w={mm(t.GetWidth()):.2f}")
for t in sw_tracks:
    s, e = t.GetStart(), t.GetEnd()
    print(f"SW track ({t.GetLayerName()}): ({mm(s.x):.2f},{mm(s.y):.2f})->({mm(e.x):.2f},{mm(e.y):.2f}) w={mm(t.GetWidth()):.2f}")
