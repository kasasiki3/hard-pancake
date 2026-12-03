import sys, math
sys.path.insert(0, "review/r1203/work_layout_signal")
from lib import *
from collections import defaultdict

cu = build()
adj = {"F": "In1", "B": "In2"}

def ref_at(l, x, y):
    pt = Point(x, y)
    for n, g in cu[l].items():
        if g.contains(pt) or g.distance(pt) < 1e-6:
            return n
    return "VOID"

print("=== 1. SPC (B.Cu) VOID & SNC/SNA (B.Cu) VBUS DETAILS ===")
for net in ("Net-(U2-SPA)", "Net-(U2-SNA)", "Net-(U2-SPB)", "Net-(U2-SNB)", "Net-(U2-SPC)", "Net-(U2-SNC)"):
    print(f"\n--- {net} ---")
    for l in ("F", "B"):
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
                    refs[ref_at(adj[l], x, y)] += L / k
                non_gnd = {rk: round(rv, 2) for rk, rv in refs.items() if rk not in ("GND", net)}
                if non_gnd or (net == "Net-(U2-SPA)" and l == "F"):
                    print(f"  {l} ({t['x1']:5.2f},{t['y1']:5.2f})->({t['x2']:5.2f},{t['y2']:5.2f}) L={L:5.2f} | {adj[l]} non-GND: {non_gnd}")

print("\n=== 2. PARALLEL / CLOSE PROXIMITY TO HIGH dV/dt NODES ===")
# Check parallel length within 0.5mm and 1.0mm for key victim-aggressor pairs on same layer
def track_lines(net, layer):
    return [LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]) for t in G["layers"][layer]["tracks"] if t["net"] == net]

pairs = [
    ("Net-(U2-SOC)", "Net-(J4-Pin_1)", "F", "SOC vs phC(SHC)"),
    ("Net-(U2-SOB)", "Net-(J4-Pin_1)", "F", "SOB vs phC(SHC)"),
    ("Net-(U2-SPB)", "Net-(J3-Pin_1)", "B", "SPB vs phB(SHB)"),
    ("Net-(U2-SNA)", "Net-(J2-Pin_1)", "B", "SNA vs phA(SHA)"),
    ("Net-(U2-SPA)", "Net-(J2-Pin_1)", "F", "SPA vs phA(SHA)"),
    ("Net-(U2-SPA)", "Net-(J2-Pin_1)", "B", "SPA vs phA(SHA)"),
    ("Net-(U2-SPC)", "Net-(J4-Pin_1)", "F", "SPC vs phC(SHC)"),
    ("Net-(U2-SNC)", "Net-(J4-Pin_1)", "F", "SNC vs phC(SHC)"),
    ("Net-(U2-SNC)", "VBUS", "B", "SNC vs VBUS"),
    ("Net-(U2-SNB)", "VBUS", "B", "SNB vs VBUS"),
    ("Net-(U2-SNA)", "VBUS", "B", "SNA vs VBUS"),
]
# Add PA6 vs ISENSE_B
isense_nets = {}
for l in ("F", "B"):
    for t in G["layers"][l]["tracks"]:
        for k in ("ISENSE_A", "ISENSE_B", "ISENSE_C", "VBUS_SENSE", "NTC_A", "NTC_B", "NTC_SENSE"):
            if t["net"].endswith("/" + k):
                isense_nets[k] = t["net"]

if "ISENSE_B" in isense_nets:
    pairs.append((isense_nets["ISENSE_B"], "Net-(U3-PA6)", "F", "ISENSE_B vs PA6(ENC2_A)"))
    pairs.append((isense_nets["ISENSE_B"], "Net-(U3-PA6)", "B", "ISENSE_B vs PA6(ENC2_A)"))

for vnet, anet, l, desc in pairs:
    if anet not in cu[l]: continue
    ag = cu[l][anet]
    vls = track_lines(vnet, l)
    if not vls: continue
    d_min = 999.0
    len_05 = 0.0
    len_10 = 0.0
    pts_close = []
    for ls in vls:
        L = ls.length
        n = max(1, int(L / 0.2))
        for i in range(n):
            pt = ls.interpolate((i + 0.5) / n, normalized=True)
            d = ag.distance(pt)
            if d < d_min: d_min = d
            if d <= 0.6:
                len_05 += L / n
                pts_close.append((round(pt.x, 1), round(pt.y, 1)))
            if d <= 1.1:
                len_10 += L / n
    if d_min < 2.0:
        bbox = ""
        if pts_close:
            xs = [p[0] for p in pts_close]; ys = [p[1] for p in pts_close]
            bbox = f"region=({min(xs)},{min(ys)})-({max(xs)},{max(ys)})"
        print(f"  {desc:26s} [{l}]: min_edge_dist={max(0, d_min-0.1):.2f}mm (ctr {d_min:.2f}mm) | len<=0.5mm:{len_05:4.1f}mm len<=1.0mm:{len_10:4.1f}mm {bbox}")

print("\n=== 3. DIRECT ADJACENT-LAYER OVERLAP (F<->In1, B<->In2) WITH AGGRESSORS ===")
# Directly adjacent layers have only ~0.1-0.2mm prepreg (high capacitance!)
aggrs = {
    "phA": "Net-(J2-Pin_1)", "phB": "Net-(J3-Pin_1)", "phC": "Net-(J4-Pin_1)",
    "buckSW": "Net-(D3-K)", "VBUS": "VBUS", "CPH": "Net-(U2-CPH)", "CPL": "Net-(U2-CPL)",
    "BATT-": "Net-(J1-Pin_2)"
}
# Check ALL signal nets for adjacent-layer overlap with aggressors
POW = {"GND", "VBUS", "+3V3", "+5V", "GND_ISO", "Net-(J1-Pin_2)", "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)"}
sig_nets = sorted({t["net"] for l in ("F", "B") for t in G["layers"][l]["tracks"] if t["net"] not in POW and t["w"] <= 0.5})

adj_hits = []
for snet in sig_nets:
    for lv, la in (("F", "In1"), ("B", "In2")):
        gs = [LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(t["w"]/2) for t in G["layers"][lv]["tracks"] if t["net"] == snet]
        if not gs: continue
        vg = unary_union(gs)
        for aname, anet in aggrs.items():
            if anet == snet or anet not in cu[la]: continue
            ov = vg.intersection(cu[la][anet]).area
            if ov >= 0.1:
                adj_hits.append((ov, snet, lv, aname, la))

for ov, snet, lv, aname, la in sorted(adj_hits, reverse=True)[:25]:
    print(f"  {snet:32s} [{lv}] over {aname:7s} [{la}]: area = {ov:5.2f} mm2")

print("\n=== 4. F<->B (THROUGH-BOARD) OVERLAP WITH HIGH-dV/dt (buckSW, phA/B/C, CPH) ===")
fb_hits = []
for snet in sig_nets:
    for lv, la in (("F", "B"), ("B", "F")):
        gs = [LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]).buffer(t["w"]/2) for t in G["layers"][lv]["tracks"] if t["net"] == snet]
        if not gs: continue
        vg = unary_union(gs)
        for aname in ("buckSW", "phA", "phB", "phC", "CPH"):
            anet = aggrs[aname]
            if anet == snet or anet not in cu[la]: continue
            ov = vg.intersection(cu[la][anet]).area
            if ov >= 0.05:
                fb_hits.append((ov, snet, lv, aname, la))

for ov, snet, lv, aname, la in sorted(fb_hits, reverse=True)[:20]:
    print(f"  {snet:32s} [{lv}] vs {aname:7s} [{la}]: area = {ov:5.2f} mm2")
