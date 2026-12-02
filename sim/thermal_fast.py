"""熱の定格を速く出す（2026-12-02）。review/r1130/work_opus/thermal_cu.py と同じ基板モデル（grid02、Q7・電池経路の銅込み、放熱板オプション）を、
重ね合わせで解く。熱回路は線形で、非線形はFETのオン抵抗の温度係数だけなので:
  1) 見たい点（Q1〜Q7の接合部とTH1〜TH3）に1Wの階段を入れた過渡を1回だけ解き（10本の右辺）、
     相反性（G・Cが対称なので「源k→点j」＝「源j→点k」、後退Eulerでも成り立つ）で、全ての発熱源（FET・シャント・銅の各経路）から各点への階段応答を得る。
  2) 条件・電流ごとに、FETの損失 P=a·I²·Rds25·f(Tj)+b を、応答との畳み込み（FFT）で固定点反復して解く。1条件0.1秒程度。
使い方: python sim/thermal_fast.py build [none|plate]   → sim/run/rating/resp_<hs>.npz
        python sim/thermal_fast.py check                 → thermal_cu.py の結果と突き合わせ
        python sim/thermal_fast.py rating                → 連続・瞬間の定格表"""
import json, math, os, sys, time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "sim", "run", "rating"); os.makedirs(OUT, exist_ok=True)
sys.argv = [sys.argv[0], ROOT] + sys.argv[1:]
sys.path.insert(0, os.path.join(ROOT, "review", "r1130", "work_opus"))
import thermal_cu as TC   # noqa: E402
T5 = TC.T5
SUF = "" if abs(TC.CU_I - 35e-6) < 1e-9 else "_i%d" % round(TC.CU_I * 1e6)   # 2026-12-02 内層0.5oz（CU_I=18e-6）は resp_<hs>_i18.npz
CU_NAME = "内層1oz" if not SUF else "内層%gµm" % round(TC.CU_I * 1e6)
FETS = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]
PROBE_EXTRA = ["TH1", "TH2", "TH3"]
SCEN = ("stall", "rot50", "dc50", "dc30")


def cu_key(e):
    net, src, snk, _ = e
    return "%s|%s|%s" % (net, ",".join("%s.%s.%.4f" % s for s in src), ",".join("%s.%s" % s for s in snk))


