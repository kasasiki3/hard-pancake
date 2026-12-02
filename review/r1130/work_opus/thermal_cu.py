"""査読r1130: 逆接保護Q7の温度（sim/thermal_50A.py の過渡熱モデルを、今の基板の格子 grid02.npz で回し、Q7を発熱源に足す）
使い方: python thermal_q7.py <ROOT> <シナリオ> <周囲℃> <秒>
  シナリオ: rot50  BLDC回転 振幅50A（35.4A rms）、高速（変調率1・力率1）→ 電池電流 1.2247×35.4=43.3A
            rot20  BLDC回転 振幅20A（14.1A rms）、高速 → 電池電流 17.3A
            dc30   ブラシ付き735 B–C、30A、デューティ1（全開・高負荷）→ Q4・Q5・Q7が同じ30A
            dc50lo ブラシ付き735 50A 停動近く D=0.23（sim/thermal_50A.py の dc と同じ）→ 電池電流 11.6A
パッケージ（Cauer 4段）・損失の式・物性は sim/thermal_50A.py をそのまま使う（import して関数を借りる）。
足したもの: Q7（ドレインパッド=BATT-の島）、銅箔の発熱に BATT-（XT60−→Q7ドレイン）、GND（シャントのGND端→Q7ソース）、
VBUS（XT60+→高側ドレイン3個に1/3ずつ）。電池電流の各相への配分は時間平均の1/3（実際は時間で偏るので発熱はこれ以上）。
"""
import json, math, os, sys
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = sys.argv[1]
sys.path.insert(0, os.path.join(ROOT, "sim"))
import thermal_50A as T5   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
CU_O = float(os.environ.get("CU_O", "35e-6")); CU_I = float(os.environ.get("CU_I", "35e-6"))
GRID = os.path.join(HERE, os.environ.get("GRID", "grid02.npz"))   # 2026-12-02 パッド内ビアの比較のため差し替え可能に


def load_board(coarse=2):
    d = np.load(GRID)
    m = json.loads(str(d["meta"]))
    net = d["net"]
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
    z = np.zeros((1, ny, nx), np.int32)
    cn6 = np.concatenate([cn[0:2], z, z, cn[2:4]])
    bd = T5.Board(cn6, S, [CU_O, CU_I, 0, 0, CU_I, CU_O], [0.21e-3] + [1.065e-3 / 3] * 3 + [0.21e-3], d["vias"], m["X0"], m["Y0"])
    return bd, m, d["vias"]


