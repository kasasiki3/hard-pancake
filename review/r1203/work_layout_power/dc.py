# 直流の銅の抵抗・電流密度（現在の基板を0.1mm格子に焼いたgrid_now01.npzを使う）
import numpy as np, json, scipy.sparse as sp, scipy.sparse.linalg as spl, scipy.sparse.csgraph as cg, sys, time
RHO = 1.724e-8
d = np.load('grid_now01.npz'); m = json.loads(str(d['meta']))
NET = d['net']; S = m['S']; X0, Y0 = m['X0'], m['Y0']; L, NY, NX = NET.shape
VIAS = d['vias']
CODE = {v: int(k) for k, v in m['names'].items()}
T_CU = [35e-6, 17.5e-6, 17.5e-6, 35e-6]   # F, In1, In2, B
ZSEG = [0.23e-3, 1.08e-3, 0.23e-3]        # F-In1, In1-In2, In2-B（バレルの長さ）
TP = 25e-6                                  # ビアのめっき厚
LN = ['F', 'In1', 'In2', 'B']
def cellof(x, y): return int(round((x - X0) / S - .5)), int(round((y - Y0) / S - .5))
def box_mask(box, layers=(0,), code=None):
    x0, y0, x1, y1 = box
    i0, j0 = int(np.ceil((x0 - X0) / S - .5)), int(np.ceil((y0 - Y0) / S - .5))
    i1, j1 = int(np.floor((x1 - X0) / S - .5)), int(np.floor((y1 - Y0) / S - .5))
    return [(l, j, i) for l in layers for j in range(j0, j1 + 1) for i in range(i0, i1 + 1) if code is None or NET[l, j, i] == code]
def solve(netname, src, snk, I=1.0, crop=None, T=20.0, verbose=True, tcu=None):
    """src/snk: [(layer,j,i)] のセル集合。src を電位1、snk を0にして抵抗R。電流Iを流した時の電圧・損失・電流密度を返す"""
    code = CODE[netname]; tcu = tcu or T_CU
    rho = RHO * (1 + 0.00393 * (T - 20))
    on = (NET == code)
    if crop:
        x0, y0, x1, y1 = crop; mk = np.zeros_like(on)
        j0, j1 = int((y0 - Y0) / S), int((y1 - Y0) / S); i0, i1 = int((x0 - X0) / S), int((x1 - X0) / S)
        mk[:, j0:j1, i0:i1] = True; on &= mk
    idx = -np.ones(on.shape, np.int64); n = int(on.sum()); idx[on] = np.arange(n)
    rows, cols, g = [], [], []
    for l in range(L):
        gs = tcu[l] / rho      # シート導電率（正方形セル1個分のコンダクタンス＝σt）
        for ax in (0, 1):
            a = idx[l].take(range(0, on.shape[1 + ax] - 1), axis=ax); b = idx[l].take(range(1, on.shape[1 + ax]), axis=ax)
            ok = (a >= 0) & (b >= 0)
            rows.append(a[ok]); cols.append(b[ok]); g.append(np.full(ok.sum(), gs))
    nvia = 0
    for x, y, dr, vc in VIAS:
        if int(vc) != code: continue
        i, j = cellof(x, y)
        # 穴の大きさ分のセルを全部つなぐ（大きな穴は複数セル）
        r = max(0, int(dr / 2 / S))
        for jj in range(j - r, j + r + 1):
            for ii in range(i - r, i + r + 1):
                if not (0 <= jj < NY and 0 <= ii < NX): continue
                ln = [idx[l, jj, ii] for l in range(L)]
                for k in range(3):
                    if ln[k] >= 0 and ln[k + 1] >= 0:
                        # 穴径drのバレル1本をその穴の面積に含まれるセル数で等分
                        ncell = (2 * r + 1) ** 2
                        Rv = rho * ZSEG[k] / (np.pi * (dr * 1e-3 + TP) * TP) * ncell
                        rows.append(np.array([ln[k]])); cols.append(np.array([ln[k + 1]])); g.append(np.array([1 / Rv]))
        nvia += 1
    rows = np.concatenate(rows); cols = np.concatenate(cols); g = np.concatenate(g)
    A = sp.coo_matrix((np.concatenate([-g, -g, g, g]), (np.concatenate([rows, cols, rows, cols]), np.concatenate([cols, rows, rows, cols]))), shape=(n, n)).tocsr()
    # 連結成分（srcを含むもの）に絞る
    ns, lab = cg.connected_components(sp.coo_matrix((g, (rows, cols)), shape=(n, n)), directed=False)
    s_ids = np.array([idx[c] for c in src if idx[c] >= 0]); t_ids = np.array([idx[c] for c in snk if idx[c] >= 0])
    if len(s_ids) == 0 or len(t_ids) == 0: raise RuntimeError("src/snk empty %d %d" % (len(s_ids), len(t_ids)))
    keep = np.isin(lab, np.unique(lab[s_ids])) & np.isin(lab, np.unique(lab[t_ids]))
    # 同じ成分でなければ（src と snk が別成分）エラー
    if not np.any(np.isin(lab[t_ids], np.unique(lab[s_ids]))): raise RuntimeError("src と snk がつながっていない")
    ids = np.where(keep)[0]; nn = len(ids); mp = -np.ones(n, np.int64); mp[ids] = np.arange(nn)
    A = A[ids][:, ids].tocsc()
    V = np.zeros(nn); fixed = np.zeros(nn, bool)
    sm = mp[s_ids]; sm = sm[sm >= 0]; tm = mp[t_ids]; tm = tm[tm >= 0]
    V[sm] = 1.0; fixed[sm] = True; fixed[tm] = True; V[tm] = 0.0
    free = ~fixed
    b = -A[:, np.where(fixed)[0]] @ V[fixed]
    t0 = time.time()
    Af = A[free][:, free].tocsc()
    x = spl.spsolve(Af, b[free], permc_spec='MMD_AT_PLUS_A')
    V[free] = x
    Itot = float((A[sm] @ V).sum()) * -1  # 流出電流
    Itot = abs(Itot)
    R = 1.0 / Itot
    if verbose: print("  [%s] cells %d solve %.1fs  R = %.4f mOhm (src %d cells, snk %d cells, vias %d)" % (netname, nn, time.time() - t0, R * 1e3, len(sm), len(tm), nvia))
    # 電流マップ（I を流したときの辺ごとの電流）
    Vfull = np.full(n, np.nan); Vfull[ids] = V * R * I / 1.0 * 1.0   # 電圧[V] = V単位 × R × I（V=1のときIは1/R）
    return dict(R=R, V=Vfull, idx=idx, on=on, rho=rho, tcu=tcu, I=I, code=code)
