import pcbnew, math, sys
sys.path.insert(0, "review/r1203/work_layout_signal")
from graph import *
import numpy as np
from shapely.geometry import LineString, Polygon, Point
from shapely.ops import unary_union

b = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
to_mm = pcbnew.ToMM

def pad_info(ref, num):
    fp = b.FindFootprintByReference(ref)
    p = fp.FindPadByNumber(str(num))
    return p.GetNetname(), (to_mm(p.GetPosition().x), to_mm(p.GetPosition().y))

def net_track_stats(net):
    by_l = {l: 0.0 for l in LAY}
    widths = set()
    vias = [v for v in G["vias"] if v["net"] == net]
    for l in LAY:
        for t in G["layers"][l]["tracks"]:
            if t["net"] == net:
                by_l[l] += math.hypot(t["x2"]-t["x1"], t["y2"]-t["y1"])
                widths.add(round(t["w"], 3))
    return by_l, sorted(widths), len(vias)

phases = [
    ("A", dict(gh=8, sh=9, gl=10, sp=11, rgh="R44", rgl="R45", d="D7", qh="Q1", ql="Q2", sh_pad="J2")),
    ("B", dict(gh=17, sh=16, gl=15, sp=14, rgh="R46", rgl="R47", d="D8", qh="Q3", ql="Q4", sh_pad="J3")),
    ("C", dict(gh=18, sh=19, gl=20, sp=21, rgh="R48", rgl="R49", d="D9", qh="Q5", ql="Q6", sh_pad="J4")),
]

print("=== GATE RESISTORS (R44-R49) & CLAMP DIODES (D7-D9) TOPOLOGY ===")
for ph, d in phases:
    rgh1_n, rgh1_xy = pad_info(d["rgh"], 1)
    rgh2_n, rgh2_xy = pad_info(d["rgh"], 2)
    rgl1_n, rgl1_xy = pad_info(d["rgl"], 1)
    rgl2_n, rgl2_xy = pad_info(d["rgl"], 2)
    dk_n, dk_xy = pad_info(d["d"], 1)
    da_n, da_xy = pad_info(d["d"], 2)
    u_gh_n, u_gh_xy = pad_info("U2", d["gh"])
    u_gl_n, u_gl_xy = pad_info("U2", d["gl"])
    qh_g_n, qh_g_xy = pad_info(d["qh"], 4)
    ql_g_n, ql_g_xy = pad_info(d["ql"], 4)
    print(f"\n--- Phase {ph} ---")
    print(f"  GH: U2.{d['gh']}({u_gh_n}) -> {d['rgh']}.1({rgh1_n}) / .2({rgh2_n}) -> {d['qh']}.4({qh_g_n})")
    print(f"  GL: U2.{d['gl']}({u_gl_n}) -> {d['d']}.1({dk_n})/.2({da_n}) ; {d['rgl']}.1({rgl1_n}) / .2({rgl2_n}) -> {d['ql']}.4({ql_g_n})")
    # Check lengths of each net
    for label, net in [("GH_drv", u_gh_n), ("GH_fet", qh_g_n), ("GL_drv", u_gl_n), ("GL_fet", ql_g_n)]:
        by_l, ws, nv = net_track_stats(net)
        tot = sum(by_l.values())
        lstr = " ".join(f"{l}:{v:.1f}" for l, v in by_l.items() if v > 0.05)
        print(f"    {label:7s} [{net:15s}]: tot={tot:5.1f}mm ({lstr}) w={ws} vias={nv}")

    # Check SHx narrow track tap point
    sh_n, u_sh_xy = pad_info("U2", d["sh"])
    sh_trks = []
    for l in LAY:
        for t in G["layers"][l]["tracks"]:
            if t["net"] == sh_n and t["w"] <= 0.5:
                sh_trks.append((l, t["x1"], t["y1"], t["x2"], t["y2"], t["w"]))
    sh_len = sum(math.hypot(t[3]-t[1], t[4]-t[2]) for t in sh_trks)
    # Find endpoint with largest Y (closest to FET/SW)
    pts = [(t[0], t[1], t[2]) for t in sh_trks] + [(t[0], t[3], t[4]) for t in sh_trks]
    tap = max(pts, key=lambda p: p[2])
    qh_s_xy = pad_info(d["qh"], 1)[1]
    ql_d_xy = pad_info(d["ql"], 5)[1]
    print(f"  SH [{sh_n}]: narrow_tracks_len={sh_len:.1f}mm, tap=({tap[0]} {tap[1]:.2f},{tap[2]:.2f}) | Q_H.S1=({qh_s_xy[0]:.2f},{qh_s_xy[1]:.2f}) Q_L.D=({ql_d_xy[0]:.2f},{ql_d_xy[1]:.2f})")

print("\n=== GLx vs SPx PAIR ANALYSIS ===")
for ph, d in phases:
    # Build combined GL path (GL_drv + GL_fet) and SP path
    u_gl_n, u_gl_xy = pad_info("U2", d["gl"])
    ql_g_n, ql_g_xy = pad_info(d["ql"], 4)
    sp_n, u_sp_xy = pad_info("U2", d["sp"])
    
    gl_lines = {l: [] for l in LAY}
    for net in (u_gl_n, ql_g_n):
        for l in LAY:
            for t in G["layers"][l]["tracks"]:
                if t["net"] == net:
                    gl_lines[l].append(LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]))
    sp_lines = {l: [] for l in LAY}
    for l in LAY:
        for t in G["layers"][l]["tracks"]:
            if t["net"] == sp_n:
                sp_lines[l].append(LineString([(t["x1"], t["y1"]), (t["x2"], t["y2"])]))
    
    # Sample GL tracks (all layers, XY projection) and measure XY distance to SP tracks
    sp_xy = unary_union([ls for v in sp_lines.values() for ls in v])
    seps_xy = []
    same_layer_len = 0.0
    diff_layer_len = 0.0
    for l in LAY:
        sp_same = unary_union(sp_lines[l]) if sp_lines[l] else None
        for ls in gl_lines[l]:
            L = ls.length
            n = max(1, int(L / 0.25))
            for k in range(n):
                pt = ls.interpolate((k + 0.5) / n, normalized=True)
                d_xy = sp_xy.distance(pt)
                seps_xy.append((d_xy, L / n))
                if sp_same and sp_same.distance(pt) < 2.0:
                    same_layer_len += L / n
                else:
                    diff_layer_len += L / n
    arr = np.array([s[0] for s in seps_xy])
    w = np.array([s[1] for s in seps_xy])
    print(f"  Phase {ph} GL->SP XY sep: wmean={np.sum(arr*w)/np.sum(w):.2f}mm median={np.median(arr):.2f}mm max={arr.max():.2f}mm | len>2mm: {w[arr>2.0].sum():.1f}/{w.sum():.1f}mm | same-layer<2mm: {same_layer_len:.1f}mm")
