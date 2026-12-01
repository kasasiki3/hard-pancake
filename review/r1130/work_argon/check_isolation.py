import pcbnew
import math

b = pcbnew.LoadBoard('kicad/pancake.kicad_pcb')

# Inspect all zones and rule areas
print("=== Zones and Rule Areas ===")
for z in b.Zones():
    name = z.GetZoneName()
    net = z.GetNetname()
    layers = [b.GetLayerName(l) for l in z.GetLayerSet().Seq()]
    is_rule = z.GetIsRuleArea()
    bbox = z.GetBoundingBox()
    x1, y1 = pcbnew.ToMM(bbox.GetLeft()), pcbnew.ToMM(bbox.GetTop())
    x2, y2 = pcbnew.ToMM(bbox.GetRight()), pcbnew.ToMM(bbox.GetBottom())
    print(f"Zone net='{net}' name='{name}' rule={is_rule} layers={layers} bbox=({x1:.2f},{y1:.2f})..({x2:.2f},{y2:.2f})")

# Classify nets into Isolated (Secondary) vs Primary
iso_nets = {'GND_ISO', 'Net-(U10-IN)', 'Net-(U10-OUT)', 'Net-(JP1-A)', 'Net-(JP1-B)', 'Net-(JP2-A)', 'Net-(JP2-B)', 'Net-(JP3-A)', 'Net-(JP3-B)', 'Net-(JP4-A)', 'Net-(JP4-B)', 'Net-(C44-Pad1)'}

# Collect all copper primitives (pads, tracks, vias) for ISO vs Primary
iso_items = []
pri_items = []

for fp in b.GetFootprints():
    ref = fp.GetReference()
    for p in fp.Pads():
        net = p.GetNetname()
        if not net or net.startswith('unconnected-'):
            continue
        pos = p.GetPosition()
        sz = p.GetSize()
        # Approximate pad bounding box
        rot = p.GetOrientation().AsDegrees()
        w, h = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
        if abs(rot % 180 - 90) < 1:
            w, h = h, w
        cx, cy = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
        item = ('PAD', f"{ref}.{p.GetNumber()}", net, cx, cy, w/2, h/2)
        if net in iso_nets:
            iso_items.append(item)
        else:
            pri_items.append(item)

for t in b.GetTracks():
    net = t.GetNetname()
    if not net:
        continue
    if isinstance(t, pcbnew.PCB_VIA):
        cx, cy = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
        r = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2
        item = ('VIA', f"Via({cx:.2f},{cy:.2f})", net, cx, cy, r, r)
    else:
        sx, sy = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
        ex, ey = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
        r = pcbnew.ToMM(t.GetWidth()) / 2
        layer = t.GetLayerName()
        item = ('TRACK', f"Track[{layer}]({sx:.2f},{sy:.2f})->({ex:.2f},{ey:.2f})", net, sx, sy, ex, ey, r)
    if net in iso_nets:
        iso_items.append(item)
    else:
        pri_items.append(item)

def seg_point_dist(sx, sy, ex, ey, px, py):
    dx, dy = ex - sx, ey - sy
    if dx == 0 and dy == 0:
        return math.hypot(px - sx, py - sy)
    t = max(0.0, min(1.0, ((px - sx)*dx + (py - sy)*dy) / (dx*dx + dy*dy)))
    return math.hypot(px - (sx + t*dx), py - (sy + t*dy))

def item_points(it):
    if it[0] in ('PAD', 'VIA'):
        _, desc, net, cx, cy, rx, ry = it
        # sample 9 points on bbox
        pts = [(cx+dx, cy+dy, 0.0) for dx in (-rx, 0, rx) for dy in (-ry, 0, ry)]
        return desc, net, pts
    else:
        _, desc, net, sx, sy, ex, ey, r = it
        # sample 11 points along segment
        pts = [(sx + (ex-sx)*i/10.0, sy + (ey-sy)*i/10.0, r) for i in range(11)]
        return desc, net, pts

min_pairs = []
for iso in iso_items:
    idesc, inet, ipts = item_points(iso)
    for pri in pri_items:
        pdesc, pnet, ppts = item_points(pri)
        dmin = 999.0
        for (ix, iy, ir) in ipts:
            for (px, py, pr) in ppts:
                d = math.hypot(ix - px, iy - py) - ir - pr
                if d < dmin:
                    dmin = d
        if dmin < 4.0:
            min_pairs.append((dmin, inet, idesc, pnet, pdesc))

min_pairs.sort()
print(f"\n=== Isolated vs Primary pairs with clearance < 4.0 mm (Total: {len(min_pairs)}) ===")
for d, inet, idesc, pnet, pdesc in min_pairs[:30]:
    print(f"  {d:.3f} mm : [ISO {inet}] {idesc}  <-->  [PRI {pnet}] {pdesc}")
