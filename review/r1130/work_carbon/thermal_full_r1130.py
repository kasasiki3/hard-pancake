import os
import json
import math
import time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")
NPZ_PATH = os.path.join(WORK, "thermal_grid_r1130.npz")

K_CU, CV_CU = 390.0, 3.45e6
CU_SCALE = 0.70  # ds_fit calibrated value from sim/thermal_50A.py
K_FRZ, K_FRXY, CV_FR = 0.3, 0.8, 1.9e6
T_PLATE = 20e-6
H_CONV = 10.0
TA = 40.0
SIG_CU = 5.8e7

PKG_P = [0.00476962, 0.02680787, 0.22632152, 1.04211125, 2.917e-05, 0.00013566, 0.00200324, 0.00726755]
RDS25 = 2.4e-3
RSH = 0.5e-3
VB = 25.2
TON, TOFF = 10.5e-9 / 60e-3, 10.5e-9 / 120e-3
QRR, COSS, VSD, TDT = 60e-9, 1700e-12, 0.8, 600e-9

def rds_factor(T):
    return np.interp(T, [-50, 25, 100, 150, 175, 250], [0.7, 1.0, 1.4, 1.8, 2.0, 2.6])

def cu_factor(T):
    return 1.0 + 0.00393 * (np.clip(T, -20.0, 250.0) - 25.0)

def psw(i, fsw):
    return 0.5 * VB * abs(i) * (TON + TOFF) * fsw + QRR * VB * fsw + COSS * VB * VB * fsw

