"""2026-11-28 査読r1128の#1・#2・#4・#5の直り具合を数値で見る。
  "C:/Program Files/KiCad/10.0/bin/python.exe" sim/thermal_raster.py   （基板を0.2mm格子に焼く）
  python sim/check_fix.py
出すもの:
  (1) 検出線の銅の分の誤差: 低側FETのソース→シャントのSP側の電極、シャントのGND側の電極→XT60のGND に1A流し、
      検出点（NT1〜NT6のシャント側のパッド）と電極の電位差を0.5mΩに対する%で出す。電極はRLM25の寸法（本体6.4mm、電極2.6mm）で、
      パッドと電極が重なる所を等電位とみなす。直した後は各相 +2%以下が目安（r1128の推奨は1.5%以下）。
  (2) XT60→各相の高側ドレインのVBUSの抵抗と、30A時のビア1本の最大電流。
  (3) 高側FET（Q1・Q3・Q5）のドレインパッドから1mm以内のVBUSビアのうち、表面以外のVBUSの銅にもつながっている本数。
"""
import json
import math
import os

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.sparse.csgraph import connected_components

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIG = 5.8e7
TCU = [35e-6] * 4
TDI = [0.21e-3, 1.065e-3, 0.21e-3]
TPL = 20e-6
RSH = 0.5e-3
d = np.load(os.path.join(ROOT, "tools", "build", "thermal_grid.npz"))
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


