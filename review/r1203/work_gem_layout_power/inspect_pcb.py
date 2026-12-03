# -*- coding: utf-8 -*-
import os, sys, json, math
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
b = pcbnew.LoadBoard(PCB_PATH)

MM = 1e-6

print("=== 1. BOARD INFO ===")
bb = b.GetBoardEdgesBoundingBox()
print(f"Board bbox: ({bb.GetLeft()*MM:.2f}, {bb.GetTop()*MM:.2f}) to ({bb.GetRight()*MM:.2f}, {bb.GetBottom()*MM:.2f}), size={bb.GetWidth()*MM:.2f}x{bb.GetHeight()*MM:.2f} mm")
print(f"Copper layers: {b.GetCopperLayerCount()}")

# Identify power nets
POWER_REFS = ["J1", "J2", "J3", "J4", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7",
              "R11", "R13", "R15", "C1", "C2", "C3",
              "C45", "C46", "C47", "C60", "C61", "C62",
              "C19", "C20", "C21", "C22", "C23", "C24", "C25", "C26", "D1"]

print("\n=== 2. POWER FOOTPRINTS & PADS ===")
power_nets = set()
for ref in POWER_REFS:
    fp = b.FindFootprintByReference(ref)
    if not fp:
        print(f"  {ref}: NOT FOUND")
        continue
    pos = fp.GetPosition()
    rot = fp.GetOrientationDegrees()
    layer = b.GetLayerName(fp.GetLayer())
    print(f"  {ref} ({fp.GetValue()}) @ ({pos.x*MM:.2f}, {pos.y*MM:.2f}) rot={rot:.1f} layer={layer} fp={fp.GetFPID().GetLibItemName()}")
    for pad in fp.Pads():
        net = pad.GetNetname()
        if ref in ["J1","J2","J3","J4","Q1","Q2","Q3","Q4","Q5","Q6","Q7","R11","R13","R15","C1","C2","C3","C45","C46","C47","C60","C61","C62"]:
            if pad.GetNumber() not in ["4"] or ref not in ["Q1","Q2","Q3","Q4","Q5","Q6","Q7"]:
                power_nets.add(net)
        ppos = pad.GetPosition()
        sz = pad.GetSize()
        dr = pad.GetDrillSize()
        zc = pad.GetLocalZoneConnection()
        zc_str = {int(pcbnew.ZONE_CONNECTION_INHERITED):"INHERIT", int(pcbnew.ZONE_CONNECTION_NONE):"NONE", int(pcbnew.ZONE_CONNECTION_THERMAL):"THERMAL", int(pcbnew.ZONE_CONNECTION_FULL):"SOLID", int(pcbnew.ZONE_CONNECTION_THT_THERMAL):"THT_THERMAL"}.get(int(zc), str(zc))
        if ref in ["J1","J2","J3","J4","Q1","Q2","Q3","Q4","Q5","Q6","Q7","R11","R13","R15","C1","C2","C3","C45","C46","C47","C60","C61","C62"]:
            print(f"    pad {pad.GetNumber():>2s} net={net:<18s} pos=({ppos.x*MM:6.2f},{ppos.y*MM:6.2f}) sz={sz.x*MM:.2f}x{sz.y*MM:.2f} dr={dr.x*MM:.2f}x{dr.y*MM:.2f} zc={zc_str}")

print("\nPower nets:", sorted(power_nets))

print("\n=== 3. ZONES ON POWER NETS (AND ALL PRIORITY/THERMAL) ===")
zones = list(b.Zones())
print(f"Total zones: {len(zones)}")
for idx, z in enumerate(zones):
    net = z.GetNetname()
    if net not in power_nets and not z.GetIsRuleArea():
        continue
    layers = [b.GetLayerName(l) for l in z.GetLayerSet().Seq()]
    prio = z.GetAssignedPriority()
    pconn = int(z.GetPadConnection())
    pconn_str = {int(pcbnew.ZONE_CONNECTION_INHERITED):"INHERIT", int(pcbnew.ZONE_CONNECTION_NONE):"NONE", int(pcbnew.ZONE_CONNECTION_THERMAL):"THERMAL", int(pcbnew.ZONE_CONNECTION_FULL):"SOLID", int(pcbnew.ZONE_CONNECTION_THT_THERMAL):"THT_THERMAL"}.get(pconn, str(pconn))
    tw = z.GetThermalReliefSpokeWidth()*MM
    tg = z.GetThermalReliefGap()*MM
    clr = z.GetLocalClearance()*MM
    mw = z.GetMinThickness()*MM
    isl = int(z.GetIslandRemovalMode())
    areas = []
    outlines_cnt = []
    for l in z.GetLayerSet().Seq():
        fp = z.GetFilledPolysList(l)
        oc = fp.OutlineCount()
        a = sum(fp.Outline(k).Area() for k in range(oc))
        h = sum(fp.Hole(k, j).Area() for k in range(oc) for j in range(fp.HoleCount(k)))
        areas.append((b.GetLayerName(l), (a-h)/1e12, oc))
    zb = z.GetBoundingBox()
    print(f"  Z#{idx:02d} net={net:<18s} prio={prio} conn={pconn_str:<11s} spoke={tw:.2f} gap={tg:.2f} clr={clr:.2f} minW={mw:.2f} isl={isl} bbox=({zb.GetLeft()*MM:.1f},{zb.GetTop()*MM:.1f})-({zb.GetRight()*MM:.1f},{zb.GetBottom()*MM:.1f}) filled={areas}")

print("\n=== 4. VIAS ON POWER NETS ===")
via_counts = {}
via_drills = {}
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        net = t.GetNetname()
        if net in power_nets:
            via_counts[net] = via_counts.get(net, 0) + 1
            dr = round(t.GetDrillValue()*MM, 3)
            w = round(t.GetWidth(pcbnew.F_Cu)*MM, 3)
            via_drills.setdefault(net, {})[(dr, w)] = via_drills.get(net, {}).get((dr, w), 0) + 1
for net in sorted(via_counts):
    print(f"  {net:<18s}: {via_counts[net]:3d} vias, (drill,dia): {via_drills[net]}")

print("\n=== 5. ZONE REFILL DIFF CHECK ===")
def zone_areas(board):
    d = {}
    for i, z in enumerate(board.Zones()):
        for l in z.GetLayerSet().Seq():
            fp = z.GetFilledPolysList(l)
            oc = fp.OutlineCount()
            a = sum(fp.Outline(k).Area() for k in range(oc))
            h = sum(fp.Hole(k, j).Area() for k in range(oc) for j in range(fp.HoleCount(k)))
            d[(i, z.GetNetname(), board.GetLayerName(l))] = ((a-h)/1e12, oc)
    return d

before = zone_areas(b)
filler = pcbnew.ZONE_FILLER(b)
filler.Fill(b.Zones())
after = zone_areas(b)
diffs = 0
for k in before:
    a0, c0 = before[k]
    a1, c1 = after[k]
    if abs(a0 - a1) > 0.05 or c0 != c1:
        diffs += 1
        print(f"  DIFF {k}: before={a0:.2f}mm2 (cnt={c0}) -> after={a1:.2f}mm2 (cnt={c1})")
print(f"Total zone refill diffs (>0.05mm2 or island count change): {diffs}")