def build(hs):
    T5.CU_SCALE = 0.7
    if hs != "none":
        os.environ["HS"] = hs
    pf = T5.PKG_FIT["p"]
    bd, m, vias = TC.load_board()
    P = m["parts"]
    junc = {}
    for q in FETS:
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        junc[q], _ = T5.fet_package(bd, pf, bd.box_cells(0, pad5["box"], pad5["code"]))
    shn = {}
    for r in ("R11", "R13", "R15"):
        n = bd.node(0.03)
        bd.link_many(n, np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]]), 2.0)
        shn[r] = n
    ntc = {k: bd.cell(0, *P[k]["pos"]) for k in PROBE_EXTRA}
    codes = {v: int(k) for k, v in m["names"].items()}
    # 全条件の銅の経路（単位 i²=1 の発熱分布）
    maps = {}
    for key in SCEN:
        os.environ["IAMP"] = "30"
        for e in TC.scen(key)["cu"]:
            k = cu_key(e)
            if k not in maps:
                h, r1 = TC.joule_map(bd, m, vias, codes[e[0]], e[1], e[2])
                maps[k] = h
    if hs != "none":
        # thermal_cu.run の放熱板と同じ
        HS = hs
        KP, TP = 3.0, 0.5e-3
        x0, y0, x1, y1 = 8, 51, 68, 71
        Cp, Ga = (2.43e6 * 70e-3 * 25e-3 * 3e-3, 10.0 * 2 * 70e-3 * 25e-3) if HS == "plate" else (50.0, 1.0)
        Lb = bd.L - 1
        A = (bd.S * 1e-3) ** 2
        i0, i1 = int((x0 - bd.X0) / bd.S), int((x1 - bd.X0) / bd.S) + 1
        j0, j1 = int((y0 - bd.Y0) / bd.S), int((y1 - bd.Y0) / bd.S) + 1
        sel = bd.idx[Lb, j0:j1, i0:i1][bd.net[Lb, j0:j1, i0:i1] > 0].ravel()
        hp = bd.node(Cp); bd.conv[hp] = Ga
        for c in sel:
            bd.link(hp, int(c), KP / TP * A)
    bd.finish()
    n = bd.n
    probes = [junc[q] for q in FETS] + [ntc[k] for k in PROBE_EXTRA]
    # 発熱源の行列（列: FET7・シャント3・銅の経路）
    src_names = FETS + ["R11", "R13", "R15"] + list(maps)
    cols = []
    for q in FETS:
        v = np.zeros(n); v[junc[q]] = 1; cols.append(v)
    for r in ("R11", "R13", "R15"):
        v = np.zeros(n); v[shn[r]] = 1; cols.append(v)
    for k in maps:
        v = np.zeros(n); v[:bd.N] = maps[k]; cols.append(v)
    Q = np.array(cols).T                       # n × ns
    E = np.zeros((n, len(probes)))
    for j, p in enumerate(probes):
        E[p, j] = 1.0
    dts = ((1e-3, 1e-2), (2e-3, .05), (.01, 1), (.05, 10), (.5, 120), (5, 3600))
    T = np.zeros((n, len(probes)))
    t, ts, R = 0.0, [0.0], [np.zeros((len(src_names), len(probes)))]
    for dt, upto in dts:
        lu = spl.splu((bd.G + sp.diags(bd.C / dt)).tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
        while t < upto - 1e-12:
            T = lu.solve(bd.C[:, None] / dt * T + E)
            t += dt
            ts.append(t); R.append(Q.T @ T)    # R[k, j] = 源kに1W → 点jの温度上昇
    np.savez(os.path.join(OUT, "resp_%s%s.npz" % (hs, SUF)), t=np.array(ts), R=np.array(R), src=np.array(src_names), probes=np.array(FETS + PROBE_EXTRA))


class Model:
    def __init__(self, hs, dt=0.01, tend=1800.0):
        d = np.load(os.path.join(OUT, "resp_%s%s.npz" % (hs, SUF)))
        self.src = list(d["src"]); self.probes = list(d["probes"])
        self.tc, self.R = d["t"], d["R"]          # 粗い時刻、(nt, 源, 点)
        tg = np.arange(0, tend + dt / 2, dt)
        self.t, self.dt = tg, dt
        S = np.empty((tg.size, 7, len(self.probes)))
        for k in range(7):
            for j in range(len(self.probes)):
                S[:, k, j] = np.interp(tg, self.tc, self.R[:, k, j])
        h = np.diff(S, axis=0, prepend=0.0)       # 区間[t-dt,t]の1W → 時刻tの上昇
        self.nf = 1 << int(np.ceil(np.log2(2 * tg.size)))
        self.H = np.fft.rfft(h, n=self.nf, axis=0)

    def sim(self, key, I, ta=40.0, prof=None, iters=15):
        """prof(t)→電流の倍率（Noneなら一定）。戻り値: 時刻、温度(nt×点)、条件"""
        os.environ["IAMP"] = repr(float(I))
        sc = TC.scen(key)
        t, nt, nf = self.t, self.t.size, self.nf
        Rfix = np.zeros((self.tc.size, len(self.probes)))
        for e in sc["cu"]:
            Rfix += e[3] * self.R[:, self.src.index(cu_key(e)), :]
        for r, w in sc["shunt"].items():
            Rfix += w * self.R[:, self.src.index(r), :]
        Sfix = np.array([np.interp(t, self.tc, Rfix[:, j]) for j in range(len(self.probes))]).T
        if prof is None:
            sc_ = np.ones(nt); Tfix = Sfix
        else:
            sc_ = np.array([prof(x) for x in t])
            hfix = np.diff(Sfix, axis=0, prepend=0.0)
            Tfix = np.fft.irfft(np.fft.rfft(hfix, n=nf, axis=0) * np.fft.rfft(sc_ ** 2, n=nf)[:, None], n=nf, axis=0)[:nt]
        a = np.array([sc["fet"].get(q, (0, 0))[0] for q in FETS])
        b = np.array([sc["fet"].get(q, (0, 0))[1] for q in FETS])
        Tj = np.full((nt, 7), ta)
        for _ in range(iters):
            Pw = a * T5.RDS25 * T5.rds_factor(Tj) * sc_[:, None] ** 2 + b * sc_[:, None]
            Tall = ta + Tfix + np.fft.irfft(np.einsum("fk,fkj->fj", np.fft.rfft(Pw, n=nf, axis=0), self.H), n=nf, axis=0)[:nt]
            Tnew = np.minimum(Tall[:, :7], 400.0)
            done = np.max(np.abs(Tnew - Tj)) < 0.05
            Tj = Tnew
            if done:
                break
        return t, Tall, sc


def t_cross(t, y, lim):
    k = np.argmax(y >= lim)
    return float("inf") if y[k] < lim else float(t[k])


if __name__ == "__main__":
    cmd = sys.argv[2] if len(sys.argv) > 2 else "rating"
    if cmd == "build":
        hs = sys.argv[3] if len(sys.argv) > 3 else "none"
        t0 = time.time(); build(hs); print("build %s %.0fs" % (hs, time.time() - t0))
    elif cmd == "check":
        M = Model("none", tend=120.0)
        for key, I in (("stall", 25), ("dc30", 30)):
            t, T, sc = M.sim(key, I)
            print(key, I, " ".join("%s %s" % (q, " ".join("%gs:%.0f" % (x, np.interp(x, t, T[:, j])) for x in (1, 5, 10, 30, 60)))
                                   for j, q in enumerate(FETS) if q in sc["fet"]))


RIP = {"stall": 0.24, "rot50": 0.459, "735": 0.5}   # 電解のリップル(Arms)/電流。sim/検証_25A.md の換算（BLDCは最悪の変調率、735はD=0.5、停止は変調率0.07）
CAP_LIM = 9.0                                         # HHXF630ARA820MJA0G×3、20kHz、125℃


def worst(M, key, I, **kw):
    """735 は停動付近（dc50）と全開（dc30）の悪い方"""
    keys = ("dc50", "dc30") if key == "735" else (key,)
    best = None
    for k in keys:
        t, T, sc = M.sim(k, I, **kw)
        y = T[:, :7].max(axis=1)
        tc = t_cross(t, y, 150)
        i = int(np.searchsorted(t, tc)) if tc < t[-1] else -1
        cand = (t, y, k, FETS[int(np.argmax(T[i, :7]))])
        if best is None or tc < t_cross(*best[:2], 150) or (tc == float("inf") == t_cross(*best[:2], 150) and y[-1] > best[1][-1]):
            best = cand
    return best


def rating(hs):
    M = Model(hs, tend=3600.0)
    print("\n==== %s（周囲40℃・25.2V・20kHz・%s・Rds最大、BLDC回転は変調率1） ====" % ("放熱なし" if hs == "none" else "放熱板（70×25×3mmアルミ・自然対流）", CU_NAME))
    for key, name in (("stall", "BLDC停止・保持（最悪角）"), ("rot50", "BLDC回転（高速）"), ("735", "ブラシ付き735（停動付近／全開の悪い方）")):
        # 連続: 3600秒後に一番熱いFETが125℃
        lo, hi = 2.0, 60.0
        for _ in range(14):
            mid = (lo + hi) / 2
            t, y, k, q = worst(M, key, mid)
            lo, hi = (mid, hi) if y[-1] < 125 else (lo, mid)
        cont = lo
        t, y, k, q = worst(M, key, cont)
        slope = (y[-1] - np.interp(t[-1] - 600, t, y)) / 600 * 60
        capI = CAP_LIM / RIP[key]
        print("%s\n  連続（FET 125℃）: %.1fA（%s、%s、最後の10分の上昇 %.1f℃/分）／電解のリップル9Arms: %.1fA → 連続 %.1fA" % (
            name, cont, q, k, slope, capI, min(cont, capI)))
        # 瞬間: 冷えた状態から／連続の6割で温まった状態から、150℃まで
        row = []
        for I in (20, 25, 30, 35, 40, 50):
            t, y, k, q = worst(M, key, I)
            tc = t_cross(t, y, 150)
            I0 = 0.6 * min(cont, capI)
            t2, y2, k2, q2 = worst(M, key, I, prof=lambda x, I0=I0, I=I: (I0 / I) if x < 1800 else 1.0)
            tw = t_cross(t2, y2, 150) - 1800
            row.append("%gA: %s／%s（%s）" % (I, ("%.1f秒" % tc) if tc < 3600 else "到達せず", ("%.1f秒" % tw) if tw < 1800 else "到達せず", q))
        print("  150℃まで（冷えた状態／%.0fAで30分温めた後）: " % (0.6 * min(cont, capI)) + "、".join(row), flush=True)


if __name__ == "__main__" and len(sys.argv) > 2 and sys.argv[2] == "rating":
    for hs in (sys.argv[3:] or ["none", "plate"]):
        rating(hs)
