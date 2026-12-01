# DC resistive grid on rasterized copper (4 layers + vias). Inject/extract current at pads, report R and via currents.
import json, math, sys
import numpy as np, scipy.sparse as sp, scipy.sparse.linalg as spl
from scipy.sparse.csgraph import connected_components
SIG = 5.8e7; TCU = [35e-6] * 4; TDI = [0.21e-3, 1.065e-3, 0.21e-3]; TPL = 20e-6
class Grid:
    def __init__(s, path):
        d = np.load(path); m = json.loads(str(d["meta"]))
        s.NET, s.VIAS, s.P = d["net"], d["vias"], m["parts"]
        s.S, s.X0, s.Y0 = m["S"], m["X0"], m["Y0"]; s.L, s.NY, s.NX = s.NET.shape
        s.CODE = {v: int(k) for k, v in m["names"].items()}
    def crop(s, x0, x1, y0, y1):
        # zero out copper outside the window to save memory (current paths of interest lie inside)
        xs = s.X0 + (np.arange(s.NX) + .5) * s.S; ys = s.Y0 + (np.arange(s.NY) + .5) * s.S
        mx = (xs < x0) | (xs > x1); my = (ys < y0) | (ys > y1)
        s.NET[:, :, mx] = 0; s.NET[:, my, :] = 0
    def cells(s, box, l, code):
        x0, y0, x1, y1 = box; S = s.S
        j0, j1 = max(0, int((y0 - s.Y0) / S)), min(s.NY, int((y1 - s.Y0) / S) + 1)
        i0, i1 = max(0, int((x0 - s.X0) / S)), min(s.NX, int((x1 - s.X0) / S) + 1)
        jj, ii = np.mgrid[j0:j1, i0:i1]; mk = s.NET[l, j0:j1, i0:i1] == code
        return l * s.NY * s.NX + jj[mk] * s.NX + ii[mk]
    def pad(s, ref, num, l=0):
        out = []
        for p in s.P[ref]["pads"]:
            if p["num"] == num: out.append(s.cells(p["box"], l, p["code"]))
        return np.concatenate(out)
    def build(s, netname):
        code = s.CODE[netname]; s.code = code
        L, NY, NX = s.L, s.NY, s.NX
        idx = np.arange(L * NY * NX).reshape(L, NY, NX); on = s.NET == code
        A, Bn, G, IV = [], [], [], []
        for l in range(L):
            for ax in (1, 2):
                n = s.NET.shape[ax]
                a = idx[l].take(range(0, n - 1), axis=ax - 1); b = idx[l].take(range(1, n), axis=ax - 1)
                mk = on[l].take(range(0, n - 1), axis=ax - 1) & on[l].take(range(1, n), axis=ax - 1)
                A.append(a[mk]); Bn.append(b[mk]); G.append(np.full(int(mk.sum()), SIG * TCU[l])); IV.append(np.full(int(mk.sum()), -1))
        s.vlist = []
        for k, (x, y, dr, vc) in enumerate(s.VIAS):
            if int(vc) != code: continue
            i, j = int((x - s.X0) / s.S), int((y - s.Y0) / s.S)
            ls = [l for l in range(L) if (s.NET[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == code).any()]
            # find a cell of the net near the via centre on each layer
            def cell(l):
                for dj in (0, -1, 1):
                    for di in (0, -1, 1):
                        if 0 <= j+dj < NY and 0 <= i+di < NX and s.NET[l, j+dj, i+di] == code: return idx[l, j+dj, i+di]
            for la, lb in zip(ls[:-1], ls[1:]):
                A.append(np.array([cell(la)])); Bn.append(np.array([cell(lb)]))
                g = SIG * math.pi * dr * TPL / sum(TDI[la:lb]) if dr < 1.0 else 1e7
                G.append(np.array([g])); IV.append(np.array([k]))
            s.vlist.append(k)
        a, b, g, iv = map(np.concatenate, (A, Bn, G, IV))
        nodes, inv = np.unique(np.concatenate([a, b]), return_inverse=True)
        ai, bi = inv[:a.size], inv[a.size:]; n = nodes.size
        s.Gm = sp.csc_matrix((np.concatenate([-g, -g, g, g]), (np.concatenate([ai, bi, ai, bi]), np.concatenate([bi, ai, ai, bi]))), shape=(n, n))
        s.pos = -np.ones(L * NY * NX, np.int64); s.pos[nodes] = np.arange(n); s.nodes = nodes
        s.edges = (ai, bi, g, iv)
        _, s.lab = connected_components(s.Gm, directed=False)
    def solve(s, fixed, inj):
        fx = s.pos[fixed]; fx = fx[fx >= 0]
        main = s.lab == s.lab[fx[0]]
        q = np.zeros(s.Gm.shape[0])
        for cells, cur in inj:
            c = s.pos[cells]; c = c[c >= 0]; c = c[main[c]]
            q[c] += cur / len(c)
        fm = main.copy(); fm[fx] = False; free = np.where(fm)[0]
        Gf = s.Gm[free][:, free].tocsr()
        # Jacobi-preconditioned CG (matrix is SPD after grounding)
        dg = Gf.diagonal(); M = sp.diags(1.0 / dg)
        x, info = spl.cg(Gf, q[free], M=M, rtol=1e-10, maxiter=200000)
        s.cg_info = info
        v = np.zeros(s.Gm.shape[0]); v[free] = x
        s.v = v; return v
    def via_currents(s):
        ai, bi, g, iv = s.edges
        cur = {}
        for k in np.unique(iv[iv >= 0]):
            m = iv == k
            cur[int(k)] = float(np.max(np.abs((s.v[ai[m]] - s.v[bi[m]]) * g[m])))
        return cur
    def vavg(s, cells):
        c = s.pos[cells]; c = c[c >= 0]; return float(np.mean(s.v[c]))
    def layer_density(s, l):
        # current density magnitude (A/mm) per cell on layer l
        NY, NX = s.NY, s.NX; V = np.full((NY, NX), np.nan)
        cells = l * NY * NX + np.arange(NY * NX); p = s.pos[cells]; ok = p >= 0
        V.reshape(-1)[ok] = s.v[p[ok]]
        on = s.NET[l] == s.code
        gx = np.zeros((NY, NX)); gy = np.zeros((NY, NX))
        d = np.diff(V, axis=1); mk = on[:, 1:] & on[:, :-1]; jx = np.where(mk, -d * SIG * TCU[l], 0)  # A per cell-width
        d2 = np.diff(V, axis=0); mk2 = on[1:, :] & on[:-1, :]; jy = np.where(mk2, -d2 * SIG * TCU[l], 0)
        gx[:, :-1] += jx; gy[:-1, :] += jy
        return np.hypot(gx, gy) / s.S   # A per mm of width
