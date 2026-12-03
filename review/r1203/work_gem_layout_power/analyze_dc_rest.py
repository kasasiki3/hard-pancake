# -*- coding: utf-8 -*-
import os, json, math
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
import scipy.sparse.csgraph as cg

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
LN = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
RHO20 = 1.724e-8
T_CU = [35e-6, 17.5e-6, 17.5e-6, 35e-6]
ZSEG = [0.23e-3, 1.08e-3, 0.23e-3]
TP = 25e-6

class GridModel:
    def __init__(self, npz_path):
        d = np.load(npz_path)
        self.m = json.loads(str(d["meta"]))
        self.NET = d["net"]
        self.S = self.m["S"]
        self.X0, self.Y0 = self.m["X0"], self.m["Y0"]
        self.L, self.NY, self.NX = self.NET.shape
        self.VIAS = d["vias"]
        self.CODE = {v: int(k) for k, v in self.m["names"].items()}
        self.P = self.m["parts"]

    def cellof(self, x, y):
        return int(round((x - self.X0) / self.S - 0.5)), int(round((y - self.Y0) / self.S - 0.5))

    def box_mask(self, box, layers=(0,), code=None):
        x0, y0, x1, y1 = box
        i0, j0 = int(np.ceil((x0 - self.X0) / self.S - 0.5)), int(np.ceil((y0 - self.Y0) / self.S - 0.5))
        i1, j1 = int(np.floor((x1 - self.X0) / self.S - 0.5)), int(np.floor((y1 - self.Y0) / self.S - 0.5))
        return [(l, j, i) for l in layers for j in range(max(0, j0), min(self.NY, j1 + 1)) for i in range(max(0, i0), min(self.NX, i1 + 1)) if code is None or self.NET[l, j, i] == code]

    def pad_cells(self, ref, nums, layers=(0,)):
        if isinstance(nums, str): nums = (nums,)
        out = []
        for p in self.P[ref]["pads"]:
            if p["num"] in nums:
                out += self.box_mask(p["box"], layers, p["code"])
        return out

    def build_net(self, netname, T=20.0, crop=None):
        code = self.CODE[netname]
        rho = RHO20 * (1 + 0.00393 * (T - 20.0))
        on = (self.NET == code)
        if crop is not None:
            x0, y0, x1, y1 = crop
            mk = np.zeros_like(on)
            j0, j1 = max(0, int((y0 - self.Y0) / self.S)), min(self.NY, int((y1 - self.Y0) / self.S))
            i0, i1 = max(0, int((x0 - self.X0) / self.S)), min(self.NX, int((x1 - self.X0) / self.S))
            mk[:, j0:j1, i0:i1] = True
            on &= mk
        idx = -np.ones(on.shape, np.int64)
        n = int(on.sum())
        idx[on] = np.arange(n)
        rows, cols, g = [], [], []
        for l in range(self.L):
            gs = T_CU[l] / rho
            for ax in (0, 1):
                a = idx[l].take(range(0, on.shape[1 + ax] - 1), axis=ax)
                b = idx[l].take(range(1, on.shape[1 + ax]), axis=ax)
                ok = (a >= 0) & (b >= 0)
                rows.append(a[ok]); cols.append(b[ok]); g.append(np.full(ok.sum(), gs))
        via_edges = []
        for x, y, dr, vc in self.VIAS:
            if int(vc) != code: continue
            i, j = self.cellof(x, y)
            r = max(0, int(dr / 2 / self.S))
            ncell = (2 * r + 1) ** 2
            segs = []
            for jj in range(j - r, j + r + 1):
                for ii in range(i - r, i + r + 1):
                    if not (0 <= jj < self.NY and 0 <= ii < self.NX): continue
                    ln = [idx[l, jj, ii] for l in range(self.L)]
                    for k in range(3):
                        if ln[k] >= 0 and ln[k + 1] >= 0:
                            Rv = rho * ZSEG[k] / (np.pi * (dr * 1e-3 + TP) * TP) * ncell
                            gv = 1.0 / Rv
                            rows.append(np.array([ln[k]]))
                            cols.append(np.array([ln[k + 1]]))
                            g.append(np.array([gv]))
                            segs.append((int(ln[k]), int(ln[k + 1]), gv, k))
            if segs:
                via_edges.append((float(x), float(y), float(dr), segs))
        rows = np.concatenate(rows); cols = np.concatenate(cols); g = np.concatenate(g)
        A = sp.coo_matrix((np.concatenate([-g, -g, g, g]),
                           (np.concatenate([rows, cols, rows, cols]),
                            np.concatenate([cols, rows, rows, cols]))), shape=(n, n)).tocsr()
        return dict(A=A, idx=idx, on=on, rho=rho, n=n, code=code, rows=rows, cols=cols, g=g, via_edges=via_edges, gm=self)

    def solve(self, B, ref_cells):
        A = B["A"]; idx = B["idx"]; n = B["n"]
        rid = np.array([idx[c] for c in ref_cells if idx[c] >= 0])
        ns, lab = cg.connected_components(sp.coo_matrix((B["g"], (B["rows"], B["cols"])), shape=(n, n)), directed=False)
        keep = np.isin(lab, np.unique(lab[rid]))
        ids = np.where(keep)[0]
        mp = -np.ones(n, np.int64); mp[ids] = np.arange(len(ids))
        Ak = A[ids][:, ids].tocsc()
        fixed = np.zeros(len(ids), bool); fixed[mp[rid]] = True
        free = ~fixed
        lu = spl.splu(Ak[free][:, free].tocsc(), permc_spec="MMD_AT_PLUS_A")
        def _run(inj_list):
            b = np.zeros(n)
            for cells, I in inj_list:
                cids = np.array([idx[c] for c in cells if idx[c] >= 0])
                b[cids] += I / len(cids)
            bk = b[ids]
            V = np.zeros(len(ids))
            V[free] = lu.solve(bk[free])
            Vf = np.full(n, np.nan); Vf[ids] = V
            return Vf
        return _run

