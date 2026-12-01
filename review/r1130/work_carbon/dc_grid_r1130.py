"""r1130基板（92x73mm、Q7追加後）の0.2mm銅箔格子生成＆全パワー経路DC抵抗・ビア電流・電位差ソルバ。
KiCad 10 同梱Pythonで実行する。出力はすべて review/r1130/work_carbon/ 内にのみ保存する。"""
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))
NPZ_PATH = os.path.join(OUT_DIR, "thermal_grid_r1130.npz")

def build_raster():
    import pcbnew
    import shapely
    from shapely.geometry import Polygon
    b = pcbnew.LoadBoard(PCB_PATH)
    S = 0.2
    bb = b.GetBoardEdgesBoundingBox()
    X0, Y0 = bb.GetLeft() / 1e6, bb.GetTop() / 1e6
    NX, NY = int(bb.GetWidth() / 1e6 / S) + 1, int(bb.GetHeight() / 1e6 / S) + 1
    LAY = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
    xs = X0 + (np.arange(NX) + 0.5) * S
    ys = Y0 + (np.arange(NY) + 0.5) * S

    def polys(ps):
        out = []
        for k in range(ps.OutlineCount()):
            o = ps.Outline(k)
            sh = Polygon([(o.CPoint(i).x / 1e6, o.CPoint(i).y / 1e6) for i in range(o.PointCount())],
                         [[(ps.Hole(k, h).CPoint(i).x / 1e6, ps.Hole(k, h).CPoint(i).y / 1e6) for i in range(ps.Hole(k, h).PointCount())]
                          for h in range(ps.HoleCount(k))])
            out.append(sh if sh.is_valid else shapely.make_valid(sh))
        return out

    def burn(grid, sh, val):
        x0, y0, x1, y1 = sh.bounds
        i0, i1 = max(0, int((x0 - X0) / S) - 1), min(NX, int((x1 - X0) / S) + 2)
        j0, j1 = max(0, int((y0 - Y0) / S) - 1), min(NY, int((y1 - Y0) / S) + 2)
        if i1 <= i0 or j1 <= j0:
            return
        gx, gy = np.meshgrid(xs[i0:i1], ys[j0:j1])
        m = shapely.contains_xy(sh, gx, gy)
        grid[j0:j1, i0:i1][m] = val

    net = np.zeros((4, NY, NX), np.int32)
    names = {}
    for li, l in enumerate(LAY):
        g = net[li]
        for z in b.Zones():
            if z.IsOnLayer(l) and z.GetNetCode() > 0 and not z.GetIsRuleArea():
                for sh in polys(z.GetFilledPolysList(l)):
                    burn(g, sh, z.GetNetCode())
                names[z.GetNetCode()] = z.GetNetname()
        for t in b.GetTracks():
            if t.IsOnLayer(l) and t.GetNetCode() > 0:
                ps = pcbnew.SHAPE_POLY_SET()
                t.TransformShapeToPolygon(ps, l, 0, 5000, pcbnew.ERROR_OUTSIDE)
                for sh in polys(ps):
                    burn(g, sh, t.GetNetCode())
                names[t.GetNetCode()] = t.GetNetname()
        for f in b.Footprints():
            for p in f.Pads():
                if p.IsOnLayer(l) and p.GetNetCode() > 0:
                    ps = pcbnew.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(ps, l, 0, 5000, pcbnew.ERROR_OUTSIDE)
                    for sh in polys(ps):
                        burn(g, sh, p.GetNetCode())
                    names[p.GetNetCode()] = p.GetNetname()

    vias = []
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            q = t.GetPosition()
            vias.append((q.x / 1e6, q.y / 1e6, t.GetDrillValue() / 1e6, t.GetNetCode()))
    for f in b.Footprints():
        for p in f.Pads():
            if p.GetDrillSizeX() and p.GetNetCode() > 0:
                q = p.GetPosition()
                vias.append((q.x / 1e6, q.y / 1e6, p.GetDrillSizeX() / 1e6, p.GetNetCode()))

    parts = {}
    for f in b.Footprints():
        r = f.GetReference()
        pads = []
        for p in f.Pads():
            bx = p.GetBoundingBox()
            pads.append(dict(num=p.GetNumber(), net=p.GetNetname(), code=p.GetNetCode(),
                             thru=bool(p.GetDrillSizeX() > 0),
                             box=(bx.GetLeft() / 1e6, bx.GetTop() / 1e6, bx.GetRight() / 1e6, bx.GetBottom() / 1e6)))
        q = f.GetPosition()
        parts[r] = dict(pos=(q.x / 1e6, q.y / 1e6), layer=f.GetLayerName(), val=f.GetValue(), pads=pads)

    np.savez_compressed(NPZ_PATH, net=net, vias=np.array(vias),
                        meta=np.array(json.dumps(dict(S=S, X0=X0, Y0=Y0, NX=NX, NY=NY, names=names, parts=parts))))
    print(f"Saved raster: {NX}x{NY}, vias={len(vias)}")

