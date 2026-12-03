import sys; sys.path.insert(0, "review/r1203/work_layout_signal")
from lib import *
import math
from collections import defaultdict

cu = build()
adj = {"F": "In1", "B": "In2"}

def classify_pt(layer, x, y):
    p = Point(x, y)
    for n, g in cu[layer].items():
        if g.contains(p) or g.distance(p) < 1e-6:
            return n
    return "VOID"

# 1. Check critical signal return path plane splits / voids
critical_nets = [
    # High-speed / sensitive / gate / sense / CAN / XTAL / SWD / ENC
    "Net-(U3-PF0)", "Net-(U3-PF1)", # 16MHz XTAL
    "Net-(U3-PA11)", "Net-(U3-PA12)", # FDCAN1_RX / TX
    "Net-(J7-Pin_2)", "Net-(J7-Pin_3)", "Net-(J7-Pin_4)", # SWDIO, SWCLK, NRST
    "Net-(U2-SOA)", "Net-(U2-SOB)", "Net-(U2-SOC)",
    "Net-(U2-SPA)", "Net-(U2-SNA)", "Net-(U2-SPB)", "Net-(U2-SNB)", "Net-(U2-SPC)", "Net-(U2-SNC)",
    "Net-(U2-GHA)", "Net-(Q1-G)", "Net-(D7-K)", "Net-(Q2-G)",
    "Net-(U2-GHB)", "Net-(Q3-G)", "Net-(D8-K)", "Net-(Q4-G)",
    "Net-(U2-GHC)", "Net-(Q5-G)", "Net-(D9-K)", "Net-(Q6-G)",
    "Net-(JP1-A)", "Net-(JP1-B)", "Net-(JP2-A)", "Net-(JP2-B)",
    "Net-(JP3-A)", "Net-(JP3-B)", "Net-(JP4-A)", "Net-(JP4-B)",
    "Net-(U3-PB3)", "Net-(U3-PB4)", "Net-(U3-PB5)", "Net-(U3-PB6)", "Net-(U3-PB7)",
    "Net-(U3-PA4)", "Net-(U3-PA5)", "Net-(U3-PA6)",
]
# Add PWM and ISENSE nets dynamically
all_nets = set()
for l in ("F", "B"):
    for t in G["layers"][l]["tracks"]:
        n = t["net"]
        if any(k in n for k in ("PWM_", "ISENSE_", "VBUS_SENSE", "NTC_", "DRV_", "CAN", "ENC")):
            all_nets.add(n)
for n in sorted(all_nets):
    if n not in critical_nets:
        critical_nets.append(n)

print("=== RETURN PATH ANALYSIS FOR KEY SIGNALS ===")
for net in critical_nets:
    for l in ("F", "B"):
        trks = [t for t in G["layers"][l]["tracks"] if t["net"] == net]
        if not trks:
            continue
        tot = 0.0
        by_ref = defaultdict(float)
        transitions = []
        void_runs = []
        for t in trks:
            L = math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"])
            if L < 1e-4: continue
            k = max(1, int(math.ceil(L / 0.2)))
            prev = None
            for i in range(k):
                f = (i + 0.5) / k
                x = t["x1"] + (t["x2"] - t["x1"]) * f
                y = t["y1"] + (t["y2"] - t["y1"]) * f
                c = classify_pt(adj[l], x, y)
                by_ref[c] += L / k
                tot += L / k
                if prev is not None and c != prev:
                    transitions.append((round(x,1), round(y,1), prev, c))
                prev = c
        # Filter out trivial (same net via antipad < 0.8mm)
        non_gnd = sum(v for k, v in by_ref.items() if k not in ("GND", "GND_ISO", net))
        if non_gnd >= 0.8 or len([tr for tr in transitions if tr[2] != net and tr[3] != net]) >= 1:
            ref_str = ", ".join(f"{k}:{v:.1f}mm" for k, v in sorted(by_ref.items(), key=lambda x: -x[1]) if k != net)
            # Only show interesting transitions (plane-to-plane or void)
            tr_interesting = [f"({x},{y}):{a}->{b}" for x,y,a,b in transitions if a != net and b != net]
            print(f"{net:32s} [{l}->{adj[l]}] len={tot:5.1f}mm | {ref_str}")
            if tr_interesting:
                print(f"   splits({len(tr_interesting)}): " + " ; ".join(tr_interesting[:6]))

print("\n=== CHECK DEAD-END In2 GND ISLAND (33.9,41.0)-(43.4,52.3) ===")
for z in G["layers"]["In2"]["zones"]:
    if z["net"] == "GND":
        for p in z["polys"]:
            poly = zpoly(p)
            b = poly.bounds
            if 33.0 <= b[0] <= 35.0 and 40.0 <= b[1] <= 42.0:
                print(f"In2 GND zone poly: area={poly.area:.2f}mm2 bbox={tuple(round(x,2) for x in b)}")
                v_in = [v for v in G["vias"] if v["net"] == "GND" and poly.intersects(Point(v["x"], v["y"]).buffer(v["d"]/2))]
                print(f"  Connected GND vias ({len(v_in)}):", [(round(v["x"],2), round(v["y"],2)) for v in v_in])
                # Which B.Cu tracks run over this island?
                over = defaultdict(float)
                for t in G["layers"]["B"]["tracks"]:
                    ls = LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])])
                    inter = ls.intersection(poly)
                    if not inter.is_empty:
                        over[t["net"]] += inter.length
                print("  B.Cu tracks over this island:", {k: round(v,2) for k,v in sorted(over.items(), key=lambda x:-x[1])})