def pad_v(Vf, B, cells):
    v = [Vf[B["idx"][c]] for c in cells if B["idx"][c] >= 0]
    return float(np.mean(v))

def via_currents(B, Vf):
    out = []
    for x, y, dr, segs in B["via_edges"]:
        Ik = [0.0, 0.0, 0.0]
        for a, b, gv, k in segs:
            va, vb = Vf[a], Vf[b]
            if not (np.isnan(va) or np.isnan(vb)):
                Ik[k] += (va - vb) * gv
        mx = max(abs(Ik[0]), abs(Ik[1]), abs(Ik[2]))
        out.append((mx, x, y, dr, [round(x, 2) for x in Ik]))
    out.sort(key=lambda t: -t[0])
    return out

g02 = GridModel(os.path.join(ROOT, "review", "r1203", "work_layout_power", "grid_now02.npz"))
g01 = GridModel(os.path.join(ROOT, "review", "r1203", "work_layout_power", "grid_now01.npz"))

print("=== 1. GND DC SOLVE (grid_now02, crop 0..72 x 35..73, 20C) ===", flush=True)
B_gnd = g02.build_net("GND", T=20.0, crop=(0, 35, 72, 73))
q7_s = g02.pad_cells("Q7", ("1","2","3"), (0,))
sv_gnd = g02.solve(B_gnd, q7_s)
for name, loads in [
    ("R11 30A (A)", [("R11", 30.0)]),
    ("R13 30A (B)", [("R13", 30.0)]),
    ("R15 30A (735 C 30A)", [("R15", 30.0)]),
    ("R15 40A (735 C 40A)", [("R15", 40.0)]),
    ("3-phase equal 30A total", [("R11", 10.0), ("R13", 10.0), ("R15", 10.0)]),
    ("3-phase equal 40A total", [("R11", 13.33), ("R13", 13.33), ("R15", 13.33)]),
]:
    inj = [(g02.pad_cells(r, "2"), I) for r, I in loads]
    V = sv_gnd(inj)
    drops = [(r, round(pad_v(V, B_gnd, g02.pad_cells(r, "2"))*1e3, 2)) for r, I in loads]
    Ploss = sum(I * pad_v(V, B_gnd, g02.pad_cells(r, "2")) for r, I in loads)
    vc = [v for v in via_currents(B_gnd, V) if v[3] < 0.5]
    top6 = [(round(v[0], 2), round(v[1], 1), round(v[2], 1)) for v in vc[:6]]
    print(f"  {name}: drops(mV)={drops}, loss={Ploss:.2f}W, top6_vias(A,x,y)={top6}", flush=True)

