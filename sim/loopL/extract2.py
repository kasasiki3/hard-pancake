"""extract.py の改訂: 電力の面（VBUS・GND・SW・SP・スナバ）は格子、配線（ゲート・検出・SHxの線など）は線分のまま入れ、
DRV（U2）の下までのGND（4層）も含めて、DRVのピン（GHx・SHx・GLx・SPx・SNx・GND）までの端子インダクタンス行列を出す。
配線は0.25mm以下に刻み、各片をx・yの階段にする。使い方: python sim/loopL/extract2.py A [格子mm]"""
import json, sys, time
import numpy as np
import shapely
from shapely.geometry import Polygon, box, Point
from shapely.ops import unary_union
sys.path.insert(0, "sim/loopL")
from peec import Net, solve

ZL = {"F.Cu": 0.0, "In1.Cu": -0.245, "In2.Cu": -1.345, "B.Cu": -1.59}   # JLC 4層1.6mm（プリプレグ0.2104mm、コア1.065mm、銅1oz）の銅の中心
TCU = 0.035
BODY = {"C_0805_2012Metric": (1.25, .85), "C_1210_3225Metric": (2.5, 2.0), "C_0603_1608Metric": (.8, .8),
        "R_1206_3216Metric": (1.6, .55), "RLM25_Shunt_Pad3.1x4.0mm": (3.2, .6)}
GNDPINS = ["2", "27", "29", "35", "43", "49"]
PH = {
    "A": dict(hs="Q1", ls="Q2", c45=("C45", "C60"), sh="R11", cin=("C20", "C19"), el=("C1",), snh=("R31", "C51"), snl=("R32", "C52"),
              ntp="NT1", ntn="NT2", mot="J2", bat=True, dcl="D7", pin=dict(GH="8", SH="9", GL="10", SP="11", SN="12"),
              sw="Net-(J2-Pin_1)", sp="Net-(C45-Pad2)", gh="Net-(Q1-G)", gl="Net-(D7-K)", spx="Net-(U2-SPA)", snx="Net-(U2-SNA)",
              win=(5, 36, 37, 72), cor=(18, 48)),
    "B": dict(hs="Q3", ls="Q4", c45=("C46", "C61"), sh="R13", cin=("C23", "C22"), el=("C1", "C2"), snh=("R33", "C53"), snl=("R34", "C54"),
              ntp="NT3", ntn="NT4", mot="J3", bat=False, dcl="D8", pin=dict(GH="17", SH="16", GL="15", SP="14", SN="13"),
              sw="Net-(J3-Pin_1)", sp="Net-(C46-Pad2)", gh="Net-(Q3-G)", gl="Net-(D8-K)", spx="Net-(U2-SPB)", snx="Net-(U2-SNB)",
              win=(26, 54, 37, 72), cor=(30, 52)),
    "C": dict(hs="Q5", ls="Q6", c45=("C47", "C62"), sh="R15", cin=("C26", "C25"), el=("C2", "C3"), snh=("R35", "C55"), snl=("R36", "C56"),
              ntp="NT5", ntn="NT6", mot="J4", bat=False, dcl="D9", pin=dict(GH="18", SH="19", GL="20", SP="21", SN="22"),
              sw="Net-(J4-Pin_1)", sp="Net-(C47-Pad2)", gh="Net-(Q5-G)", gl="Net-(D9-K)", spx="Net-(U2-SPC)", snx="Net-(U2-SNC)",
              win=(44, 72, 37, 72), cor=(40, 66)),
}
CY0 = 18.0
TRACE_ALL = {"Net-(Q1-G)", "Net-(Q3-G)", "Net-(Q5-G)", "Net-(D7-K)", "Net-(D8-K)", "Net-(D9-K)"} | {"Net-(U2-%s)" % s for s in ("SPA", "SNA", "SPB", "SNB", "SPC", "SNC")}