def joule_map(bd, m, vias, code, src, snk):
    """sim/thermal_50A.py の joule_map と同じ（ビアの表だけ grid02 から取る）"""
    P = m["parts"]; net = bd.net; L, NY, NX = net.shape; idx = bd.idx
    on = net == code
    edges = []
    for l in range(L):
        if bd.tcu[l] == 0:
            continue
        g = T5.SIG_CU * bd.tcu[l]
        for ax in (1, 2):
            n_ax = net.shape[ax]
            a = idx[l].take(range(0, n_ax - 1), axis=ax - 1); b = idx[l].take(range(1, n_ax), axis=ax - 1)
            ma = on[l].take(range(0, n_ax - 1), axis=ax - 1) & on[l].take(range(1, n_ax), axis=ax - 1)
            edges.append((a[ma], b[ma], np.full(int(ma.sum()), g)))
    for x, y, dr, vc in vias:
        if int(vc) != code:
            continue
        i, j = int((x - bd.X0) / bd.S), int((y - bd.Y0) / bd.S)
        ls = [l for l in range(L) if (net[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
        for la, lb in zip(ls[:-1], ls[1:]):
            gv = T5.SIG_CU * math.pi * dr * T5.T_PLATE / sum(bd.tdi[la:lb])
            edges.append((np.array([idx[la, j, i]]), np.array([idx[lb, j, i]]), np.array([gv])))
    a = np.concatenate([e[0] for e in edges]); b = np.concatenate([e[1] for e in edges]); g = np.concatenate([e[2] for e in edges])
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
    for ref, num, w in src:
        nd = pad_nodes(ref, num)
        q[nd] += w / len(nd)
    sk = np.unique(np.concatenate([pad_nodes(ref, num) for ref, num in snk]))
    from scipy.sparse.csgraph import connected_components
    _, lab = connected_components(Gm, directed=False)
    keep = np.setdiff1d(np.where(lab == lab[sk[0]])[0], sk)
    V = np.zeros(n)
    V[keep] = spl.spsolve(Gm[keep][:, keep].tocsc(), q[keep])
    pe = g * (V[ai] - V[bi]) ** 2
    heat = np.zeros(bd.N + 64)
    np.add.at(heat, nodes[ai], pe / 2)
    np.add.at(heat, nodes[bi], pe / 2)
    return heat[:bd.N], float(q @ V)


MOD = 1.0   # 変調率（電池電流 = 3/√6·m·I相rms·cosφ、cosφ=1）


def scen(key):
    VB, FSW, RDS = T5.VB, T5.FSW, T5.RDS25
    psw = T5.psw
    S = {}
    if key in ("rot50", "rot20"):
        ipk = float(os.environ["IAMP"]) if os.environ.get("IAMP") else (50.0 if key == "rot50" else 20.0)
        irms2 = ipk ** 2 / 2
        ibat = 3 / math.sqrt(6) * MOD * math.sqrt(irms2)       # 変調率MOD・力率1
        cond = irms2 / 2
        sw = 0.5 * VB * (ipk / math.pi) * (T5.TON + T5.TOFF) * FSW + T5.QRR * VB * FSW + T5.COSS * VB * VB * FSW
        dt = T5.VSD * (ipk / math.pi) * 2 * T5.TDT * FSW
        fet = {q: (cond, sw + dt) for q in ("Q1", "Q2", "Q3", "Q4", "Q5", "Q6")}
        fet["Q7"] = (ibat ** 2, 0.0)
        cu = [(n, [(h, "1", 1 / 3), (h, "2", 1 / 3), (h, "3", 1 / 3)], [(j, "1")], irms2 / 2) for n, h, j in
              (("Net-(J2-Pin_1)", "Q1", "J2"), ("Net-(J3-Pin_1)", "Q3", "J3"), ("Net-(J4-Pin_1)", "Q5", "J4"))]
        cu += [(n, [(lo, "5", 1.0)], [(j, "1")], irms2 / 2) for n, lo, j in
               (("Net-(J2-Pin_1)", "Q2", "J2"), ("Net-(J3-Pin_1)", "Q4", "J3"), ("Net-(J4-Pin_1)", "Q6", "J4"))]
        cu += [(n, [(lo, "1", 1 / 3), (lo, "2", 1 / 3), (lo, "3", 1 / 3)], [(r, "1")], irms2 / 2) for n, lo, r in
               (("Net-(C45-Pad2)", "Q2", "R11"), ("Net-(C46-Pad2)", "Q4", "R13"), ("Net-(C47-Pad2)", "Q6", "R15"))]
        shunt = {r: T5.RSH * irms2 / 2 for r in ("R11", "R13", "R15")}
        name = "BLDC回転 振幅%gA（%.1fA rms、変調率%.2f・力率1で電池電流%.1fA）" % (ipk, math.sqrt(irms2), MOD, ibat)
        split = [("R11", "2", 1 / 3), ("R13", "2", 1 / 3), ("R15", "2", 1 / 3)]
        hs = [("Q1", "5", 1 / 3), ("Q3", "5", 1 / 3), ("Q5", "5", 1 / 3)]
    elif key == "stall":
        # 2026-12-02 BLDC停止・最悪角（A=+I、B・C=−I/2、デューティ≈0.5）。sim/thermal_50A.py の stall と同じ損失。電池電流はモーターの銅損だけでほぼ0
        ia, ib, D = (float(os.environ.get("IAMP", "50")),) * 2 + (0.5,)
        ib = ia / 2
        dtl = lambda i: T5.VSD * i * 2 * T5.TDT * FSW
        fet = {"Q1": (ia ** 2 * D, psw(ia)), "Q2": (ia ** 2 * (1 - D), dtl(ia)), "Q3": (ib ** 2 * D, dtl(ib)), "Q4": (ib ** 2 * (1 - D), psw(ib)),
               "Q5": (ib ** 2 * D, dtl(ib)), "Q6": (ib ** 2 * (1 - D), psw(ib))}
        ibat = 0.0
        cu = []
        for (net_o, h, j, net_s, lo, r), i in ((("Net-(J2-Pin_1)", "Q1", "J2", "Net-(C45-Pad2)", "Q2", "R11"), ia),
                                              (("Net-(J3-Pin_1)", "Q3", "J3", "Net-(C46-Pad2)", "Q4", "R13"), ib),
                                              (("Net-(J4-Pin_1)", "Q5", "J4", "Net-(C47-Pad2)", "Q6", "R15"), ib)):
            cu += [(net_o, [(h, "1", 1 / 3), (h, "2", 1 / 3), (h, "3", 1 / 3)], [(j, "1")], i ** 2 * D),
                   (net_o, [(lo, "5", 1.0)], [(j, "1")], i ** 2 * (1 - D)),
                   (net_s, [(lo, "1", 1 / 3), (lo, "2", 1 / 3), (lo, "3", 1 / 3)], [(r, "1")], i ** 2 * (1 - D))]
        shunt = {"R11": T5.RSH * ia ** 2 * (1 - D), "R13": T5.RSH * ib ** 2 * (1 - D), "R15": T5.RSH * ib ** 2 * (1 - D)}
        name = "BLDC停止・最悪角 A+%gA／B・C−%gA" % (ia, ib)
        return dict(name=name, fet=fet, cu=cu, shunt=shunt, ibat=ibat)
    else:
        i = float(os.environ["IAMP"]) if os.environ.get("IAMP") else (30.0 if key == "dc30" else 50.0)
        D = 1.0 if key == "dc30" else (i * (0.115 + 2 * RDS * 1.4 + T5.RSH)) / VB
        ibat = i * D
        fet = {"Q5": (i ** 2 * D, psw(i) if D < 1 else 0.0), "Q6": (i ** 2 * (1 - D), T5.VSD * i * 2 * T5.TDT * FSW if D < 1 else 0.0),
               "Q4": (i ** 2, 0.0), "Q7": (ibat ** 2, 0.0)}
        cu = [("Net-(J3-Pin_1)", [("Q4", "5", 1.0)], [("J3", "1")], i ** 2),
              ("Net-(C46-Pad2)", [("Q4", "1", 1 / 3), ("Q4", "2", 1 / 3), ("Q4", "3", 1 / 3)], [("R13", "1")], i ** 2),
              ("Net-(J4-Pin_1)", [("Q5", "1", 1 / 3), ("Q5", "2", 1 / 3), ("Q5", "3", 1 / 3)], [("J4", "1")], i ** 2 * D)]
        if D < 1:
            cu += [("Net-(J4-Pin_1)", [("Q6", "5", 1.0)], [("J4", "1")], i ** 2 * (1 - D)),
                   ("Net-(C47-Pad2)", [("Q6", "1", 1 / 3), ("Q6", "2", 1 / 3), ("Q6", "3", 1 / 3)], [("R15", "1")], i ** 2 * (1 - D))]
        shunt = {"R13": T5.RSH * i ** 2}
        if D < 1:
            shunt["R15"] = T5.RSH * i ** 2 * (1 - D)
        name = "ブラシ付き735 %gA B–C（B低側常時オン、C相 D=%.2f）電池電流%.1fA" % (i, D, ibat)
        split = [("R13", "2", 1.0)]
        hs = [("Q5", "5", 1.0)]
    # 電池電流の経路の銅（ibat²）
    cu += [("Net-(J1-Pin_2)", [("J1", "2", 1.0)], [("Q7", "5")], ibat ** 2),
           ("GND", split, [("Q7", "1"), ("Q7", "2"), ("Q7", "3")], ibat ** 2),
           ("VBUS", hs, [("J1", "1")], ibat ** 2)]
    return dict(name=name, fet=fet, cu=cu, shunt=shunt, ibat=ibat)


def run(key, ta, t_end):
    T5.TA = ta
    T5.CU_SCALE = 0.7          # sim/thermal_50A.py の同定結果（α=0.7）
    pf = T5.PKG_FIT["p"]
    sc = scen(key)
    bd, m, vias = load_board()
    P = m["parts"]
    junc, cases = {}, {}
    for q in sc["fet"]:
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        cells = bd.box_cells(0, pad5["box"], pad5["code"])
        junc[q], cases[q] = T5.fet_package(bd, pf, cells)
    shn = {}
    for r in sc["shunt"]:
        n = bd.node(0.03)
        cells = np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]])
        bd.link_many(n, cells, 2.0)
        shn[r] = n
    probes_pos = {k: bd.cell(0, *P[k]["pos"]) for k in ("TH1", "TH2", "TH3", "R40", "D10")}
    codes = {v: int(k) for k, v in m["names"].items()}
    qcu = np.zeros(bd.N); cw = {}
    for netname, src, snk, i2 in sc["cu"]:
        h, r1 = joule_map(bd, m, vias, codes[netname], src, snk)
        qcu += h * i2
        cw["%s %s→%s" % (netname, src[0][0], snk[0][0])] = (r1 * 1e3, r1 * i2)
    CAPX = float(os.environ.get("CAPX", "1"))
    if CAPX != 1:
        L_, NY_, NX_ = bd.net.shape
        A_ = (bd.S * 1e-3) ** 2
        for l in range(L_):
            if bd.tcu[l] == 0: continue
            m_ = (bd.net[l] > 0).ravel()
            ids = bd.idx[l].ravel()[m_]
            for c in ids:
                bd.cap[int(c)] += (CAPX - 1) * T5.CV_CU * bd.tcu[l] * A_
    # 放熱板（環境変数 HS=plate|frame）: 裏面の銅を露出（マスク開口）→放熱シート→アルミ板（等温の1ノード）
    HS = os.environ.get("HS", "")
    if HS:
        KP, TP = float(os.environ.get("HS_K", "3.0")), float(os.environ.get("HS_T", "0.5e-3"))
        x0, y0, x1, y1 = [float(v) for v in os.environ.get("HS_BOX", "8,51,68,71").split(",")]
        if HS == "plate":   # 単体のアルミ板 70x25x3mm、自然対流
            Cp, Ga = 2.43e6 * 70e-3 * 25e-3 * 3e-3, 10.0 * 2 * 70e-3 * 25e-3
        elif HS == "frame": # ロボットのアルミフレームにねじ止め（推定: 熱容量50J/K、周囲へ1W/K）
            Cp, Ga = 50.0, 1.0
        else:               # 任意: HS_CP [J/K]、HS_GA [W/K]
            Cp, Ga = float(os.environ["HS_CP"]), float(os.environ["HS_GA"])
        Lb = bd.L - 1
        A = (bd.S * 1e-3) ** 2
        i0, i1 = int((x0 - bd.X0) / bd.S), int((x1 - bd.X0) / bd.S) + 1
        j0, j1 = int((y0 - bd.Y0) / bd.S), int((y1 - bd.Y0) / bd.S) + 1
        sel = bd.idx[Lb, j0:j1, i0:i1][bd.net[Lb, j0:j1, i0:i1] > 0].ravel()
        hp = bd.node(Cp); bd.conv[hp] = Ga
        for c in sel:
            bd.link(hp, int(c), KP / TP * A)
        print("HS", HS, "cells", sel.size, "area_mm2 %.0f" % (sel.size * bd.S ** 2), "G_total %.2f W/K" % (sel.size * KP / TP * A), file=sys.stderr)
    bd.finish()
    order = list(junc)
    probes = [junc[q] for q in order] + [shn[r] for r in shn] + list(probes_pos.values())
    labels = order + list(shn) + list(probes_pos)

    def power(t, T):
        qv = np.zeros(bd.n)
        qv[:bd.N] = qcu
        for k, (a, b) in sc["fet"].items():
            qv[junc[k]] = a * T5.RDS25 * T5.rds_factor(T[junc[k]]) + b
        for k, w in sc["shunt"].items():
            qv[shn[k]] = w
        return qv
    rec = T5.transient(bd, power, t_end, probes, dts=((1e-4, 1e-3), (1e-3, .05), (.01, 1), (.05, 10), (.5, 120), (5, 1e9)))
    return sc, labels, rec, cw