if "raster" in sys.argv:
    build_raster()
    sys.exit(0)

import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.sparse.csgraph import connected_components

SIG = 5.8e7
TDI = [0.21e-3, 1.065e-3, 0.21e-3]
TPL = 20e-6
RSH = 0.5e-3

d = np.load(NPZ_PATH)
m = json.loads(str(d["meta"]))
NET, VIAS, P = d["net"], d["vias"], m["parts"]
S, X0, Y0 = m["S"], m["X0"], m["Y0"]
L, NY, NX = NET.shape
CODE = {v: int(k) for k, v in m["names"].items()}

def cells_in(box, l, code):
    x0, y0, x1, y1 = box
    j0, j1 = max(0, int((y0 - Y0) / S)), min(NY, int((y1 - Y0) / S) + 1)
    i0, i1 = max(0, int((x0 - X0) / S)), min(NX, int((x1 - X0) / S) + 1)
    jj, ii = np.mgrid[j0:j1, i0:i1]
    mk = NET[l, j0:j1, i0:i1] == code
    return l * NY * NX + jj[mk] * NX + ii[mk]

def pad_cells(ref, nums, code, layers=None):
    out = []
    for num in (nums if isinstance(nums, (list, tuple)) else [nums]):
        p = [x for x in P[ref]["pads"] if x["num"] == num and x["code"] == code][0]
        ls = layers if layers is not None else (range(L) if p.get("thru") else [0])
        for l in ls:
            out.append(cells_in(p["box"], l, code))
    return np.unique(np.concatenate(out))