def edge_currents(res):
    """各層・各セルの、右・下方向の辺電流[A]"""
    V = res['V']; idx = res['idx']; I = res['I']
    gs = [t / res['rho'] for t in res['tcu']]
    Jx = np.zeros(idx.shape); Jy = np.zeros(idx.shape)
    for l in range(L):
        a = idx[l][:, :-1]; b = idx[l][:, 1:]
        ok = (a >= 0) & (b >= 0)
        va = np.where(ok, V[np.where(ok, a, 0)], 0); vb = np.where(ok, V[np.where(ok, b, 0)], 0)
        Jx[l][:, :-1] = np.where(ok, (va - vb) * gs[l], 0)
        a = idx[l][:-1, :]; b = idx[l][1:, :]
        ok = (a >= 0) & (b >= 0)
        va = np.where(ok, V[np.where(ok, a, 0)], 0); vb = np.where(ok, V[np.where(ok, b, 0)], 0)
        Jy[l][:-1, :] = np.where(ok, (va - vb) * gs[l], 0)
    return Jx, Jy

def build(netname, crop=None, T=20.0, tcu=None):
    code = CODE[netname]; tcu = tcu or T_CU
    rho = RHO * (1 + 0.00393 * (T - 20))
    on = (NET == code)
    if crop:
        x0, y0, x1, y1 = crop; mk = np.zeros_like(on)
        j0, j1 = int((y0 - Y0) / S), int((y1 - Y0) / S); i0, i1 = int((x0 - X0) / S), int((x1 - X0) / S)
        mk[:, j0:j1, i0:i1] = True; on &= mk
    idx = -np.ones(on.shape, np.int64); n = int(on.sum()); idx[on] = np.arange(n)
    rows, cols, g = [], [], []
    for l in range(L):
        gs = tcu[l] / rho
        for ax in (0, 1):
            a = idx[l].take(range(0, on.shape[1 + ax] - 1), axis=ax); b = idx[l].take(range(1, on.shape[1 + ax]), axis=ax)
            ok = (a >= 0) & (b >= 0)
            rows.append(a[ok]); cols.append(b[ok]); g.append(np.full(ok.sum(), gs))
    nvia = 0
    for x, y, dr, vc in VIAS:
        if int(vc) != code: continue
        i, j = cellof(x, y)
        r = max(0, int(dr / 2 / S))
        for jj in range(j - r, j + r + 1):
            for ii in range(i - r, i + r + 1):
                if not (0 <= jj < NY and 0 <= ii < NX): continue
                ln = [idx[l, jj, ii] for l in range(L)]
                for k in range(3):
                    if ln[k] >= 0 and ln[k + 1] >= 0:
                        ncell = (2 * r + 1) ** 2
                        Rv = rho * ZSEG[k] / (np.pi * (dr * 1e-3 + TP) * TP) * ncell
                        rows.append(np.array([ln[k]])); cols.append(np.array([ln[k + 1]])); g.append(np.array([1 / Rv]))
        nvia += 1
    rows = np.concatenate(rows); cols = np.concatenate(cols); g = np.concatenate(g)
    A = sp.coo_matrix((np.concatenate([-g, -g, g, g]), (np.concatenate([rows, cols, rows, cols]), np.concatenate([cols, rows, rows, cols]))), shape=(n, n)).tocsr()
    return dict(A=A, idx=idx, on=on, rho=rho, tcu=tcu, n=n, code=code, rows=rows, cols=cols, g=g, nvia=nvia)