if __name__ == "__main__":
    key, ta, tend = sys.argv[2], float(sys.argv[3]), float(sys.argv[4])
    if len(sys.argv) > 5:
        MOD = float(sys.argv[5])
    sc, labels, rec, cw = run(key, ta, tend)
    tg = "thcu_%s_o%d_i%d_m%.2f%s" % (key, round(CU_O*1e6), round(CU_I*1e6), MOD, (("_" + os.environ["HS"]) if os.environ.get("HS") else "") + (("_capx" + os.environ["CAPX"]) if os.environ.get("CAPX") else "") + (("_I" + os.environ["IAMP"]) if os.environ.get("IAMP") else "") + (("_" + os.environ["GRID"][:-4]) if os.environ.get("GRID") else ""))
    np.save(os.path.join(HERE, tg + ".npy"), rec)
    t = rec[:, 0]
    out = ["== %s（周囲%g℃、%gV、%gkHz、α=0.7）" % (sc["name"], ta, T5.VB, T5.FSW / 1e3)]
    out.append("   損失(25℃) " + " ".join("%s %.2fW" % (k, a * T5.RDS25 + b) for k, (a, b) in sc["fet"].items()))
    out.append("   銅箔(25℃): " + "、".join("%s %.3fmΩ %.2fW" % (k, r, w) for k, (r, w) in cw.items()))
    for k, lab in enumerate(labels):
        y = rec[:, 1 + k]
        s = "   %-4s " % lab + " ".join("%gs:%.0f" % (tt, np.interp(tt, t, y)) for tt in (0.5, 1, 2, 5, 10, 20, 30, 60, 120, 300, 600, 1200) if tt <= t[-1])
        if lab.startswith("Q"):
            s += "  | 150℃まで %.1fs、175℃まで %.1fs" % (T5.t_cross(t, y, 150), T5.t_cross(t, y, 175))
        out.append(s)
    txt = "\n".join(out)
    print(txt)
    open(os.path.join(HERE, tg + ".txt"), "w", encoding="utf-8").write(txt + "\n")