def build(code):
    idx = np.arange(L * NY * NX).reshape(L, NY, NX)
    on = NET == code
    a_, b_, g_, isvia = [], [], [], []
    for l in range(L):
        for ax in (1, 2):
            n = NET.shape[ax]
            a = idx[l].take(range(0, n - 1), axis=ax - 1)
            b = idx[l].take(range(1, n), axis=ax - 1)
            mk = on[l].take(range(0, n - 1), axis=ax - 1) & on[l].take(range(1, n), axis=ax - 1)
            a_.append(a[mk]); b_.append(b[mk]); g_.append(np.full(int(mk.sum()), SIG * TCU[l])); isvia.append(np.full(int(mk.sum()), -1))
    for k, (x, y, dr, vc) in enumerate(VIAS):
        if int(vc) != code:
            continue
        i, j = int((x - X0) / S), int((y - Y0) / S)
        ls = [l for l in range(L) if (NET[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
        for la, lb in zip(ls[:-1], ls[1:]):
            a_.append(np.array([idx[la, j, i]])); b_.append(np.array([idx[lb, j, i]]))
            g_.append(np.array([SIG * math.pi * dr * TPL / sum(TDI[la:lb])])); isvia.append(np.array([k]))
    a, b, g, iv = map(np.concatenate, (a_, b_, g_, isvia))
    nodes, inv = np.unique(np.concatenate([a, b]), return_inverse=True)
    ai, bi = inv[:a.size], inv[a.size:]
    n = nodes.size
    G = sp.csc_matrix((np.concatenate([-g, -g, g, g]), (np.concatenate([ai, bi, ai, bi]), np.concatenate([bi, ai, ai, bi]))), shape=(n, n))
    pos = -np.ones(L * NY * NX, np.int64)
    pos[nodes] = np.arange(n)
    return G, pos, (ai, bi, g, iv)


def solve(G, pos, fixed, inj):
    """fixed: 0Vに固定するセル、inj: [(セル, 電流A)]（+が流れ込む）"""
    fx = pos[fixed]; fx = fx[fx >= 0]
    n = G.shape[0]
    _, lab = connected_components(G, directed=False)
    main = lab == lab[fx[0]]
    q = np.zeros(n)
    for cells, cur in inj:
        c = pos[cells]; c = c[c >= 0]
        q[c] += cur / len(c)
    keep = np.setdiff1d(np.where(main)[0], fx)
    V = np.full(n, np.nan)
    V[fx] = 0.0
    V[keep] = spl.spsolve(G[keep][:, keep].tocsc(), q[keep])
    return V


def vmean(V, pos, cells):
    c = pos[cells]; c = c[c >= 0]
    return float(np.nanmean(V[c]))


def pad(ref, num):
    return [p for p in P[ref]["pads"] if p["num"] == num][0]


def electrode(ref, num):
    """パッドのうちRLM25の電極（本体の端から2.6mm）が乗る範囲"""
    cx, cy = P[ref]["pos"]
    p = pad(ref, num)
    x0, y0, x1, y1 = p["box"]
    side = 1 if (x0 + x1) / 2 > cx else -1
    ex0, ex1 = sorted((cx + side * 0.6, cx + side * 3.2))
    return (max(x0, ex0), y0, min(x1, ex1), y1), p["code"]


def sense():
    print("(1) 検出線の銅の分の誤差（0.5mΩに対して。+なら実際より大きく読む）")
    gnd = CODE["GND"]
    Gg, posg, (gai, gbi, gg, giv) = build(gnd)
    j1g = np.concatenate([cells_in(pad("J1", "2")["box"], l, gnd) for l in range(L)])
    for ph, (r, lo, ntp, ntn) in {"A": ("R11", "Q2", "NT1", "NT2"), "B": ("R13", "Q4", "NT3", "NT4"), "C": ("R15", "Q6", "NT5", "NT6")}.items():
        e1, spc = electrode(r, "1")
        G, pos, _ = build(spc)
        src = np.concatenate([cells_in(pad(lo, k)["box"], 0, spc) for k in ("1", "2", "3")])
        V = solve(G, pos, cells_in(e1, 0, spc), [(src, 1.0)])
        tp = [p for p in P[ntp]["pads"] if p["code"] == spc][0]["box"]
        e_sp = vmean(V, pos, cells_in(tp, 0, spc))
        e2, _ = electrode(r, "2")
        V = solve(Gg, posg, cells_in(e2, 0, gnd), [(j1g, -1.0)])
        tn = [p for p in P[ntn]["pads"] if p["code"] == gnd][0]["box"]
        e_sn = -vmean(V, posg, cells_in(tn, 0, gnd))
        cur = np.abs(gg * (V[gai] - V[gbi]))
        vi = giv >= 0
        per = {}
        for k, c in zip(giv[vi], cur[vi]):
            if np.isfinite(c):
                per[int(k)] = max(per.get(int(k), 0.0), float(c))
        kmax = max(per, key=per.get)
        print("  %s相 %s: SP側 %+.1f%%、GND側 %+.1f%%、計 %+.1f%%（電極とパッドの重なり %.2fmm）。GND端→XT60で50Aのときビア1本の最大 %.1fA（%.2f, %.2f）"
              % (ph, r, e_sp / RSH * 100, e_sn / RSH * 100, (e_sp + e_sn) / RSH * 100, e1[2] - e1[0], per[kmax] * 50, VIAS[kmax][0], VIAS[kmax][1]))


def vbus():
    print("(2) XT60→高側ドレインのVBUS（直流、銅1oz・25℃）")
    code = CODE["VBUS"]
    G, pos, (ai, bi, g, iv) = build(code)
    j1 = np.concatenate([cells_in(pad("J1", "1")["box"], l, code) for l in range(L)])
    for q in ("Q1", "Q3", "Q5"):
        V = solve(G, pos, cells_in(pad(q, "5")["box"], 0, code), [(j1, 1.0)])
        R = vmean(V, pos, j1)
        cur = np.abs(g * (V[ai] - V[bi]))
        vi = iv >= 0
        per = {}
        for k, c in zip(iv[vi], cur[vi]):
            per[int(k)] = max(per.get(int(k), 0.0), float(c))
        kmax = max(per, key=per.get)
        print("  XT60→%s: %.2fmΩ、30Aでビア1本の最大 %.1fA（%.2f, %.2f）" % (q, R * 1e3, per[kmax] * 30, VIAS[kmax][0], VIAS[kmax][1]))


def drain_vias(dist=2.0, min_area=20.0):
    """パッドの縁からdist mm以内のVBUSビアのうち、表面以外の層で面積min_area mm²以上のVBUSの銅につながる本数"""
    from scipy.ndimage import label
    print("(3) 高側ドレインの放熱ビア（パッドの縁から%.0fmm以内のVBUSビア。内層・裏面の%.0fmm²以上のVBUSにつながるもの）" % (dist, min_area))
    code = CODE["VBUS"]
    big = []
    for l in range(L):
        lab, n = label(NET[l] == code)
        area = np.bincount(lab.ravel()) * S * S
        big.append(np.isin(lab, np.where(area >= min_area)[0][1:] if n else []) & (lab > 0))
    for q in ("Q1", "Q3", "Q5"):
        x0, y0, x1, y1 = pad(q, "5")["box"]
        ok, bad = 0, []
        for x, y, dr, vc in VIAS:
            if int(vc) != code or not (x0 - dist <= x <= x1 + dist and y0 - dist <= y <= y1 + dist):
                continue
            i, j = int((x - X0) / S), int((y - Y0) / S)
            ls = [l for l in range(1, L) if big[l][max(0, j - 1):j + 2, max(0, i - 1):i + 2].any()]
            if ls:
                ok += 1
            else:
                bad.append((round(float(x), 2), round(float(y), 2)))
        print("  %s: 効いている %d本、表面だけ（か小島だけ）%d本 %s" % (q, ok, len(bad), bad if bad else ""))


if __name__ == "__main__":
    sense()
    vbus()
    drain_vias()