def main(ph, pitch):
    t0 = time.time()
    P = PH[ph]
    D = json.load(open("sim/loopL/copper.json", encoding="utf-8"))
    fpinfo = json.load(open("sim/loopL/footprints.json", encoding="utf-8"))
    sn1, sn2 = [[p["net"] for p in D["pads"] if p["ref"] == r and p["num"] == "2"][0] for r in (P["snh"][0], P["snl"][0])]
    RASTER = {"VBUS", "GND", P["sw"], P["sp"], sn1, sn2}
    TRACE = RASTER | {P["gh"], P["gl"], P["spx"], P["snx"]}
    wx0, wx1, wy0, wy1 = P["win"]; cx0, cx1 = P["cor"]
    W = box(wx0, wy0, wx1, wy1); COR = box(cx0, CY0, cx1, wy0 + 1e-6); REG = W.union(COR)
    x0, x1, y0, y1 = min(wx0, cx0), max(wx1, cx1), CY0, wy1
    xs = np.arange(x0 + pitch / 2, x1, pitch); ys = np.arange(y0 + pitch / 2, y1, pitch)
    GX, GY = np.meshgrid(xs, ys, indexing="ij")
    n = Net(); grid = {}
    merges = []
    # 面: 窓は電力のネット全部、通路はGNDだけ（4層）
    for ln, z in ZL.items():
        for net, pl in D["copper"][ln].items():
            # 相の電力ネット以外の面（他の相・+3V3・GND_ISO 等）は、端子の無い導体（渦電流だけ）として入れる
            if net not in RASTER and not net.startswith("Net-(C") and net not in TRACE_ALL:
                pass
            elif net not in RASTER:
                continue
            g0 = unary_union([Polygon(p[0], p[1:]).buffer(0) for p in pl if len(p[0]) > 2])
            g = g0.intersection(W)
            if net not in RASTER or net in ("GND", "VBUS"):   # 通路は面を全部（DRVの下のIn2はVBUS等。ゲート・検出線の影の電流が流れる）
                g = g.union(g0.intersection(COR))
            if g.is_empty:
                continue
            for i, j in zip(*np.where(shapely.contains_xy(g, GX, GY))):
                grid[ln, i, j] = n.node(xs[i], ys[j], z, net)
        for (l2, i, j), k in list(grid.items()):
            if l2 == ln:
                for di, dj in ((1, 0), (0, 1)):
                    q = grid.get((ln, i + di, j + dj))
                    if q is not None and n.netof[q] == n.netof[k]:
                        n.seg(k, q, pitch, TCU)
    cell = lambda x, y: (int((x - x0) // pitch), int((y - y0) // pitch))
    # 配線: 0.25mm以下に刻んで階段に。節点は座標で共有
    tn = {}

    def tnode(ln, x, y, net):
        key = (ln, round(x, 4), round(y, 4))
        if key not in tn:
            tn[key] = n.node(x, y, ZL[ln], net)
            g = grid.get((ln,) + cell(x, y))
            if g is not None and n.netof[g] == net:
                merges.append([tn[key], g])
        return tn[key]
    ntr = 0
    for t in D["tracks"]:
        # 相の信号線（ゲート・検出・SW）は窓の外へ少しはみ出しても全部入れる。VBUS・GNDの細い線は窓の中だけ
        if t["net"] not in TRACE or (t["net"] in ("VBUS", "GND") and not REG.contains(Point((t["x1"] + t["x2"]) / 2, (t["y1"] + t["y2"]) / 2))):
            continue
        L = np.hypot(t["x2"] - t["x1"], t["y2"] - t["y1"]); m = max(1, int(np.ceil(L / 0.25)))
        pts = [(t["x1"] + (t["x2"] - t["x1"]) * s / m, t["y1"] + (t["y2"] - t["y1"]) * s / m) for s in range(m + 1)]
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            a = tnode(t["layer"], xa, ya, t["net"]); b = tnode(t["layer"], xb, yb, t["net"])
            if abs(xb - xa) > 1e-6 and abs(yb - ya) > 1e-6:
                c = n.node(xb, ya, ZL[t["layer"]], t["net"]); n.seg(a, c, t["w"], TCU); n.seg(c, b, t["w"], TCU)
            else:
                n.seg(a, b, t["w"], TCU)
        ntr += 1
    tkeys = list(tn.items())
    # 端点がずれて重なっている配線（幅の中で接続）や T 字のつなぎを、同じ層・ネットの 0.15mm 以内の節点どうしで同電位にする
    from scipy.spatial import cKDTree
    grp = {}
    for (ln, tx, ty), k in tkeys:
        grp.setdefault((ln, n.netof[k]), []).append((tx, ty, k))
    for v in grp.values():
        a = np.array([(x, y) for x, y, _ in v])
        for i, j in cKDTree(a).query_pairs(0.15):
            merges.append([v[i][2], v[j][2]])

    def near_trace(ln, x, y, net, r):
        best = None
        for (l2, tx, ty), k in tkeys:
            if l2 == ln and n.netof[k] == net:
                d = np.hypot(tx - x, ty - y)
                if d <= r and (best is None or d < best[0]):
                    best = (d, k)
        return best[1] if best else None
    # ビア
    VIAJ = []; nv = 0
    for v in D["vias"]:
        if v["net"] not in TRACE or (v["net"] in ("VBUS", "GND") and not REG.contains(Point(v["x"], v["y"]))):
            continue
        i, j = cell(v["x"], v["y"])
        hits = []
        for ln in ZL:
            k = near_trace(ln, v["x"], v["y"], v["net"], max(v["d"] / 2, .2))
            if k is None and (ln, i, j) in grid and n.netof[grid[ln, i, j]] == v["net"]:
                k = grid[ln, i, j]
            if k is not None:
                hits.append(k)
        for a, b in zip(hits, hits[1:]):
            k1 = n.node(v["x"], v["y"], n.nodes[a][2], v["net"]); k2 = n.node(v["x"], v["y"], n.nodes[b][2], v["net"])
            dv = min(v["drill"] + TCU, .6)   # 太い貫通穴は細い管で代用（短く太い管どうしの式が破綻するため）
            n.seg(k1, k2, dv, dv, tube=True)
            merges += [[k1, a], [k2, b]]; nv += 1
    pads = {}
    for p in D["pads"]:
        pads.setdefault((p["ref"], p["num"]), []).append(p)

    def padnodes(ref, num):
        out, p0 = [], None
        for p in pads[ref, num]:
            p0 = p0 or p
            g = unary_union([Polygon(q[0], q[1:]).buffer(0) for q in p["poly"]])
            ks = [k for (ln, i, j), k in grid.items() if ln == p["layer"] and n.netof[k] == p["net"] and g.contains(Point(xs[i], ys[j]))]
            ks += [k for (ln, tx, ty), k in tkeys if ln == p["layer"] and n.netof[k] == p["net"] and g.buffer(.01).contains(Point(tx, ty))]
            if not ks:
                ks = [n.node(p["x"], p["y"], ZL[p["layer"]], p["net"])]
            out += ks
        return out, p0

    terms, tnet = {}, {}

    def term(name, ks, net):
        terms[name] = terms.get(name, []) + ks; tnet.setdefault(name, net)

    def padterm(name, ref, nums):
        for u in nums:
            k, p = padnodes(ref, u); term(name, k, p["net"])

    def two(ref):
        # 2端子部品: 胴を半分ずつの2本の棒にして真ん中で切る。端子 ref.a（パッド1側）・ref.b（パッド2側）
        k1, p1 = padnodes(ref, "1"); k2, p2 = padnodes(ref, "2")
        w, hb = BODY[fpinfo[ref]]
        zb = TCU / 2 + 0.05 + hb / 2
        r1 = n.node(p1["x"], p1["y"], 0.0, p1["net"]); r2 = n.node(p2["x"], p2["y"], 0.0, p2["net"])
        a1 = n.node(p1["x"], p1["y"], zb, p1["net"]); a2 = n.node(p2["x"], p2["y"], zb, p2["net"])
        n.seg(r1, a1, min(w, .6), 0, tube=True); n.seg(r2, a2, min(w, .6), 0, tube=True)
        xm, ym = (p1["x"] + p2["x"]) / 2, (p1["y"] + p2["y"]) / 2
        ma = n.node(xm, ym, zb, p1["net"]); mb = n.node(xm, ym, zb, p2["net"])
        n.seg(a1, ma, w, hb); n.seg(a2, mb, w, hb)
        merges.append(k1 + [r1]); merges.append(k2 + [r2])
        term(ref + ".a", [ma], p1["net"]); term(ref + ".b", [mb], p2["net"])

    hs, ls, U = P["hs"], P["ls"], "U2"
    padterm(hs + ".D", hs, ["5"]); padterm(hs + ".S", hs, ["1", "2", "3"]); padterm(hs + ".G", hs, ["4"])
    padterm(ls + ".D", ls, ["5"]); padterm(ls + ".S", ls, ["1", "2", "3"]); padterm(ls + ".G", ls, ["4"])
    for c in P["c45"] + (P["sh"],) + P["cin"] + P["snh"] + P["snl"]:
        two(c)
    for c in P["el"]:
        padterm(c + ".1", c, ["1"]); padterm(c + ".2", c, ["2"])
    # ネットタイは両側のパッドを同電位に（SP面とSPx線、GND面とSNx線）
    padterm(P["ntp"], P["ntp"], ["1", "2"]); padterm(P["ntn"], P["ntn"], ["1", "2"])
    padterm(P["mot"] + ".1", P["mot"], ["1"])
    padterm(P["dcl"] + ".K", P["dcl"], ["1"]); padterm(P["dcl"] + ".A", P["dcl"], ["2"])
    for k, num in P["pin"].items():
        padterm("U2." + k, U, [num])
    padterm("U2.GND", U, [g for g in GNDPINS if (U, g) in pads])
    if P["bat"]:
        padterm("J1.1", "J1", ["1"]); padterm("Q7.S", "Q7", ["1", "2", "3"])
    refs = {"VBUS": hs + ".D", "GND": P["ntn"], P["sw"]: ls + ".D", P["sp"]: P["ntp"], P["gh"]: "U2.GH", P["gl"]: "U2.GL",
            sn1: P["snh"][0] + ".b", sn2: P["snl"][0] + ".b"}
    merges += VIAJ
    print("節点 %d 枝 %d 配線 %d ビア %d 端子 %d  (%.1fs)" % (len(n.nodes), len(n.segs), ntr, nv, len(terms), time.time() - t0), flush=True)
    names, L = solve(n, terms, refs, merges)
    out = dict(phase=ph, pitch=pitch, names=names, net={k: tnet[k] for k in names}, ref=solve.termref, refs=refs, L_nH=L.tolist())
    json.dump(out, open("sim/loopL/L2_%s_%g.json" % (ph, pitch), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("完了 %.1fs" % (time.time() - t0))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 0.5)
