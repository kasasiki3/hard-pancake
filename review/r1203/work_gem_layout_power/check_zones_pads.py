# -*- coding: utf-8 -*-
import os, math
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
b = pcbnew.LoadBoard(PCB_PATH)
MM = 1e-6

print("Enum values:")
for name in ["ZONE_CONNECTION_INHERITED", "ZONE_CONNECTION_NONE", "ZONE_CONNECTION_THERMAL", "ZONE_CONNECTION_FULL", "ZONE_CONNECTION_THT_THERMAL"]:
    print(f"  {name} = {getattr(pcbnew, name, None)}")

# Check each power pad's actual zone connection on each copper layer
POWER_REFS = ["J1", "J2", "J3", "J4", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7",
              "R11", "R13", "R15", "C1", "C2", "C3",
              "C45", "C46", "C47", "C60", "C61", "C62",
              "C19", "C20", "C22", "C23", "C25", "C26", "D1"]

print("\n=== CHECK PAD ZONE CONNECTIONS ===")
# For each pad, find which zones on the same net overlap its bbox on each layer, and check if the filled polygon has a thermal relief cutout around the pad!
zones = list(b.Zones())
layers_cu = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]

def pad_zone_overlap(pad, layer):
    net = pad.GetNetname()
    pbb = pad.GetBoundingBox()
    hits = []
    for idx, z in enumerate(zones):
        if z.GetNetname() != net: continue
        if not z.GetLayerSet().Contains(layer): continue
        zbb = z.GetBoundingBox()
        if zbb.Intersects(pbb):
            pconn = int(z.GetPadConnection())
            hits.append((idx, z.GetAssignedPriority(), pconn))
    hits.sort(key=lambda x: -x[1])
    return hits

for ref in POWER_REFS:
    fp = b.FindFootprintByReference(ref)
    if not fp: continue
    seen_nums = set()
    for pad in fp.Pads():
        num = pad.GetNumber()
        if ref in ["J2","J3","J4"] and pad.GetSize().x*MM < 5.0:
            continue # only main pad for motor
        if num in seen_nums: continue
        seen_nums.add(num)
        net = pad.GetNetname()
        if not net: continue
        lzc = int(pad.GetLocalZoneConnection())
        # Check layers pad exists on
        pad_layers = [l for l in layers_cu if pad.GetLayerSet().Contains(l)]
        info = []
        for l in pad_layers:
            hits = pad_zone_overlap(pad, l)
            # Also check actual copper fill coverage in a ring 0.12mm outside pad bbox
            # Wait: thermal gap is 0.25mm, so sampling at 0.12mm outside pad edge on 4 sides will show gap vs solid!
            pbb = pad.GetBoundingBox()
            cx, cy = (pbb.GetLeft()+pbb.GetRight())//2, (pbb.GetTop()+pbb.GetBottom())//2
            d = int(0.12 / MM)
            # Sample points around perimeter (12 points per side)
            pts = []
            for k in range(1, 10):
                fx = pbb.GetLeft() + (pbb.GetWidth()*k)//10
                fy = pbb.GetTop() + (pbb.GetHeight()*k)//10
                pts.append(pcbnew.VECTOR2I(fx, pbb.GetTop() - d))
                pts.append(pcbnew.VECTOR2I(fx, pbb.GetBottom() + d))
                pts.append(pcbnew.VECTOR2I(pbb.GetLeft() - d, fy))
                pts.append(pcbnew.VECTOR2I(pbb.GetRight() + d, fy))
            in_fill = 0
            for pt in pts:
                for idx, pr, pc in hits:
                    if zones[idx].HitTestFilledArea(l, pt):
                        in_fill += 1
                        break
            frac = in_fill / len(pts)
            top_hit = hits[0] if hits else None
            info.append(f"{b.GetLayerName(l)}:fill={frac:.2f}(z={top_hit})")
        # Print if any layer has low fill or thermal zone
        has_thermal_zone = any("z=(" in s and ", 1)" in s for s in info) or any("fill=0." in s and not "fill=0.9" in s and not "fill=1.0" in s for s in info)
        if has_thermal_zone or ref in ["J1","J2","J3","J4","C1","C2","C3","Q7","R11","R13","R15","D1","C19","C20","C22","C23","C25","C26","C45","C46","C47","C60","C61","C62"]:
            print(f"  {ref:3s}.{num:2s} ({net:<15s}) lzc={lzc} | " + " ; ".join(info))

print("\n=== CHECK MULTI-ISLAND ZONES ON POWER NETS ===")
power_nets = {'GND', 'Net-(C45-Pad2)', 'Net-(C46-Pad2)', 'Net-(C47-Pad2)', 'Net-(J1-Pin_2)', 'Net-(J2-Pin_1)', 'Net-(J3-Pin_1)', 'Net-(J4-Pin_1)', 'VBUS'}
for idx, z in enumerate(zones):
    net = z.GetNetname()
    if net not in power_nets: continue
    for l in z.GetLayerSet().Seq():
        fp = z.GetFilledPolysList(l)
        oc = fp.OutlineCount()
        if oc > 1:
            isl_info = []
            for k in range(oc):
                o = fp.Outline(k)
                a = o.Area() / 1e12
                h = sum(fp.Hole(k, j).Area() for j in range(fp.HoleCount(k))) / 1e12
                obb = o.BBox()
                isl_info.append(f"#{k}:area={a-h:.2f}mm2 bbox=({obb.GetLeft()*MM:.1f},{obb.GetTop()*MM:.1f})-({obb.GetRight()*MM:.1f},{obb.GetBottom()*MM:.1f})")
            print(f"  Z#{idx:02d} {net} on {b.GetLayerName(l)} (prio={z.GetAssignedPriority()}): {oc} outlines:")
            for s in isl_info:
                print(f"    {s}")