print("\n=== 2. BATT- (Net-(J1-Pin_2)) DC SOLVE (grid_now01, 20C) ===", flush=True)
B_bm = g01.build_net("Net-(J1-Pin_2)", T=20.0)
j1_m = g01.pad_cells("J1", "2", (0,1,2,3))
q7_d = g01.pad_cells("Q7", "5", (0,))
sv_bm = g01.solve(B_bm, j1_m)
for I in (15.0, 30.0, 40.0):
    V = sv_bm([(q7_d, I)])
    dv = pad_v(V, B_bm, q7_d)
    vc = [v for v in via_currents(B_bm, V) if v[3] < 0.5]
    top6 = [(round(v[0], 2), round(v[1], 1), round(v[2], 1)) for v in vc[:6]]
    print(f"  BATT- {I:4.1f}A: R={dv/I*1e3:.3f}mOhm, drop={dv*1e3:.2f}mV, loss={I*dv:.2f}W, top6_vias(A,x,y)={top6}", flush=True)

print("\n=== 3. PHASE OUTPUTS (SHx) & LOW-SIDE SOURCE->SHUNT (SLx) (grid_now01, 20C, 30A/40A) ===", flush=True)
for ph, net_sh, qh, ql, jm, net_sl, rsh in [
    ("A", "Net-(J2-Pin_1)", "Q1", "Q2", "J2", "Net-(C45-Pad2)", "R11"),
    ("B", "Net-(J3-Pin_1)", "Q3", "Q4", "J3", "Net-(C46-Pad2)", "R13"),
    ("C", "Net-(J4-Pin_1)", "Q5", "Q6", "J4", "Net-(C47-Pad2)", "R15"),
]:
    B_sh = g01.build_net(net_sh, T=20.0)
    jm_c = g01.pad_cells(jm, "1", (0,1,2,3))
    qh_s = g01.pad_cells(qh, ("1","2","3"), (0,))
    ql_d = g01.pad_cells(ql, "5", (0,))
    sv_sh = g01.solve(B_sh, jm_c)
    V1 = sv_sh([(qh_s, 30.0)])
    R_hs = pad_v(V1, B_sh, qh_s) / 30.0 * 1e3
    V2 = sv_sh([(ql_d, 30.0)])
    R_ls = pad_v(V2, B_sh, ql_d) / 30.0 * 1e3
    vc2 = [v for v in via_currents(B_sh, V2) if v[3] < 0.5 and v[2] < 63.0] # exclude motor pad vias
    top3_sh = [(round(v[0], 2), round(v[1], 1), round(v[2], 1)) for v in vc2[:3]]
    # Scan minimum width of SHx on F.Cu + B.Cu between y=60.5 and y=63.8
    sh_min = (1e9, 0, [])
    for y in np.arange(60.6, 63.8, 0.2):
        j = int(round((y - g01.Y0) / g01.S - 0.5))
        ws = [B_sh["on"][l][j, :].sum() * g01.S for l in range(4)]
        a = sum(w * t * 1e3 for w, t in zip(ws, T_CU))
        if a < sh_min[0]: sh_min = (a, y, [round(w, 2) for w in ws])

    B_sl = g01.build_net(net_sl, T=20.0)
    ql_s = g01.pad_cells(ql, ("1","2","3"), (0,))
    r_1 = g01.pad_cells(rsh, "1", (0,))
    sv_sl = g01.solve(B_sl, r_1)
    V3 = sv_sl([(ql_s, 30.0)])
    R_sl = pad_v(V3, B_sl, ql_s) / 30.0 * 1e3
    sl_min = (1e9, 0)
    for y in np.arange(51.0, 54.8, 0.2):
        j = int(round((y - g01.Y0) / g01.S - 0.5))
        w = B_sl["on"][0][j, :].sum() * g01.S
        if w < sl_min[0]: sl_min = (w, y)
    print(f"  Phase {ph}: SH({qh}.S->{jm}) R={R_hs:.3f}mOhm (30A:{R_hs*30:.1f}mV) | SH({ql}.D->{jm}) R={R_ls:.3f}mOhm (30A:{R_ls*30:.1f}mV) | SH minA={sh_min[0]:.3f}mm2 @y={sh_min[1]:.1f} W={sh_min[2]} | top_vias(30A)={top3_sh}", flush=True)
    print(f"           SL({ql}.S->{rsh}.1) R={R_sl:.3f}mOhm (30A:{R_sl*30:.1f}mV, 40A:{R_sl*40:.1f}mV), F.Cu minW={sl_min[0]:.2f}mm (A={sl_min[0]*0.035:.3f}mm2) @y={sl_min[1]:.1f}", flush=True)