def solve_multi(B, ref, inj, verbose=True):
    """ref: 電位0にするセル。inj: [(cells, I[A])]（セルへ一様に注入。負は吸い込み）。ref以外の総和は ref が受ける。V[V]を返す"""
    A = B['A']; idx = B['idx']; n = B['n']
    rid = np.array([idx[c] for c in ref if idx[c] >= 0])
    b = np.zeros(n)
    for cells, I in inj:
        ids = np.array([idx[c] for c in cells if idx[c] >= 0]); 
        if len(ids) == 0: raise RuntimeError("inj empty")
        b[ids] += I / len(ids)
    ns, lab = cg.connected_components(sp.coo_matrix((B['g'], (B['rows'], B['cols'])), shape=(n, n)), directed=False)
    keep = np.isin(lab, np.unique(lab[rid])); ids = np.where(keep)[0]
    if b[~keep].any(): raise RuntimeError("注入セルが ref と非連結")
    mp = -np.ones(n, np.int64); mp[ids] = np.arange(len(ids))
    Ak = A[ids][:, ids].tocsc(); bk = b[ids]
    fixed = np.zeros(len(ids), bool); fixed[mp[rid]] = True; free = ~fixed
    V = np.zeros(len(ids)); t0 = time.time()
    V[free] = spl.spsolve(Ak[free][:, free].tocsc(), bk[free], permc_spec='MMD_AT_PLUS_A')
    Vf = np.full(n, np.nan); Vf[ids] = V
    if verbose: print("  solve %.1fs cells %d" % (time.time() - t0, len(ids)))
    return Vf
def padV(Vf, B, cells):
    v = [Vf[B['idx'][c]] for c in cells if B['idx'][c] >= 0]; return float(np.mean(v))
def currents(B, Vf):
    idx = B['idx']; Jx = np.zeros(idx.shape); Jy = np.zeros(idx.shape)
    gs = [t / B['rho'] for t in B['tcu']]
    for l in range(L):
        for ax, J in ((1, Jx), (0, Jy)):
            if ax == 1: a = idx[l][:, :-1]; b = idx[l][:, 1:]
            else: a = idx[l][:-1, :]; b = idx[l][1:, :]
            ok = (a >= 0) & (b >= 0)
            va = np.where(ok, Vf[np.where(ok, a, 0)], 0); vb = np.where(ok, Vf[np.where(ok, b, 0)], 0)
            val = np.where(ok, (va - vb) * gs[l], 0)
            if ax == 1: J[l][:, :-1] = val
            else: J[l][:-1, :] = val
    return Jx, Jy
