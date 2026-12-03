import json, math
from shapely.geometry import Polygon, MultiPolygon, Point, LineString
from shapely.ops import unary_union
from collections import defaultdict

with open("review/r1203/work_layout_signal/geom.json") as f:
    G = json.load(f)

LAY = ["F", "In1", "In2", "B"]

# Build union of all copper (zones + tracks + pads) per (layer, net) to see true electrical connectivity on same layer
# Wait: better to union zones per (layer, net), split into connected polygons, and check if each polygon touches any via, pad (same layer), or track (same layer) of same net.
# Even better: union zones + tracks + pads per (layer, net) and see connected components that have 0 pads and 0 vias!

vias_by_net = defaultdict(list)
for v in G["vias"]:
    vias_by_net[v["net"]].append(Point(v["x"], v["y"]).buffer(v["d"]/2))

pads_by_ln = defaultdict(list)
for p in G["pads"]:
    for l, poly in p.get("polys", {}).items():
        if l in LAY and len(poly) >= 3:
            geom = Polygon(poly).buffer(0)
            pads_by_ln[(l, p["net"])].append((p["ref"], p["num"], geom, p["x"], p["y"]))

tracks_by_ln = defaultdict(list)
for l in LAY:
    for t in G["layers"][l]["tracks"]:
        g = LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(t["w"]/2)
        tracks_by_ln[(l, t["net"])].append(g)

zones_by_ln = defaultdict(list)
for l in LAY:
    for z in G["layers"][l]["zones"]:
        for poly in z["polys"]:
            ext, holes = poly[0], poly[1]
            if len(ext) >= 3:
                p = Polygon(ext, holes).buffer(0)
                if not p.is_empty:
                    zones_by_ln[(l, z["net"])].append(p)

print("=== TRUE ISOLATED / SINGLE-VIA COPPER ISLANDS (AFTER SAME-LAYER ZONE UNION) ===")
for l in LAY:
    nets = sorted({n for (ll, n) in zones_by_ln if ll == l})
    for net in nets:
        z_union = unary_union(zones_by_ln[(l, net)])
        # Also include tracks of same layer & net to see if track bridges zone polygons
        t_list = tracks_by_ln.get((l, net), [])
        p_list = [x[2] for x in pads_by_ln.get((l, net), [])]
        full = unary_union([z_union] + t_list) if t_list else z_union
        comps = [full] if isinstance(full, Polygon) else list(full.geoms)
        v_list = vias_by_net.get(net, [])
        for idx, c in enumerate(comps):
            if c.area < 0.05:
                continue
            nv = sum(1 for vg in v_list if c.intersects(vg))
            npad = sum(1 for _, _, pg, _, _ in pads_by_ln.get((l, net), []) if c.intersects(pg))
            ntrk = sum(1 for tg in t_list if c.intersects(tg))
            # Check if this component has zone area (not just a track)
            z_area = c.intersection(z_union).area
            if z_area < 0.05:
                continue
            b = c.bounds
            if nv == 0 and npad == 0:
                print(f"[ISOLATED 0-via 0-pad] {l:3s} {net:20s} area={z_area:6.2f}mm2 bbox=({b[0]:.1f},{b[1]:.1f})-({b[2]:.1f},{b[3]:.1f}) trks={ntrk}")
            elif nv + npad == 1 and z_area >= 1.5 and net in ("GND", "GND_ISO", "VBUS", "+3V3"):
                print(f"[DEAD-END 1-conn]      {l:3s} {net:20s} area={z_area:6.2f}mm2 bbox=({b[0]:.1f},{b[1]:.1f})-({b[2]:.1f},{b[3]:.1f}) vias={nv} pads={npad}")