class Board:
    def __init__(self, net, S, tcu, tdi, vias, X0=0.0, Y0=0.0):
        self.net, self.S, self.tcu, self.tdi = net, S, tcu, tdi
        self.X0, self.Y0 = X0, Y0
        L, NY, NX = net.shape
        self.L, self.NY, self.NX = L, NY, NX
        self.N = L * NY * NX
        A = (S * 1e-3) ** 2
        idx = np.arange(self.N).reshape(L, NY, NX)
        rows, cols, vals = [], [], []
        cu = net > 0
        frs = [(tdi[l - 1] / 2 if l > 0 else 0) + (tdi[l] / 2 if l < L - 1 else 0) for l in range(L)]
        cap = np.zeros((L, NY, NX))
        for l in range(L):
            cap[l] = CV_CU * tcu[l] * A * cu[l] + CV_FR * frs[l] * A
            for ax in (1, 2):
                a = idx[l].take(range(0, (NY if ax == 1 else NX) - 1), axis=ax - 1).ravel()
                b = idx[l].take(range(1, NY if ax == 1 else NX), axis=ax - 1).ravel()
                na = net[l].take(range(0, (NY if ax == 1 else NX) - 1), axis=ax - 1).ravel()
                nb = net[l].take(range(1, NY if ax == 1 else NX), axis=ax - 1).ravel()
                g = K_FRXY * frs[l] + K_CU * CU_SCALE * tcu[l] * ((na == nb) & (na > 0))
                rows.append(np.concatenate([a, b, a, b])); cols.append(np.concatenate([b, a, a, b]))
                vals.append(np.concatenate([-g, -g, g, g]))
        for l in range(L - 1):
            a, b = idx[l].ravel(), idx[l + 1].ravel()
            g = np.full(a.size, K_FRZ * A / tdi[l])
            rows.append(np.concatenate([a, b, a, b])); cols.append(np.concatenate([b, a, a, b]))
            vals.append(np.concatenate([-g, -g, g, g]))
        conv = np.zeros(self.N)
        conv[idx[0].ravel()] += H_CONV * A
        conv[idx[L - 1].ravel()] += H_CONV * A
        for x, y, d, code in vias:
            i, j = int((x - X0) / S), int((y - Y0) / S)
            if not (0 <= i < NX and 0 <= j < NY):
                continue
            ls = [l for l in range(L) if (net[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
            for la, lb in zip(ls[:-1], ls[1:]):
                ln = sum(tdi[la:lb])
                g = K_CU * CU_SCALE * math.pi * d * T_PLATE / ln
                rows.append(np.array([idx[la, j, i], idx[lb, j, i], idx[la, j, i], idx[lb, j, i]]))
                cols.append(np.array([idx[lb, j, i], idx[la, j, i], idx[la, j, i], idx[lb, j, i]]))
                vals.append(np.array([-g, -g, g, g]))
        self.rows, self.cols, self.vals = rows, cols, vals
        self.cap = list(cap.ravel())
        self.conv = list(conv)
        self.idx = idx
        self.extra = 0

    def cell(self, l, x, y):
        return self.idx[l, int((y - self.Y0) / self.S), int((x - self.X0) / self.S)]

    def box_cells(self, l, box, code=None):
        x0, y0, x1, y1 = box
        i0, i1 = max(0, int((x0 - self.X0) / self.S)), min(self.NX, int((x1 - self.X0) / self.S) + 1)
        j0, j1 = max(0, int((y0 - self.Y0) / self.S)), min(self.NY, int((y1 - self.Y0) / self.S) + 1)
        sel = self.idx[l, j0:j1, i0:i1]
        if code is not None:
            m = self.net[l, j0:j1, i0:i1] == code
            if m.any():
                sel = sel[m]
        return sel.ravel()

    def node(self, c, conv_g=0.0):
        n = self.N + self.extra
        self.extra += 1
        self.cap.append(c)
        self.conv.append(conv_g)
        return n

    def link(self, a, b, g):
        self.rows.append(np.array([a, b, a, b])); self.cols.append(np.array([b, a, a, b]))
        self.vals.append(np.array([-g, -g, g, g]))

    def link_many(self, a, cells, gtot):
        g = gtot / len(cells)
        for c in cells:
            self.link(a, int(c), g)

    def finish(self):
        n = self.N + self.extra
        r = np.concatenate([np.atleast_1d(np.asarray(x)) for x in self.rows])
        c = np.concatenate([np.atleast_1d(np.asarray(x)) for x in self.cols])
        v = np.concatenate([np.atleast_1d(np.asarray(x)) for x in self.vals])
        self.G = sp.csc_matrix((v, (r, c)), shape=(n, n)) + sp.diags(np.array(self.conv))
        self.C = np.array(self.cap)
        self.n = n

def fet_package(bd, p, cells, case_g=24.0):
    R, C = p[:4], p[4:]
    nodes = [bd.node(C[k]) for k in range(4)]
    for k in range(3):
        bd.link(nodes[k], nodes[k + 1], 1 / R[k])
    case = bd.node(1e-6)
    bd.link(nodes[3], case, 1 / R[3])
    bd.link_many(case, cells, case_g)
    return nodes[0], case

def build_board_and_maps(coarse=2):
    d = np.load(NPZ_PATH)
    m = json.loads(str(d["meta"]))
    net = d["net"]
    vias = d["vias"]
    L, NY, NX = net.shape
    ny, nx = NY // coarse, NX // coarse
    sub = net[:, :ny * coarse, :nx * coarse].reshape(L, ny, coarse, nx, coarse).transpose(0, 1, 3, 2, 4).reshape(L, ny, nx, coarse * coarse)
    cn = np.zeros((L, ny, nx), np.int32)
    for l in range(L):
        best = np.zeros((ny, nx), np.int32); cnt = np.zeros((ny, nx), np.int32)
        for k in range(coarse * coarse):
            v = sub[l][..., k]
            c = (sub[l] == v[..., None]).sum(-1)
            upd = (v > 0) & (c > cnt)
            best[upd], cnt[upd] = v[upd], c[upd]
        cn[l] = np.where(cnt * 2 >= coarse * coarse, best, 0)
    S = m["S"] * coarse
    bd = Board(cn, S, [35e-6, 35e-6, 35e-6, 35e-6], [0.21e-3, 1.065e-3, 0.21e-3], vias, m["X0"], m["Y0"])

    P = m["parts"]
    junc = {}
    for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"):
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        cells = bd.box_cells(0, pad5["box"], pad5["code"])
        j, _ = fet_package(bd, PKG_P, cells)
        junc[q] = j

    shunt_nd = {}
    for r in ("R11", "R13", "R15"):
        n = bd.node(0.03)
        cells = np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]])
        bd.link_many(n, cells, 2.0)
        shunt_nd[r] = n

    snub_nd = {}
    for r in ("R31", "R32", "R33", "R34", "R35", "R36"):
        n = bd.node(0.012)
        cells = np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]])
        bd.link_many(n, cells, 0.35)
        snub_nd[r] = n

    cap_nd = {}
    for c in ("C1", "C2", "C3"):
        # D10xL10.5mm aluminum can: surface area ~ 4.1 cm^2 => h*A ~ 4.1e-3 W/K, C_th ~ 1.5 J/K
        n = bd.node(1.5, conv_g=4.5e-3)
        cells = np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[c]["pads"]])
        bd.link_many(n, cells, 0.25)
        cap_nd[c] = n

    # DRV8323RH junction/die node -> thermal pad 49
    drv_cells = np.unique(np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P["U2"]["pads"] if p["num"] == "49"]))
    u2_j = bd.node(0.02)
    bd.link_many(u2_j, drv_cells, 1.0 / 2.5)  # Rjc_bot ~ 2.5 K/W

    probes_board = {k: bd.cell(0, *P[k]["pos"]) for k in ("TH1", "TH2", "TH3", "U3")}
    bd.finish()

    codes = {v: int(k) for k, v in m["names"].items()}

    def joule_unit(netname, src, snk):
        code = codes[netname]
        net_arr = bd.net
        L_, NY_, NX_ = net_arr.shape
        tcu = bd.tcu
        idx = bd.idx
        on = net_arr == code
        edges = []
        for l in range(L_):
            if tcu[l] == 0:
                continue
            g = SIG_CU * tcu[l]
            for ax in (1, 2):
                n_ax = net_arr.shape[ax]
                a = idx[l].take(range(0, n_ax - 1), axis=ax - 1)
                b = idx[l].take(range(1, n_ax), axis=ax - 1)
                ma = on[l].take(range(0, n_ax - 1), axis=ax - 1) & on[l].take(range(1, n_ax), axis=ax - 1)
                edges.append((a[ma], b[ma], np.full(int(ma.sum()), g)))
        for x, y, dr, vc in vias:
            if int(vc) != code:
                continue
            i, j = int((x - bd.X0) / bd.S), int((y - bd.Y0) / bd.S)
            if not (0 <= i < NX_ and 0 <= j < NY_):
                continue
            ls = [l for l in range(L_) if (net_arr[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
            for la, lb in zip(ls[:-1], ls[1:]):
                gv = SIG_CU * math.pi * dr * T_PLATE / sum(bd.tdi[la:lb])
                edges.append((np.array([idx[la, j, i]]), np.array([idx[lb, j, i]]), np.array([gv])))
        a = np.concatenate([e[0] for e in edges])
        b = np.concatenate([e[1] for e in edges])
        g = np.concatenate([e[2] for e in edges])
        nodes, inv = np.unique(np.concatenate([a, b]), return_inverse=True)
        ai, bi = inv[:a.size], inv[a.size:]
        n_ = nodes.size
        Gm = sp.csc_matrix((np.concatenate([-g, -g, g, g]), (np.concatenate([ai, bi, ai, bi]), np.concatenate([bi, ai, ai, bi]))), shape=(n_, n_))
        pos = {int(v): k for k, v in enumerate(nodes)}

        def pad_nodes(ref, num):
            out = []
            for p in P[ref]["pads"]:
                if p["num"] == num and p["code"] == code:
                    x0, y0, x1, y1 = p["box"]
                    th = ref.startswith("J")
                    for l in (range(L_) if th else [0]):
                        i0, i1 = max(0, int((x0 - bd.X0) / bd.S)), min(NX_, int((x1 - bd.X0) / bd.S) + 1)
                        j0, j1 = max(0, int((y0 - bd.Y0) / bd.S)), min(NY_, int((y1 - bd.Y0) / bd.S) + 1)
                        sl = idx[l, j0:j1, i0:i1]
                        out += [pos[int(c)] for c in sl.ravel() if int(c) in pos]
            return np.unique(np.array(out, int))

        q = np.zeros(n_)
        for ref, num in src:
            nd = pad_nodes(ref, num)
            q[nd] += 1.0 / len(src) / len(nd)
        sk = np.unique(np.concatenate([pad_nodes(ref, num) for ref, num in snk]))
        from scipy.sparse.csgraph import connected_components
        _, lab = connected_components(Gm, directed=False)
        keep = np.setdiff1d(np.where(lab == lab[sk[0]])[0], sk)
        V = np.zeros(n_)
        V[keep] = spl.spsolve(Gm[keep][:, keep].tocsc(), q[keep])
        pe = g * (V[ai] - V[bi]) ** 2
        heat = np.zeros(bd.N)
        np.add.at(heat, nodes[ai], pe / 2)
        np.add.at(heat, nodes[bi], pe / 2)
        return heat, float(q @ V)

    # Precompute unit 1A^2 Joule maps for all relevant paths!
    jmaps = {
        "battm": joule_unit("Net-(J1-Pin_2)", [("J1", "2")], [("Q7", "5")]),
        "vbus_A": joule_unit("VBUS", [("J1", "1")], [("Q1", "5")]),
        "vbus_B": joule_unit("VBUS", [("J1", "1")], [("Q3", "5")]),
        "vbus_C": joule_unit("VBUS", [("J1", "1")], [("Q5", "5")]),
        "vbus_ABC": joule_unit("VBUS", [("J1", "1")], [("Q1", "5"), ("Q3", "5"), ("Q5", "5")]),
        "gnd_A": joule_unit("GND", [("R11", "2")], [("Q7", "1"), ("Q7", "2"), ("Q7", "3")]),
        "gnd_B": joule_unit("GND", [("R13", "2")], [("Q7", "1"), ("Q7", "2"), ("Q7", "3")]),
        "gnd_C": joule_unit("GND", [("R15", "2")], [("Q7", "1"), ("Q7", "2"), ("Q7", "3")]),
        "gnd_ABC": joule_unit("GND", [("R11", "2"), ("R13", "2"), ("R15", "2")], [("Q7", "1"), ("Q7", "2"), ("Q7", "3")]),
        "shA_hs": joule_unit("Net-(J2-Pin_1)", [("Q1", "1"), ("Q1", "2"), ("Q1", "3")], [("J2", "1")]),
        "shA_ls": joule_unit("Net-(J2-Pin_1)", [("Q2", "5")], [("J2", "1")]),
        "spA":    joule_unit("Net-(C45-Pad2)", [("Q2", "1"), ("Q2", "2"), ("Q2", "3")], [("R11", "1")]),
        "shB_hs": joule_unit("Net-(J3-Pin_1)", [("Q3", "1"), ("Q3", "2"), ("Q3", "3")], [("J3", "1")]),
        "shB_ls": joule_unit("Net-(J3-Pin_1)", [("Q4", "5")], [("J3", "1")]),
        "spB":    joule_unit("Net-(C46-Pad2)", [("Q4", "1"), ("Q4", "2"), ("Q4", "3")], [("R13", "1")]),
        "shC_hs": joule_unit("Net-(J4-Pin_1)", [("Q5", "1"), ("Q5", "2"), ("Q5", "3")], [("J4", "1")]),
        "shC_ls": joule_unit("Net-(J4-Pin_1)", [("Q6", "5")], [("J4", "1")]),
        "spC":    joule_unit("Net-(C47-Pad2)", [("Q6", "1"), ("Q6", "2"), ("Q6", "3")], [("R15", "1")]),
    }
    return bd, junc, shunt_nd, snub_nd, cap_nd, u2_j, probes_board, jmaps

def t_cross(t, y, lim):
    k = np.argmax(y >= lim)
    if y[k] < lim:
        return float("inf")
    if k == 0:
        return t[0]
    return t[k - 1] + (lim - y[k - 1]) * (t[k] - t[k - 1]) / (y[k] - y[k - 1])

def run_sim():
    t0 = time.time()
    print("Building board & Joule maps...", flush=True)
    bd, junc, shunt_nd, snub_nd, cap_nd, u2_j, probes_board, jmaps = build_board_and_maps(coarse=2)
    print(f"Done in {time.time()-t0:.1f}s. Total nodes={bd.n}", flush=True)

    probe_names = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "R11", "R13", "R15", "R35", "C1", "C2", "C3", "U2", "TH1", "TH2", "TH3"]
    probe_idx = (
        [junc[k] for k in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7")] +
        [shunt_nd[k] for k in ("R11", "R13", "R15")] +
        [snub_nd["R35"]] +
        [cap_nd[k] for k in ("C1", "C2", "C3")] +
        [u2_j] +
        [probes_board[k] for k in ("TH1", "TH2", "TH3")]
    )

    # Unified schedule up to 900s (60s scenarios stop recording/updating at 60s)
    dts_all = ((1e-3, 0.05), (0.02, 1.0), (0.1, 10.0), (0.5, 60.0), (2.0, 180.0), (5.0, 900.0))
    dts_60 = dts_all
    dts_900 = dts_all

    # Define scenarios
    sc_list = []

    # 1) Brushed 735 50A low duty (stall D=0.24, Ibat=12.0A, 20kHz)
    D = 0.24; I = 50.0; ibat = I * D; fsw = 20e3
    sc_list.append(dict(
        key="dc_lowD_50A_20k", title="ブラシ735 50A 低デューティ(停動付近 D=0.24, Ibat=12A, 20kHz)", tend=60.0, dts=dts_60,
        fet={"Q4": (I**2, 0.0), "Q5": (I**2 * D, psw(I, fsw)), "Q6": (I**2 * (1-D), VSD*I*2*TDT*fsw), "Q7": (ibat**2, 0.0)},
        shunt={"R13": RSH * I**2, "R15": RSH * I**2 * (1-D)},
        snub={"R35": 0.06, "R36": 0.06},
        cap={"C1": 0.03, "C2": 0.25, "C3": 0.30},
        u2=0.38,
        cu=[("battm", ibat**2), ("vbus_C", ibat**2), ("gnd_B", ibat**2), ("shB_ls", I**2), ("spB", I**2),
            ("shC_hs", I**2 * D), ("shC_ls", I**2 * (1-D)), ("spC", I**2 * (1-D))]
    ))

    # 2) Brushed 735 50A high duty (accel full throttle D=0.95, Ibat=47.5A, 20kHz)
    D = 0.95; I = 50.0; ibat = I * D; fsw = 20e3
    sc_list.append(dict(
        key="dc_highD_50A_20k", title="ブラシ735 50A 高デューティ(全開加速 D=0.95, Ibat=47.5A, 20kHz)", tend=60.0, dts=dts_60,
        fet={"Q4": (I**2, 0.0), "Q5": (I**2 * D, psw(I, fsw)), "Q6": (I**2 * (1-D), VSD*I*2*TDT*fsw), "Q7": (ibat**2, 0.0)},
        shunt={"R13": RSH * I**2, "R15": RSH * I**2 * (1-D)},
        snub={"R35": 0.06, "R36": 0.06},
        cap={"C1": 0.01, "C2": 0.05, "C3": 0.06},
        u2=0.38,
        cu=[("battm", ibat**2), ("vbus_C", ibat**2), ("gnd_B", ibat**2), ("shB_ls", I**2), ("spB", I**2),
            ("shC_hs", I**2 * D), ("shC_ls", I**2 * (1-D)), ("spC", I**2 * (1-D))]
    ))

    # 3) BLDC Stall 50A (A=+50A, B=C=-25A, D~0.5, Ibat=10A, 20kHz)
    D = 0.50; ia, ib = 50.0, 25.0; ibat = 10.0; fsw = 20e3
    sc_list.append(dict(
        key="bldc_stall_50A_20k", title="BLDC停止・最悪角 (A=+50A, B=C=-25A, Ibat=10A, 20kHz)", tend=60.0, dts=dts_60,
        fet={"Q1": (ia**2*D, psw(ia,fsw)), "Q2": (ia**2*(1-D), VSD*ia*2*TDT*fsw),
             "Q3": (ib**2*D, VSD*ib*2*TDT*fsw), "Q4": (ib**2*(1-D), psw(ib,fsw)),
             "Q5": (ib**2*D, VSD*ib*2*TDT*fsw), "Q6": (ib**2*(1-D), psw(ib,fsw)),
             "Q7": (ibat**2, 0.0)},
        shunt={"R11": RSH*ia**2*(1-D), "R13": RSH*ib**2*(1-D), "R15": RSH*ib**2*(1-D)},
        snub={r: 0.06 for r in ("R31","R32","R33","R34","R35","R36")},
        cap={"C1": 0.15, "C2": 0.15, "C3": 0.15},
        u2=0.45,
        cu=[("battm", ibat**2), ("vbus_A", ibat**2), ("gnd_ABC", ibat**2),
            ("shA_hs", ia**2*D), ("shA_ls", ia**2*(1-D)), ("spA", ia**2*(1-D)),
            ("shB_hs", ib**2*D), ("shB_ls", ib**2*(1-D)), ("spB", ib**2*(1-D)),
            ("shC_hs", ib**2*D), ("shC_ls", ib**2*(1-D)), ("spC", ib**2*(1-D))]
    ))

    # 4) BLDC High-speed Rotation 50A pk (35.4A rms) @ 20kHz (SVPWM max D=0.94, cos_phi=0.95 => Ibat=38.7A)
    for fsw_k, dmax in [(20, 0.94), (40, 0.88)]:
        fsw = fsw_k * 1e3
        ipk = 50.0
        irms2 = ipk**2 / 2.0  # 1250
        cond = irms2 / 2.0    # 625 per phase FET
        sw = 0.5 * VB * (ipk / math.pi) * (TON + TOFF) * fsw + QRR * VB * fsw + COSS * VB * VB * fsw
        dt = VSD * (ipk / math.pi) * 2 * TDT * fsw
        ibat = 1.5 * (dmax / math.sqrt(3.0)) * ipk * 0.95
        sn_w = 0.058 * (fsw_k / 20.0)
        sc_list.append(dict(
            key=f"bldc_rot_50A_{fsw_k}k_highD",
            title=f"BLDC高速回転 振幅50A(35.4Arms, SVPWM Dmax={dmax}, Ibat={ibat:.1f}A, {fsw_k}kHz)",
            tend=60.0, dts=dts_60,
            fet={**{q: (cond, sw + dt) for q in ("Q1","Q2","Q3","Q4","Q5","Q6")}, "Q7": (ibat**2, 0.0)},
            shunt={r: RSH * cond for r in ("R11","R13","R15")},
            snub={r: sn_w for r in ("R31","R32","R33","R34","R35","R36")},
            cap={"C1": 0.12, "C2": 0.18, "C3": 0.20},
            u2=0.45 + (0.08 if fsw_k == 40 else 0.0),
            cu=[("battm", ibat**2), ("vbus_ABC", ibat**2), ("gnd_ABC", ibat**2),
                ("shA_hs", cond), ("shA_ls", cond), ("spA", cond),
                ("shB_hs", cond), ("shB_ls", cond), ("spB", cond),
                ("shC_hs", cond), ("shC_ls", cond), ("spC", cond)]
        ))

    # 5) Continuous BLDC 15A rms (21.2A pk) & 6A rms (8.5A pk) for 900s (15 min steady-state)
    for irms, fsw_k, dmax in [(15.0, 20, 0.94), (15.0, 40, 0.88), (6.0, 40, 0.88)]:
        fsw = fsw_k * 1e3
        ipk = irms * math.sqrt(2.0)
        cond = (irms**2) / 2.0
        sw = 0.5 * VB * (ipk / math.pi) * (TON + TOFF) * fsw + QRR * VB * fsw + COSS * VB * VB * fsw
        dt = VSD * (ipk / math.pi) * 2 * TDT * fsw
        ibat = 1.5 * (dmax / math.sqrt(3.0)) * ipk * 0.95
        sn_w = 0.058 * (fsw_k / 20.0)
        cap_i1 = 0.23 * ipk  # approx per cap ripple at worst modulation
        cap_w = (cap_i1**2) * 0.030
        sc_list.append(dict(
            key=f"bldc_cont_{int(irms)}Arms_{fsw_k}k",
            title=f"BLDC連続 {irms:g}Arms(振幅{ipk:.1f}A, Ibat={ibat:.1f}A, {fsw_k}kHz, 900s)",
            tend=900.0, dts=dts_900,
            fet={**{q: (cond, sw + dt) for q in ("Q1","Q2","Q3","Q4","Q5","Q6")}, "Q7": (ibat**2, 0.0)},
            shunt={r: RSH * cond for r in ("R11","R13","R15")},
            snub={r: sn_w for r in ("R31","R32","R33","R34","R35","R36")},
            cap={"C1": cap_w*0.6, "C2": cap_w*1.1, "C3": cap_w*1.3},
            u2=0.45 + (0.08 if fsw_k == 40 else 0.0),
            cu=[("battm", ibat**2), ("vbus_ABC", ibat**2), ("gnd_ABC", ibat**2),
                ("shA_hs", cond), ("shA_ls", cond), ("spA", cond),
                ("shB_hs", cond), ("shB_ls", cond), ("spB", cond),
                ("shC_hs", cond), ("shC_ls", cond), ("spC", cond)]
        ))

    import gc
    n_sc = len(sc_list)
    qcu25_list = []
    cu_sum25_list = []
    q_const_list = []
    for sc in sc_list:
        qcu25 = np.zeros(bd.N)
        cu_sum25 = 0.0
        for mkey, i2 in sc["cu"]:
            h, r1 = jmaps[mkey]
            qcu25 += h * i2
            cu_sum25 += r1 * i2
        qcu25_list.append(qcu25)
        cu_sum25_list.append(cu_sum25)
        qc = np.zeros(bd.n)
        for rk, w in sc["shunt"].items():
            qc[shunt_nd[rk]] = w
        for snk, w in sc["snub"].items():
            qc[snub_nd[snk]] = w
        for ck, w in sc["cap"].items():
            qc[cap_nd[ck]] = w
        qc[u2_j] = sc["u2"]
        q_const_list.append(qc)

    T_all = [np.zeros(bd.n) for _ in range(n_sc)]
    recs = [[] for _ in range(n_sc)]
    t = 0.0
    for dt, upto in dts_all:
        active = [idx_s for idx_s, sc in enumerate(sc_list) if t < sc["tend"] - 1e-12]
        if not active:
            break
        ts_lu = time.time()
        lu = spl.splu((bd.G + sp.diags(bd.C / dt)).tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
        print(f"Factorized dt={dt} in {time.time()-ts_lu:.1f}s (active={len(active)})", flush=True)
        while t < upto - 1e-12:
            t_next = t + dt
            for idx_s in active:
                sc = sc_list[idx_s]
                if t >= sc["tend"] - 1e-12:
                    continue
                T = T_all[idx_s]
                Tabs = T + TA
                q = q_const_list[idx_s].copy()
                q[:bd.N] += qcu25_list[idx_s] * cu_factor(Tabs[:bd.N])
                for fk, (a, b) in sc["fet"].items():
                    q[junc[fk]] = a * RDS25 * rds_factor(Tabs[junc[fk]]) + b
                T_new = lu.solve(bd.C / dt * T + q)
                T_all[idx_s] = T_new
                recs[idx_s].append((t_next, *(T_new[idx_] + TA for idx_ in probe_idx)))
            t = t_next
        del lu
        gc.collect()

    out_lines = []
    out_lines.append("=== r1130 全基板 3D有限差分 過渡・定常熱解析結果 (周囲40℃, Rds25=2.4mOhm max, α=0.70, 銅箔温度係数込み) ===")

    for idx_s, sc in enumerate(sc_list):
        cu_sum25 = cu_sum25_list[idx_s]
        rec = np.array(recs[idx_s])
        t_arr = rec[:, 0]

        out_lines.append(f"\n--- [{sc['key']}] {sc['title']} (銅箔損失25℃={cu_sum25:.2f}W) ---")
        fet_p25 = " ".join(f"{k}:{a*RDS25+b:.2f}W" for k, (a, b) in sc["fet"].items())
        out_lines.append(f"  25℃初期FET損失: {fet_p25}")
        sample_ts = [0.5, 1, 2, 5, 10, 20, 30, 60] if sc["tend"] <= 60.1 else [10, 30, 60, 180, 300, 600, 900]
        for k, name in enumerate(probe_names):
            if name.startswith("Q") and name not in sc["fet"]:
                continue
            y = rec[:, 1 + k]
            pts = " ".join(f"{tt:g}s:{np.interp(tt, t_arr, y):.1f}" for tt in sample_ts if tt <= t_arr[-1] + 1e-6)
            extra = ""
            if name.startswith("Q"):
                t150 = t_cross(t_arr, y, 150.0)
                t175 = t_cross(t_arr, y, 175.0)
                extra = f"  | 150℃: {t150:.2f}s, 175℃: {t175:.2f}s"
            out_lines.append(f"  {name:4s}: {pts}{extra}")

    out_file = os.path.join(WORK, "thermal_full_out.txt")
    with open(out_file, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")
    print("\n".join(out_lines))

if __name__ == "__main__":
    run_sim()
