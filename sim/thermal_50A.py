"""2026-11-28 50Aを何秒流せるか（過渡熱）。
使い方: python sim/thermal_50A.py run <stall|rot|rot20|dc> <α> <周囲℃> <秒> [電流A] [VBUS] [kHz]
  例: python sim/thermal_50A.py run stall 0.70 40 60   （1本5分ほど・メモリ3.5GB。並列は2本まで）
  引数なしで実行するとパッケージの同定結果を表示（同定し直すなら refit。30分ほど）
基板: sim/thermal_raster.py が焼いた4層の銅箔（ネット別、0.2mm→0.4mmに粗くする）＋誘電体＋ビア＋両面の自然対流。
FET: パッケージ内部を4段のCauer回路で表し、データシートの過渡熱抵抗（図13 Single Pulse、650mm² 2ozのパッド）に合わせて同定する。
     同定は「データシートの試験基板」を同じ有限差分で作り、パッケージ＋試験基板の合成がZthの読み値に合うように行う。
損失: オン抵抗は最大値2.4mΩ×温度係数（図5）、スイッチングは sim/heat_calc.py と同じ式（IDRIVE 75kΩ、60/120mA）。
推定の多い値: FR4の熱伝導（面内0.8・厚さ方向0.3 W/mK）、ビアのめっき20µm、対流10 W/m²K（片面）、はんだ層。
"""
import json
import math
import os

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.optimize import least_squares

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K_CU, CV_CU = 390.0, 3.45e6
CU_SCALE = 1.0          # 銅の熱伝導の実効係数（データシートの試験基板に合わせて ds_fit で決める）
RJC_MAX = 1.3
K_FRZ, K_FRXY, CV_FR = 0.3, 0.8, 1.9e6
T_PLATE = 20e-6
H_CONV = 10.0
TA = 40.0
OUT = os.path.join(ROOT, "sim", "run", "thermal")
os.makedirs(OUT, exist_ok=True)

# データシート図13 Single Pulse の読み値（原本p.5を200dpiで読んだ。±10%程度）
ZTH_T = np.array([1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1, 1, 10, 100, 1000])
ZTH_V = np.array([0.0089, 0.030, 0.070, 0.26, 0.94, 3.4, 8.2, 17.8, 34, 40])


class Board:
    """格子の熱回路。ノード = 層×格子 + 追加の集中ノード"""

    def __init__(self, net, S, tcu, tdi, vias, X0=0.0, Y0=0.0):
        self.net, self.S, self.tcu, self.tdi = net, S, tcu, tdi
        self.X0, self.Y0 = X0, Y0
        L, NY, NX = net.shape
        self.L, self.NY, self.NX = L, NY, NX
        self.N = L * NY * NX
        A = (S * 1e-3) ** 2          # 座標はmm、物性はSI
        idx = np.arange(self.N).reshape(L, NY, NX)
        rows, cols, vals = [], [], []

        def add(a, b, g):
            rows.extend([a, b]); cols.extend([b, a]); vals.extend([-g, -g])
            rows.extend([a, b]); cols.extend([a, b]); vals.extend([g, g])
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
        # 対流（上面L1・下面L4）
        conv = np.zeros(self.N)
        conv[idx[0].ravel()] += H_CONV * A
        conv[idx[L - 1].ravel()] += H_CONV * A
        # ビア: そのネットの銅がある層どうしを、間の誘電体の厚さぶんの胴でつなぐ
        nvia = 0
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
            nvia += 1
        self.nvia = nvia
        self.rows, self.cols, self.vals = rows, cols, vals
        self.cap = list(cap.ravel())
        self.conv = list(conv)
        self.idx = idx
        self.extra = 0

    def cell(self, l, x, y):
        return self.idx[l, int((y - self.Y0) / self.S), int((x - self.X0) / self.S)]

    def box_cells(self, l, box, code=None):
        x0, y0, x1, y1 = box
        i0, i1 = int((x0 - self.X0) / self.S), int((x1 - self.X0) / self.S) + 1
        j0, j1 = int((y0 - self.Y0) / self.S), int((y1 - self.Y0) / self.S) + 1
        sel = self.idx[l, j0:j1, i0:i1]
        if code is not None:
            m = self.net[l, j0:j1, i0:i1] == code
            if m.any():
                sel = sel[m]
        return sel.ravel()

    def node(self, c):
        n = self.N + self.extra
        self.extra += 1
        self.cap.append(c)
        self.conv.append(0.0)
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
    """Cauer 4段: 接合→…→ケース（ドレインパッドの裏）→パッドの格子。p = [R1..R4, C1..C4]"""
    R, C = p[:4], p[4:]
    nodes = [bd.node(C[k]) for k in range(4)]
    for k in range(3):
        bd.link(nodes[k], nodes[k + 1], 1 / R[k])
    case = bd.node(1e-6)
    bd.link(nodes[3], case, 1 / R[3])
    bd.link_many(case, cells, case_g)
    return nodes[0], case


