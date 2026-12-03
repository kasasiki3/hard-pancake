import pcbnew, math
from collections import defaultdict

b = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
to_mm = pcbnew.ToMM

print("=== STACKUP / LAYERS ===")
ds = b.GetDesignSettings()
print("Copper layer count:", ds.GetCopperLayerCount())

print("\n=== U2 (DRV8323RH) GND / POWER PINS & VIAS ===")
u2 = b.FindFootprintByReference("U2")
u2_pos = u2.GetPosition()
print(f"U2 center: ({to_mm(u2_pos.x):.2f}, {to_mm(u2_pos.y):.2f}), rot={u2.GetOrientationDegrees()}")
vias = [t for t in b.GetTracks() if isinstance(t, pcbnew.PCB_VIA)]
tracks = [t for t in b.GetTracks() if not isinstance(t, pcbnew.PCB_VIA)]

for pad in u2.Pads():
    num = pad.GetNumber()
    net = pad.GetNetname()
    p = pad.GetPosition()
    sz = pad.GetSize()
    if net in ("GND", "VBUS", "+3V3", "Net-(U2-DVDD)", "Net-(U2-VCP)", "Net-(U2-BUCK_SW)", "Net-(D3-K)") or num in ("49", "27", "28", "7", "23", "35", "37", "38", "39", "40", "41", "42", "43", "44", "45", "46", "47", "48"):
        print(f"  U2.{num:2s} net={net:20s} pos=({to_mm(p.x):5.2f},{to_mm(p.y):5.2f}) size=({to_mm(sz.x):.2f}x{to_mm(sz.y):.2f})")

# Vias inside or near U2 EP (within 3.5mm of U2 center)
u2_vias = []
for v in vias:
    vp = v.GetPosition()
    dx = to_mm(vp.x - u2_pos.x)
    dy = to_mm(vp.y - u2_pos.y)
    if abs(dx) <= 4.0 and abs(dy) <= 4.0:
        u2_vias.append((v.GetNetname(), to_mm(vp.x), to_mm(vp.y), to_mm(v.GetWidth(pcbnew.F_Cu)), to_mm(v.GetDrillValue()), dx, dy))
print(f"Vias within +-4mm of U2 center ({len(u2_vias)}):")
for net, x, y, w, d, dx, dy in sorted(u2_vias):
    in_ep = abs(dx) <= 2.575 and abs(dy) <= 2.575
    print(f"  net={net:15s} ({x:5.2f},{y:5.2f}) dxy=({dx:+5.2f},{dy:+5.2f}) od={w:.2f} drill={d:.2f} in_EP={in_ep}")

print("\n=== U3 (STM32G474) GND / POWER PINS & NEAREST GND VIAS ===")
u3 = b.FindFootprintByReference("U3")
u3_pos = u3.GetPosition()
print(f"U3 center: ({to_mm(u3_pos.x):.2f}, {to_mm(u3_pos.y):.2f}), rot={u3.GetOrientationDegrees()}")
gnd_vias = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y), to_mm(v.GetWidth(pcbnew.F_Cu)), to_mm(v.GetDrillValue())) for v in vias if v.GetNetname() == "GND"]
for pad in u3.Pads():
    net = pad.GetNetname()
    if net in ("GND", "+3V3"):
        p = pad.GetPosition()
        px, py = to_mm(p.x), to_mm(p.y)
        nearest = min(gnd_vias, key=lambda g: math.hypot(g[0]-px, g[1]-py))
        dist = math.hypot(nearest[0]-px, nearest[1]-py)
        print(f"  U3.{pad.GetNumber():2s} net={net:6s} ({px:5.2f},{py:5.2f}) nearest_GND_via=({nearest[0]:.2f},{nearest[1]:.2f}) dist={dist:.2f}mm")

u3_gnd_vias = [g for g in gnd_vias if abs(g[0]-to_mm(u3_pos.x)) <= 5.0 and abs(g[1]-to_mm(u3_pos.y)) <= 5.0]
print(f"GND vias within +-5mm of U3 center: {len(u3_gnd_vias)}")
for g in sorted(u3_gnd_vias):
    print(f"  ({g[0]:5.2f},{g[1]:5.2f}) od={g[2]:.2f} drill={g[3]:.2f}")

print("\n=== GND_ISO VIAS & PADS ===")
iso_vias = [(to_mm(v.GetPosition().x), to_mm(v.GetPosition().y), to_mm(v.GetWidth(pcbnew.F_Cu)), to_mm(v.GetDrillValue())) for v in vias if v.GetNetname() == "GND_ISO"]
print(f"Total GND_ISO vias: {len(iso_vias)}")
for iv in sorted(iso_vias):
    print(f"  via ({iv[0]:5.2f},{iv[1]:5.2f}) od={iv[2]:.2f} drill={iv[3]:.2f}")

print("GND_ISO pads and nearest GND_ISO via:")
for fp in b.GetFootprints():
    for pad in fp.Pads():
        if pad.GetNetname() == "GND_ISO":
            px, py = to_mm(pad.GetPosition().x), to_mm(pad.GetPosition().y)
            nearest = min(iso_vias, key=lambda g: math.hypot(g[0]-px, g[1]-py))
            dist = math.hypot(nearest[0]-px, nearest[1]-py)
            print(f"  {fp.GetReference()}.{pad.GetNumber():2s} ({px:5.2f},{py:5.2f}) attr={pad.GetAttribute()} nearest_via=({nearest[0]:.2f},{nearest[1]:.2f}) dist={dist:.2f}mm")
