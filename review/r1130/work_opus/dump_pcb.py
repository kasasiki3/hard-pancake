# Dump zones, vias, tracks, footprints from the board for review
import pcbnew, sys, collections
B = pcbnew.LoadBoard(sys.argv[1])
mm = lambda v: v/1e6
print("== design settings")
ds = B.GetDesignSettings()
print("min track", mm(ds.m_TrackMinWidth), "min via", mm(ds.m_ViasMinSize), "min drill", mm(ds.m_MinThroughDrill), "min clearance", mm(ds.m_MinClearance), "hole-to-hole", mm(ds.m_HoleToHoleMin), "copper-edge", mm(ds.m_CopperEdgeClearance), "min annular", mm(ds.m_ViasMinAnnularWidth))
print("== zones")
for z in B.Zones():
    lays = [B.GetLayerName(l) for l in z.GetLayerSet().Seq()]
    bb = z.GetBoundingBox()
    try:
        fa = z.GetFilledArea()/1e12
    except Exception:
        fa = -1
    print(f"{z.GetNetname():28s} {','.join(lays):24s} pri={z.GetAssignedPriority()} clr={mm(z.GetLocalClearance() or 0):.2f} minw={mm(z.GetMinThickness()):.2f} pad={z.GetPadConnection()} th_gap={mm(z.GetThermalReliefGap()):.2f} spoke={mm(z.GetThermalReliefSpokeWidth()):.2f} bbox=({mm(bb.GetX()):.1f},{mm(bb.GetY()):.1f})-({mm(bb.GetRight()):.1f},{mm(bb.GetBottom()):.1f}) filled={fa:.1f}mm2 keepout={z.GetIsRuleArea()}")
print("== vias")
vc = collections.Counter()
for t in B.GetTracks():
    if t.GetClass() == "PCB_VIA":
        vc[(t.GetNetname(), round(mm(t.GetDrill()),3), round(mm(t.GetWidth(pcbnew.F_Cu)),3))] += 1
for k, v in sorted(vc.items(), key=lambda x: -x[1]):
    print(v, k)
print("== tracks min width per net")
tw = collections.defaultdict(list)
for t in B.GetTracks():
    if t.GetClass() == "PCB_TRACK":
        tw[t.GetNetname()].append((mm(t.GetWidth()), B.GetLayerName(t.GetLayer()), mm(t.GetLength())))
for n, l in sorted(tw.items()):
    ws = collections.Counter(round(w,3) for w,_,_ in l)
    tot = sum(x[2] for x in l)
    print(f"{n:40s} n={len(l):4d} widths={dict(ws)} len={tot:.1f}")