def transient(bd, power, t_end, probes, dts=((1e-7, 1e-6), (1e-6, 1e-5), (1e-5, 1e-4), (1e-4, 1e-3), (1e-3, 1e-2), (1e-2, .1), (.02, 1), (.1, 10), (1, 100), (10, 1e9))):
    """後退Euler。power(t, T) -> 発熱ベクトル（W）。dtsは(dt, ここまで)の並び"""
    T = np.zeros(bd.n)
    t = 0.0
    rec = []
    for dt, upto in dts:
        if t >= t_end:
            break
        lu = spl.splu((bd.G + sp.diags(bd.C / dt)).tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
        while t < min(upto, t_end) - 1e-15:
            q = power(t, T + TA)
            T = lu.solve(bd.C / dt * T + q)
            t += dt
            rec.append((t, *(T[i] + TA for i in probes)))
    return np.array(rec)


# ---------- 1) データシートの試験基板でパッケージを同定 ----------
def ds_board(S=0.5):
    """データシートの試験基板: FR4 1.6mm（9ノードに分割）の上に 650mm² 2oz のパッド。
    板の大きさは不明なので50mm角（10秒までのZthにはほぼ効かない。定常値は合わせない）"""
    W = Hh = 50.0
    NX, NY = int(W / S), int(Hh / S)
    nl = 9
    net = np.zeros((nl, NY, NX), np.int32)
    a = math.sqrt(650.0)
    x0, y0 = (W - a) / 2, (Hh - a) / 2
    net[0, int(y0 / S):int((y0 + a) / S), int(x0 / S):int((x0 + a) / S)] = 1
    bd = Board(net, S, [70e-6] + [0.0] * (nl - 1), [1.6e-3 / (nl - 1)] * (nl - 1), [])
    pad = (W / 2 - 2.2, Hh / 2 - 2.6, W / 2 + 2.2, Hh / 2 + 2.6)
    return bd, bd.box_cells(0, pad)


def talbot(F, t, M=32):
    """固定Talbot法の数値逆ラプラス変換"""
    r = 2 * M / (5 * t)
    th = np.pi * np.arange(1, M) / M
    s = r * th * (1 / np.tan(th) + 1j)
    sig = th + (th / np.tan(th) - 1) / np.tan(th)
    return r / M * (0.5 * np.exp(r * t) * F(np.array([r + 0j]))[0].real + np.sum(np.real(np.exp(t * s) * F(s) * (1 + 1j * sig))))


def ladder_z(p, zb):
    R, C = p[:4], p[4:]

    def Z(s):
        z = R[3] + zb(s)
        for k in (3, 2, 1, 0):
            z = 1 / (s * C[k] + 1 / z)
            if k:
                z = R[k - 1] + z
        return z
    return Z


def ds_board_resp(alpha):
    """試験基板の「ケース」点から見た応答（1W）を時間で解き、Foster和（解析式）に直す"""
    global CU_SCALE
    f = os.path.join(OUT, "dsboard_%.2f.npy" % alpha)
    if not os.path.exists(f):
        CU_SCALE = alpha
        bd, cells = ds_board()
        case = bd.node(1e-6)
        bd.link_many(case, cells, 24.0)
        bd.finish()
        CU_SCALE = 1.0
        q = np.zeros(bd.n); q[case] = 1.0
        rec = transient(bd, lambda t, T: q, 3000.0, [case])
        np.save(f, rec)
    rec = np.load(f)
    tb, zb = rec[:, 0], rec[:, 1] - TA
    tau = np.logspace(-7, 4, 34)
    from scipy.optimize import nnls
    A = 1 - np.exp(-tb[:, None] / tau[None, :])
    w = 1 / np.maximum(zb, 1e-4)
    rb, _ = nnls(A * w[:, None], zb * w)
    zbs = lambda s: np.sum(rb[None, :] / (1 + s[:, None] * tau[None, :]), axis=1)
    return tb, zb, zbs


# 2026-11-28 の同定結果（sim/run はgit管理外なので、計算し直さずに使えるよう写しておく。同定し直すなら refit を付けて実行）
PKG_FIT = dict(alpha=0.7, p=[0.00476962, 0.02680787, 0.22632152, 1.04211125, 2.917e-05, 0.00013566, 0.00200324, 0.00726755], rjc=1.3, t=[1e-06, 1e-05, 0.0001, 0.001, 0.01, 0.1, 1.0, 10.0, 100.0, 1000.0], z=[0.0089, 0.03, 0.07, 0.26, 0.9401, 3.3984, 8.2845, 14.4783, 33.6507, 47.6497], zth=[0.0089, 0.03, 0.07, 0.26, 0.94, 3.4, 8.2, 17.8, 34.0, 40.0])


def ds_fit(alphas=(1.0, 0.7, 0.5, 0.35)):
    """パッケージ（RθJC合計≤1.3）と銅の係数αを、データシートのZth（1µs〜10s）に合わせる（1回30分ほど）"""
    import sys
    f = os.path.join(OUT, "pkg_fit.json")
    if os.path.exists(f):
        return json.load(open(f))
    if "refit" not in sys.argv:
        return PKG_FIT
    rows = []
    for a in alphas:
        tb, zb, zbs = ds_board_resp(a)

        def model(lp, ts=ZTH_T):
            Z = ladder_z(np.exp(lp), zbs)
            return np.array([talbot(lambda s: Z(s) / s, t) for t in ts])

        def res(lp):
            p = np.exp(lp)
            pen = 20 * max(0.0, math.log(sum(p[:4]) / RJC_MAX))
            return np.append(np.log(model(lp)[:8] / ZTH_V[:8]) * np.array([1, 1, 1, 1, 1, 1, 1, .5]), pen)
        best = None
        for p0 in ([0.02, 0.08, 0.35, 0.8, 2e-5, 2e-4, 2e-3, 2e-2], [0.01, 0.05, 0.3, 0.9, 1e-5, 3e-4, 5e-3, 5e-2],
                   [0.03, 0.15, 0.5, 0.6, 5e-5, 1e-3, 1e-2, 0.1]):
            r = least_squares(res, np.log(p0), bounds=(np.log(1e-8), np.log(10)), max_nfev=400)
            if best is None or r.cost < best.cost:
                best = r
        p = list(np.exp(best.x))
        rows.append(dict(alpha=a, cost=best.cost, p=p, z=list(model(best.x)), rjc=sum(p[:4]),
                         board_only=list(np.interp(np.log(ZTH_T), np.log(tb), zb))))
        print("alpha %.2f cost %.4f RθJC %.2f  Z: %s" % (a, best.cost, sum(p[:4]), " ".join("%.2f" % z for z in rows[-1]["z"])), flush=True)
    b = min(rows, key=lambda r: r["cost"])
    out = dict(b, zth=list(ZTH_V), t=list(ZTH_T), all=rows)
    json.dump(out, open(f, "w"), indent=1)
    return out


# ---------- 2) 本基板 ----------
def load_board(coarse=2):
    d = np.load(os.path.join(ROOT, "tools", "build", "thermal_grid.npz"))
    m = json.loads(str(d["meta"]))
    net = d["net"]
    L, NY, NX = net.shape
    ny, nx = NY // coarse, NX // coarse
    sub = net[:, :ny * coarse, :nx * coarse].reshape(L, ny, coarse, nx, coarse).transpose(0, 1, 3, 2, 4).reshape(L, ny, nx, coarse * coarse)
    cn = np.zeros((L, ny, nx), np.int32)
    for l in range(L):
        s = np.sort(sub[l], axis=-1)
        # 多数決（半分以上が同じネットなら銅）
        best = np.zeros((ny, nx), np.int32); cnt = np.zeros((ny, nx), np.int32)
        for k in range(coarse * coarse):
            v = sub[l][..., k]
            c = (sub[l] == v[..., None]).sum(-1)
            upd = (v > 0) & (c > cnt)
            best[upd], cnt[upd] = v[upd], c[upd]
        cn[l] = np.where(cnt * 2 >= coarse * coarse, best, 0)
    S = m["S"] * coarse
    z = np.zeros((1, ny, nx), np.int32)
    cn6 = np.concatenate([cn[0:2], z, z, cn[2:4]])         # L1, L2, コア, コア, L3, L4
    bd = Board(cn6, S, [35e-6, 35e-6, 0, 0, 35e-6, 35e-6], [0.21e-3] + [1.065e-3 / 3] * 3 + [0.21e-3], d["vias"], m["X0"], m["Y0"])
    return bd, m


SIG_CU = 5.8e7


def joule_map(bd, m, code, src, snk):
    """ネットcodeの銅（全層＋ビア）に1Aを src→snk で流したときの、ノードごとの発熱（W/A²）。
    src/snk: [(部品, パッド番号)]。表面実装のパッドはL1、穴のパッド（モーター）は全層で出入りする"""
    P = m["parts"]
    net = bd.net
    L, NY, NX = net.shape
    tcu = bd.tcu
    idx = bd.idx
    on = net == code
    edges = []
    for l in range(L):
        if tcu[l] == 0:
            continue
        g = SIG_CU * tcu[l]
        for ax in (1, 2):
            n_ax = net.shape[ax]
            a = idx[l].take(range(0, n_ax - 1), axis=ax - 1)
            b = idx[l].take(range(1, n_ax), axis=ax - 1)
            ma = on[l].take(range(0, n_ax - 1), axis=ax - 1) & on[l].take(range(1, n_ax), axis=ax - 1)
            edges.append((a[ma], b[ma], np.full(int(ma.sum()), g)))
    d = np.load(os.path.join(ROOT, "tools", "build", "thermal_grid.npz"))
    for x, y, dr, vc in d["vias"]:
        if int(vc) != code:
            continue
        i, j = int((x - bd.X0) / bd.S), int((y - bd.Y0) / bd.S)
        ls = [l for l in range(L) if (net[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
        for la, lb in zip(ls[:-1], ls[1:]):
            gv = SIG_CU * math.pi * dr * T_PLATE / sum(bd.tdi[la:lb])
            edges.append((np.array([idx[la, j, i]]), np.array([idx[lb, j, i]]), np.array([gv])))
    a = np.concatenate([e[0] for e in edges])
    b = np.concatenate([e[1] for e in edges])
    g = np.concatenate([e[2] for e in edges])
    nodes, inv = np.unique(np.concatenate([a, b]), return_inverse=True)
    ai, bi = inv[:a.size], inv[a.size:]
    n = nodes.size
    Gm = sp.csc_matrix((np.concatenate([-g, -g, g, g]), (np.concatenate([ai, bi, ai, bi]), np.concatenate([bi, ai, ai, bi]))), shape=(n, n))
    pos = {int(v): k for k, v in enumerate(nodes)}

    def pad_nodes(ref, num):
        out = []
        for p in P[ref]["pads"]:
            if p["num"] == num and p["code"] == code:
                x0, y0, x1, y1 = p["box"]
                th = ref.startswith("J")
                for l in (range(L) if th else [0]):
                    sl = idx[l, int((y0 - bd.Y0) / bd.S):int((y1 - bd.Y0) / bd.S) + 1, int((x0 - bd.X0) / bd.S):int((x1 - bd.X0) / bd.S) + 1]
                    out += [pos[int(c)] for c in sl.ravel() if int(c) in pos]
        return np.unique(np.array(out, int))
    q = np.zeros(n)
    for ref, num in src:
        nd = pad_nodes(ref, num)
        q[nd] += 1.0 / len(src) / len(nd)
    sk = np.unique(np.concatenate([pad_nodes(ref, num) for ref, num in snk]))
    from scipy.sparse.csgraph import connected_components
    _, lab = connected_components(Gm, directed=False)
    keep = np.setdiff1d(np.where(lab == lab[sk[0]])[0], sk)
    V = np.zeros(n)
    V[keep] = spl.spsolve(Gm[keep][:, keep].tocsc(), q[keep])
    pe = g * (V[ai] - V[bi]) ** 2
    heat = np.zeros(bd.n if hasattr(bd, "n") else bd.N + bd.extra + 1)
    np.add.at(heat, nodes[ai], pe / 2)
    np.add.at(heat, nodes[bi], pe / 2)
    return heat, float(q @ V)


def rds_factor(T):
    """図5（VGS=10V）: 25℃で1.0、100℃で1.4、150℃で1.8、175℃で2.0"""
    return np.interp(T, [-50, 25, 100, 150, 175, 250], [0.7, 1.0, 1.4, 1.8, 2.0, 2.6])


RDS25 = 2.4e-3            # 最大値（標準2.0mΩ）
VB, FSW = 25.2, 20e3
TON, TOFF = 10.5e-9 / 60e-3, 10.5e-9 / 120e-3   # (QGS2+QGD)/IDRIVE
QRR, COSS, VSD, TDT = 60e-9, 1700e-12, 0.8, 600e-9
RSH = 0.5e-3


def psw(i):
    v, f = VB, FSW
    return 0.5 * v * abs(i) * (TON + TOFF) * f + QRR * v * f + COSS * v * v * f


def scenarios(I=50.0):
    """各FETの損失 = a·Rds(T) + b（a: I²×導通率、b: スイッチング・デッドタイム）。シャントは定数W"""
    S = {}
    # (1) BLDC 停止（電流ベクトル固定、最悪角）: A=+50A, B=C=-25A。低速なのでデューティ≈50%
    D = 0.5
    ia, ib = I, I / 2
    S["stall"] = dict(name="BLDC停止（最悪角） A+%gA／B・C−%gA" % (ia, ib),
        fet={"Q1": (ia ** 2 * D, psw(ia)), "Q2": (ia ** 2 * (1 - D), VSD * ia * 2 * TDT * FSW),
             "Q3": (ib ** 2 * D, VSD * ib * 2 * TDT * FSW), "Q4": (ib ** 2 * (1 - D), psw(ib)),
             "Q5": (ib ** 2 * D, VSD * ib * 2 * TDT * FSW), "Q6": (ib ** 2 * (1 - D), psw(ib))},
        shunt={"R11": RSH * ia ** 2 * (1 - D), "R13": RSH * ib ** 2 * (1 - D), "R15": RSH * ib ** 2 * (1 - D)},
        copper=[("Net-(J2-Pin_1)", [("Q1", "1"), ("Q1", "2"), ("Q1", "3")], [("J2", "1")], ia ** 2 * D),
                ("Net-(J2-Pin_1)", [("Q2", "5")], [("J2", "1")], ia ** 2 * (1 - D)),
                ("Net-(C45-Pad2)", [("Q2", "1"), ("Q2", "2"), ("Q2", "3")], [("R11", "1")], ia ** 2 * (1 - D)),
                ("Net-(J3-Pin_1)", [("Q3", "1"), ("Q3", "2"), ("Q3", "3")], [("J3", "1")], ib ** 2 * D),
                ("Net-(J3-Pin_1)", [("Q4", "5")], [("J3", "1")], ib ** 2 * (1 - D)),
                ("Net-(C46-Pad2)", [("Q4", "1"), ("Q4", "2"), ("Q4", "3")], [("R13", "1")], ib ** 2 * (1 - D)),
                ("Net-(J4-Pin_1)", [("Q5", "1"), ("Q5", "2"), ("Q5", "3")], [("J4", "1")], ib ** 2 * D),
                ("Net-(J4-Pin_1)", [("Q6", "5")], [("J4", "1")], ib ** 2 * (1 - D)),
                ("Net-(C47-Pad2)", [("Q6", "1"), ("Q6", "2"), ("Q6", "3")], [("R15", "1")], ib ** 2 * (1 - D))])
    # (2) BLDC 回転（振幅50Aの正弦波、各相 35.4A rms）。1周期で平均
    for key, ipk in (("rot", I), ("rot20", 20.0)):
        irms2 = ipk ** 2 / 2
        cond = irms2 / 2                          # 各FETは半分
        sw = 0.5 * VB * (ipk / math.pi) * (TON + TOFF) * FSW + QRR * VB * FSW + COSS * VB * VB * FSW
        dt = VSD * (ipk / math.pi) * 2 * TDT * FSW
        S[key] = dict(name="BLDC回転 振幅%gA（%.1fA rms）" % (ipk, ipk / math.sqrt(2)),
                      fet={q: (cond, sw + dt) for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6")},
                      shunt={r: RSH * irms2 / 2 for r in ("R11", "R13", "R15")},
                      copper=[(n, [(h, "1"), (h, "2"), (h, "3")], [(j, "1")], irms2 / 2) for n, h, j in
                              (("Net-(J2-Pin_1)", "Q1", "J2"), ("Net-(J3-Pin_1)", "Q3", "J3"), ("Net-(J4-Pin_1)", "Q5", "J4"))]
                      + [(n, [(lo, "5")], [(j, "1")], irms2 / 2) for n, lo, j in
                         (("Net-(J2-Pin_1)", "Q2", "J2"), ("Net-(J3-Pin_1)", "Q4", "J3"), ("Net-(J4-Pin_1)", "Q6", "J4"))]
                      + [(n, [(lo, "1"), (lo, "2"), (lo, "3")], [(r, "1")], irms2 / 2) for n, lo, r in
                         (("Net-(C45-Pad2)", "Q2", "R11"), ("Net-(C46-Pad2)", "Q4", "R13"), ("Net-(C47-Pad2)", "Q6", "R15"))])
    # (3) ブラシ付き 735、B–C、C相をPWM（C高側スイッチ・C低側同期整流）、B低側は常時オン。停動近く D=0.23
    i = I
    D = (i * (0.115 + 2 * RDS25 * 1.4 + RSH)) / VB
    S["dc"] = dict(name="ブラシ付き735 %gA（B低側常時オン、C相PWM D=%.2f）" % (i, D),
        fet={"Q5": (i ** 2 * D, psw(i)), "Q6": (i ** 2 * (1 - D), VSD * i * 2 * TDT * FSW), "Q4": (i ** 2, 0.0)},
        shunt={"R13": RSH * i ** 2, "R15": RSH * i ** 2 * (1 - D)},
        copper=[("Net-(J3-Pin_1)", [("Q4", "5")], [("J3", "1")], i ** 2),
                ("Net-(C46-Pad2)", [("Q4", "1"), ("Q4", "2"), ("Q4", "3")], [("R13", "1")], i ** 2),
                ("Net-(J4-Pin_1)", [("Q5", "1"), ("Q5", "2"), ("Q5", "3")], [("J4", "1")], i ** 2 * D),
                ("Net-(J4-Pin_1)", [("Q6", "5")], [("J4", "1")], i ** 2 * (1 - D)),
                ("Net-(C47-Pad2)", [("Q6", "1"), ("Q6", "2"), ("Q6", "3")], [("R15", "1")], i ** 2 * (1 - D))])
    return S


def run_board(sc, t_end=60.0, t0_board=None):
    pf = ds_fit()["p"]
    bd, m = load_board()
    P = m["parts"]
    junc, probes, names = {}, [], []
    for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6"):
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        cells = bd.box_cells(0, pad5["box"], pad5["code"])
        j, _ = fet_package(bd, pf, cells)
        junc[q] = j
    shunt_cells = {}
    for r in ("R11", "R13", "R15"):
        # 2512の金属板: 本体（約0.03 J/K、推定）を両端のパッドへ
        n = bd.node(0.03)
        cells = np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]])
        bd.link_many(n, cells, 2.0)
        shunt_cells[r] = n
    ntc = {k: bd.cell(0, *P[k]["pos"]) for k in ("TH1", "TH2", "TH3", "U2", "U3")}
    codes = {v: int(k) for k, v in m["names"].items()}
    qcu = np.zeros(bd.N)
    cu_w = {}
    for netname, src, snk, i2 in sc.get("copper", []):
        h, r1 = joule_map(bd, m, codes[netname], src, snk)
        qcu += h[:bd.N] * i2
        cu_w["%s %s→%s (%.3fmΩ)" % (netname.replace("Net-", ""), src[0][0], snk[0][0], r1 * 1e3)] = float(r1 * i2)
    run_board.cw = cu_w
    bd.finish()
    fet = sc["fet"]
    order = list(junc)
    probes = [junc[q] for q in order] + [shunt_cells[r] for r in shunt_cells] + [ntc[k] for k in ntc]
    labels = order + list(shunt_cells) + list(ntc)

    def power(t, T):
        q = np.zeros(bd.n)
        q[:bd.N] = qcu
        for k, (a, b) in fet.items():
            q[junc[k]] = a * RDS25 * rds_factor(T[junc[k]]) + b
        for k, w in sc["shunt"].items():
            q[shunt_cells[k]] = w
        return q
    rec = transient(bd, power, t_end, probes, dts=((1e-4, 1e-3), (1e-3, .05), (.01, 1), (.05, 10), (.5, 120), (5, 1e9)))
    return labels, rec, bd


def t_cross(t, y, lim):
    k = np.argmax(y >= lim)
    if y[k] < lim:
        return float("inf")
    if k == 0:
        return t[0]
    return t[k - 1] + (lim - y[k - 1]) * (t[k] - t[k - 1]) / (y[k] - y[k - 1])


def tag(key, alpha, ta, I=50.0):
    return "%s_a%.2f_ta%d" % (key, alpha, ta) + ("" if (I == 50 and VB == 25.2 and FSW == 20e3) else "_I%g_V%g_f%g" % (I, VB, FSW / 1e3))


def report(key, alpha, ta, I=50.0):
    sc = scenarios(I)[key]
    rec = np.load(os.path.join(OUT, "rec_%s.npy" % tag(key, alpha, ta, I)))
    labels = json.load(open(os.path.join(OUT, "labels.json")))
    print("\n== %s  (周囲%d℃、%gV、%gkHz、銅の係数α=%.2f)" % (sc["name"], ta, VB, FSW / 1e3, alpha))
    print("   損失(25℃) " + " ".join("%s %.1fW" % (k, a * RDS25 + b) for k, (a, b) in sc["fet"].items())
          + " | シャント " + " ".join("%s %.2fW" % kv for kv in sc["shunt"].items()))
    fcw = os.path.join(OUT, "copper_%s.json" % tag(key, alpha, ta, I))
    if os.path.exists(fcw):
        cw = json.load(open(fcw, encoding="utf-8"))
        print("   銅箔の発熱（25℃） 計%.2fW: " % sum(cw.values()) + "、".join("%s %.2fW" % kv for kv in cw.items()))
    t = rec[:, 0]
    for k, lab in enumerate(labels):
        y = rec[:, 1 + k]
        if lab.startswith("Q") and lab not in sc["fet"]:
            continue
        s = "   %-4s" % lab + " ".join("%gs:%.0f" % (tt, np.interp(tt, t, y)) for tt in (0.1, 0.5, 1, 2, 5, 10, 30, 60, 300, 900) if tt <= t[-1])
        if lab.startswith("Q"):
            s += "  | 150℃まで %.2fs、175℃まで %.2fs" % (t_cross(t, y, 150), t_cross(t, y, 175))
        print(s)


if __name__ == "__main__":
    import sys
    fit = ds_fit()
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        key, alpha, ta, tend = sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5])
        I = float(sys.argv[6]) if len(sys.argv) > 6 else 50.0
        if len(sys.argv) > 7:
            VB = float(sys.argv[7])
        if len(sys.argv) > 8:
            FSW = float(sys.argv[8]) * 1e3
        CU_SCALE = alpha
        TA = ta
        labels, rec, bd = run_board(scenarios(I)[key], t_end=tend)
        np.save(os.path.join(OUT, "rec_%s.npy" % tag(key, alpha, ta, I)), rec)
        json.dump(labels, open(os.path.join(OUT, "labels.json"), "w"))
        json.dump(run_board.cw, open(os.path.join(OUT, "copper_%s.json" % tag(key, alpha, ta, I)), "w", encoding="utf-8"), ensure_ascii=False)
        report(key, alpha, ta, I)
    elif len(sys.argv) > 1 and sys.argv[1] == "report":
        report(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]))
    else:
        print("パッケージ同定 α=%.2f R=%s C=%s RθJC合計=%.2f" % (fit["alpha"], ["%.3f" % x for x in fit["p"][:4]], ["%.1e" % x for x in fit["p"][4:]], fit["rjc"]))
        for t, z, zd in zip(fit["t"], fit["z"], fit["zth"]):
            print("  t=%-7g 試験基板モデル %.3f  データシート %.3f" % (t, z, zd))