def build_net(code, tcu=(35e-6, 35e-6, 35e-6, 35e-6)):
    idx = np.arange(L * NY * NX).reshape(L, NY, NX)
    on = NET == code
    a_, b_, g_, isvia = [], [], [], []
    for l in range(L):
        for ax in (1, 2):
            n = NET.shape[ax]
            a = idx[l].take(range(0, n - 1), axis=ax - 1)
            b = idx[l].take(range(1, n), axis=ax - 1)
            mk = on[l].take(range(0, n - 1), axis=ax - 1) & on[l].take(range(1, n), axis=ax - 1)
            a_.append(a[mk]); b_.append(b[mk])
            g_.append(np.full(int(mk.sum()), SIG * tcu[l]))
            isvia.append(np.full(int(mk.sum()), -1))
    for k, (x, y, dr, vc) in enumerate(VIAS):
        if int(vc) != code:
            continue
        i, j = int((x - X0) / S), int((y - Y0) / S)
        ls = [l for l in range(L) if (NET[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
        for la, lb in zip(ls[:-1], ls[1:]):
            a_.append(np.array([idx[la, j, i]])); b_.append(np.array([idx[lb, j, i]]))
            g_.append(np.array([SIG * math.pi * dr * TPL / sum(TDI[la:lb])]))
            isvia.append(np.array([k]))
    a, b, g, iv = map(np.concatenate, (a_, b_, g_, isvia))
    nodes, inv = np.unique(np.concatenate([a, b]), return_inverse=True)
    ai, bi = inv[:a.size], inv[a.size:]
    n = nodes.size
    G = sp.csc_matrix((np.concatenate([-g, -g, g, g]),
                       (np.concatenate([ai, bi, ai, bi]), np.concatenate([bi, ai, ai, bi]))), shape=(n, n))
    pos = -np.ones(L * NY * NX, np.int64)
    pos[nodes] = np.arange(n)
    return G, pos, (ai, bi, g, iv)

def solve_net(G, pos, fixed, inj):
    fx = pos[fixed]; fx = fx[fx >= 0]
    n = G.shape[0]
    _, lab = connected_components(G, directed=False)
    main = lab == lab[fx[0]]
    q = np.zeros(n)
    for cells, cur in inj:
        c = pos[cells]; c = c[c >= 0]
        c = c[main[c]]
        q[c] += cur / len(c)
    keep = np.setdiff1d(np.where(main)[0], fx)
    V = np.full(n, np.nan)
    V[fx] = 0.0
    V[keep] = spl.spsolve(G[keep][:, keep].tocsc(), q[keep])
    return V

def max_via_current(V, meta_edges, scale=1.0, exclude_thru=True):
    ai, bi, g, iv = meta_edges
    cur = np.abs(g * (V[ai] - V[bi])) * scale
    vi = iv >= 0
    per = {}
    for k, c in zip(iv[vi], cur[vi]):
        if not np.isfinite(c):
            continue
        x, y, dr, _ = VIAS[int(k)]
        if exclude_thru and dr > 0.6:
            continue
        per[int(k)] = max(per.get(int(k), 0.0), float(c))
    if not per:
        return 0.0, (0, 0), {}
    kmax = max(per, key=per.get)
    return per[kmax], (VIAS[kmax][0], VIAS[kmax][1]), per

def vmean(V, pos, cells):
    c = pos[cells]; c = c[c >= 0]
    return float(np.nanmean(V[c]))

print("\n=== 1. Q7 (逆接保護) & BATT- 島 [Net-(J1-Pin_2)] 解析 ===")
c_bm = CODE["Net-(J1-Pin_2)"]
for label, tcu in [("1oz inner (指定)", (35e-6, 35e-6, 35e-6, 35e-6)),
                   ("0.5oz inner (JLC標準誤選択時)", (35e-6, 17.5e-6, 17.5e-6, 35e-6))]:
    G, pos, ed = build_net(c_bm, tcu)
    j1_2 = pad_cells("J1", "2", c_bm)
    q7_d = pad_cells("Q7", "5", c_bm)
    V = solve_net(G, pos, q7_d, [(j1_2, 1.0)])
    R = vmean(V, pos, j1_2)
    iv30, xy30, per = max_via_current(V, ed, 30.0)
    iv50, _, _ = max_via_current(V, ed, 50.0)
    top3 = sorted(((v*30, VIAS[k][0], VIAS[k][1], VIAS[k][2]) for k, v in per.items()), reverse=True)[:5]
    print(f"  [{label}] J1.2 -> Q7.D: R = {R*1e3:.3f} mOhm | max via @30A = {iv30:.2f}A, @50A = {iv50:.2f}A at ({xy30[0]:.2f},{xy30[1]:.2f})")
    print("    Top vias @30A:", [(round(a,2), round(x,2), round(y,2), round(dr,2)) for a,x,y,dr in top3])

print("\n=== 2. GND 経路 (Q7.S -> シャントGND端 / 電解GND端) 解析 ===")
c_gnd = CODE["GND"]
for label, tcu in [("1oz inner", (35e-6, 35e-6, 35e-6, 35e-6)),
                   ("0.5oz inner", (35e-6, 17.5e-6, 17.5e-6, 35e-6))]:
    G, pos, ed = build_net(c_gnd, tcu)
    q7_s = pad_cells("Q7", ("1","2","3"), c_gnd)
    for target, pnum in [("R11(A)", "2"), ("R13(B)", "2"), ("R15(C)", "2"), ("C1", "2"), ("C2", "2"), ("C3", "2")]:
        ref = target.split("(")[0]
        tc = pad_cells(ref, pnum, c_gnd)
        V = solve_net(G, pos, q7_s, [(tc, 1.0)])
        R = vmean(V, pos, tc)
        iv30, xy30, per = max_via_current(V, ed, 30.0)
        iv50, _, _ = max_via_current(V, ed, 50.0)
        print(f"  [{label}] {target:7s} -> Q7.S: R = {R*1e3:.3f} mOhm | max via @30A={iv30:.2f}A, @50A={iv50:.2f}A at ({xy30[0]:.2f},{xy30[1]:.2f})")
        if ref == "R11" and "1oz" in label:
            # Q7.S 直下のビアに流れる電流も個別確認
            q7s_vias = [(v*30, v*50, VIAS[k][0], VIAS[k][1]) for k, v in per.items() if VIAS[k][0] < 20 and VIAS[k][1] > 60]
            q7s_vias.sort(reverse=True)
            print("    Q7.S region vias (@30A, @50A, x, y):", [(round(a30,2), round(a50,2), round(x,2), round(y,2)) for a30,a50,x,y in q7s_vias[:10]])

print("\n=== 3. VBUS 経路 & VDRAIN (NT7) 誤差解析 ===")
c_vb = CODE["VBUS"]
for label, tcu in [("1oz inner", (35e-6, 35e-6, 35e-6, 35e-6)),
                   ("0.5oz inner", (35e-6, 17.5e-6, 17.5e-6, 35e-6))]:
    G, pos, ed = build_net(c_vb, tcu)
    j1_1 = pad_cells("J1", "1", c_vb)
    nt7 = pad_cells("NT7", "2", c_vb)
    for q in ("Q1", "Q3", "Q5"):
        qd = pad_cells(q, "5", c_vb)
        V = solve_net(G, pos, qd, [(j1_1, 1.0)])
        R = vmean(V, pos, j1_1)
        v_nt7 = vmean(V, pos, nt7) # qd=0V基準でのNT7電位 (1Aあたり)
        iv30, xy30, _ = max_via_current(V, ed, 30.0)
        print(f"  [{label}] J1.1 -> {q}.D: R={R*1e3:.3f} mOhm | V(NT7)-V({q}.D)={v_nt7*1e3:+.3f} mV/A (@50A: {v_nt7*50*1e3:+.1f}mV) | max via @30A={iv30:.2f}A at ({xy30[0]:.2f},{xy30[1]:.2f})")

print("\n=== 4. シャントケルビン誤差 (電極等電位モデル) ===")
Gg, posg, edg = build_net(c_gnd)
q7_s = pad_cells("Q7", ("1","2","3"), c_gnd)
def electrode(ref, num):
    cx, cy = P[ref]["pos"]
    p = [x for x in P[ref]["pads"] if x["num"] == num][0]
    x0, y0, x1, y1 = p["box"]
    side = 1 if (x0 + x1) / 2 > cx else -1
    ex0, ex1 = sorted((cx + side * 0.6, cx + side * 3.2))
    return (max(x0, ex0), y0, min(x1, ex1), y1), p["code"]

for ph, (r, lo, ntp, ntn) in {"A": ("R11", "Q2", "NT1", "NT2"), "B": ("R13", "Q4", "NT3", "NT4"), "C": ("R15", "Q6", "NT5", "NT6")}.items():
    e1, spc = electrode(r, "1")
    G, pos, _ = build_net(spc)
    src = pad_cells(lo, ("1","2","3"), spc)
    V = solve_net(G, pos, cells_in(e1, 0, spc), [(src, 1.0)])
    tp = [p for p in P[ntp]["pads"] if p["code"] == spc][0]["box"]
    e_sp = vmean(V, pos, cells_in(tp, 0, spc))
    e2, _ = electrode(r, "2")
    V = solve_net(Gg, posg, cells_in(e2, 0, c_gnd), [(q7_s, -1.0)])
    tn = [p for p in P[ntn]["pads"] if p["code"] == c_gnd][0]["box"]
    e_sn = -vmean(V, posg, cells_in(tn, 0, c_gnd))
    _, xy50, per = max_via_current(V, edg, 50.0)
    print(f"  {ph}相 {r}: SP={e_sp/RSH*100:+.2f}%, GND={e_sn/RSH*100:+.2f}%, 計={(e_sp+e_sn)/RSH*100:+.2f}% | GND->Q7.S @50A max via={max(per.values()):.2f}A at ({xy50[0]:.2f},{xy50[1]:.2f})")

print("\n=== 5. GNDプレーン電位差 (Q7.S=0V基準、50A通電・電池30A引込み) ===")
for name_case, inj in [
    ("V000 FOC sample (A=+50, B=-25, C=-25, Ibat=30A via C1-3)", [
        (pad_cells("R11","2",c_gnd), -50.0), (pad_cells("R13","2",c_gnd), 25.0), (pad_cells("R15","2",c_gnd), 25.0),
        (pad_cells("C1","2",c_gnd), 10.0), (pad_cells("C2","2",c_gnd), 10.0), (pad_cells("C3","2",c_gnd), 10.0)
    ]),
    ("Active vector C-low/A-high (R15->Q7.S 50A direct)", [
        (pad_cells("R15","2",c_gnd), 50.0)
    ]),
    ("Active vector A-low/C-high (R11->Q7.S 50A direct)", [
        (pad_cells("R11","2",c_gnd), 50.0)
    ])
]:
    V = solve_net(Gg, posg, q7_s, inj)
    vp = lambda ref, num: vmean(V, posg, pad_cells(ref, num, c_gnd))
    v_pgnd = vp("U2", "2")
    v_agnd = vp("U2", "35")
    v_bgnd = vp("U2", "43")
    v_dgnd = vp("U2", "27")
    v_pad  = vp("U2", "49")
    v_vssa = vp("U3", "19")
    v_c6   = vp("C6", "2")
    v_c789 = np.mean([vp(cx, "2") for cx in ("C7","C8","C9")])
    v_d10  = vp("D10", "2")
    print(f"  [{name_case}]")
    print(f"    DRV PGND={v_pgnd*1e3:+.2f}mV, AGND={v_agnd*1e3:+.2f}mV, BGND={v_bgnd*1e3:+.2f}mV, PAD={v_pad*1e3:+.2f}mV")
    print(f"    MCU VSSA={v_vssa*1e3:+.2f}mV, C7-9={v_c789*1e3:+.2f}mV, C6={v_c6*1e3:+.2f}mV, D10.A={v_d10*1e3:+.2f}mV")
    print(f"    AGND - VSSA = {(v_agnd-v_vssa)*1e3:+.3f} mV ({(v_agnd-v_vssa)/0.02:+.2f} A equiv)")
    print(f"    Max DRV GND pin diff = {(max(v_pgnd,v_agnd,v_bgnd,v_dgnd,v_pad)-min(v_pgnd,v_agnd,v_bgnd,v_dgnd,v_pad))*1e3:.3f} mV")
