"""銅箔の部分インダクタンス（PEEC、R=0の高周波の極限）で、部品の端子どうしのインダクタンス行列を出す。
格子のセル中心を節点、隣どうしを結ぶ棒を枝にし、ビアと部品の胴は縦・横の棒にする。枝の向き（x・y・z）が違えば相互は0。
平行な棒の相互は有限長フィラメントの式（Neumann積分の閉形式）で、近い組だけ断面の幾何平均距離（GMD）を使う。"""
import numpy as np
from scipy.linalg import cholesky, solve_triangular, cho_factor, cho_solve
from scipy.spatial import cKDTree

MU = 4e-7 * np.pi
GL = np.polynomial.legendre.leggauss


def F(u, d):
    return u * np.arcsinh(u / d) - np.sqrt(u * u + d * d)


def mut(a1, a2, b1, b2, d):
    # 平行な2本（軸方向の区間 [a1,a2]・[b1,b2]、横の距離 d、単位mm）の相互インダクタンス [nH]
    v = F(a2 - b1, d) - F(a1 - b1, d) - F(a2 - b2, d) + F(a1 - b2, d)
    return MU / (4 * np.pi) * v * 1e-3 * 1e9


def gmd_rect(w1, t1, w2, t2, du, dv, n=8):
    # 長方形断面（横w・縦t）2つの幾何平均距離。du・dv は中心の差
    xs, ws = GL(n)
    def pts(w, t):
        nt = max(2, int(np.ceil(n * t / max(w, t))))
        ys, wy = GL(nt)
        P = np.array([(x * w / 2, y * t / 2) for x in xs for y in ys])
        W = np.array([a * b for a in ws for b in wy]); return P, W / W.sum()
    P1, W1 = pts(w1, t1); P2, W2 = pts(w2, t2)
    r = np.hypot(P1[:, None, 0] - P2[None, :, 0] - du, P1[:, None, 1] - P2[None, :, 1] - dv)
    return float(np.exp((W1[:, None] * W2[None, :] * np.log(np.maximum(r, 1e-9))).sum()))


class Net:
    def __init__(self):
        self.nodes = []      # (x,y,z)
        self.segs = []       # (n1, n2, orient, a1, a2, u, v, w, t)  u,v = 横の座標、w,t = 断面（tubeは w=t=直径 で r 扱い）
        self.netof = []

    def node(self, x, y, z, net):
        self.nodes.append((x, y, z)); self.netof.append(net); return len(self.nodes) - 1

    def seg(self, n1, n2, w, t, tube=False):
        p, q = np.array(self.nodes[n1]), np.array(self.nodes[n2])
        o = int(np.argmax(np.abs(q - p)))
        idx = [i for i in range(3) if i != o]
        self.segs.append((n1, n2, o, p[o], q[o], (p[idx[0]] + q[idx[0]]) / 2, (p[idx[1]] + q[idx[1]]) / 2, w, t, tube))


def build_L(segs, near=1.6):
    """1つの向きの棒の部分インダクタンス行列 [nH]。"""
    a1 = np.array([min(s[3], s[4]) for s in segs]); a2 = np.array([max(s[3], s[4]) for s in segs])
    u = np.array([s[5] for s in segs]); v = np.array([s[6] for s in segs])
    w = np.array([s[7] for s in segs]); t = np.array([s[8] for s in segs]); tube = np.array([s[9] for s in segs])
    n = len(segs); L = np.empty((n, n))
    for i0 in range(0, n, 1500):
        i1 = min(n, i0 + 1500)
        d = np.hypot(u[i0:i1, None] - u[None], v[i0:i1, None] - v[None])
        L[i0:i1] = mut(a1[i0:i1, None], a2[i0:i1, None], a1[None], a2[None], np.maximum(d, 1e-6))
    # 近い組（横の距離が断面に比べて近く、軸方向も重なる）は GMD で入れ直す
    tr = cKDTree(np.c_[u, v])
    pairs = tr.query_pairs(near, output_type="ndarray")
    pairs = np.r_[pairs, np.c_[np.arange(n), np.arange(n)]]
    i, j = pairs[:, 0], pairs[:, 1]
    ok = (np.minimum(a2[i], a2[j]) - np.maximum(a1[i], a1[j]) > -2 * np.maximum(a2[i] - a1[i], a2[j] - a1[j]))
    i, j = i[ok], j[ok]
    cache = {}
    g = np.empty(len(i))
    for k in range(len(i)):
        a, b = i[k], j[k]
        if tube[a] and tube[b]:
            g[k] = w[a] / 2 if a == b else max(np.hypot(u[a] - u[b], v[a] - v[b]), max(w[a], w[b]) / 2)
            continue
        if a == b:
            g[k] = 0.2235 * (w[a] + t[a]); continue
        key = (round(w[a], 4), round(t[a], 4), round(w[b], 4), round(t[b], 4), round(u[b] - u[a], 4), round(v[b] - v[a], 4))
        if key not in cache:
            # z向きの棒（ビア以外の部品の足）は断面を正方形、横向きは (u方向=幅, v方向=厚さ)
            # 断面が重なる組（面の格子と隙間の細い配線など）で相互が自己を超えないよう、太い方の自己のGMDを下限にする
            cache[key] = max(gmd_rect(w[a], t[a], w[b], t[b], u[b] - u[a], v[b] - v[a]),
                             0.2235 * max(w[a] + t[a], w[b] + t[b]))
        g[k] = cache[key]
    m = mut(a1[i], a2[i], a1[j], a2[j], g)
    L[i, j] = m; L[j, i] = m
    return L


def solve(net, terms, refs, merges=()):
    """terms: {名前: 節点のリスト（同電位にまとめる）}、refs: {ネット: 基準の端子名}、merges: 同電位にまとめるだけの節点の組。
    返り値: 基準以外の端子の名前リストと、端子の電流（端子→そのネットの基準）に対するインダクタンス行列 [nH]。"""
    nn = len(net.nodes)
    # 同電位にまとめる（union-find）
    par = list(range(nn))

    def find(a):
        while par[a] != a:
            par[a] = par[par[a]]; a = par[a]
        return a
    for ns in list(terms.values()) + list(merges):
        for k in ns[1:]:
            ra, rb = find(ns[0]), find(k)
            if ra != rb:
                par[rb] = ra
    par = np.array([find(a) for a in range(nn)])
    tnode = {name: par[ns[0]] for name, ns in terms.items()}
    segs = [s for s in net.segs if par[s[0]] != par[s[1]]]
    uniq, inv = np.unique(par, return_inverse=True)
    m = len(uniq)
    tn = {k: inv[v] for k, v in tnode.items()}
    # つながった塊ごとに1点を接地する。基準の端子がある塊はその端子、端子の無い島（渦電流だけ流れる）は先頭の節点
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    e = np.array([(inv[s[0]], inv[s[1]]) for s in segs])
    ncomp, lab = connected_components(coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(m, m)), directed=False)
    keep = np.ones(m, bool)
    grounded = set()
    for rname in refs.values():
        keep[tn[rname]] = False; grounded.add(lab[tn[rname]])
    for k, v in tn.items():
        assert lab[v] in grounded, "端子 %s の塊に基準が無い" % k
    for c in range(ncomp):
        if c not in grounded:
            keep[np.where(lab == c)[0][0]] = False
    import os
    if os.environ.get("PEEC_DRY"):
        print("つながりOK（節点 %d）" % m); return [], np.zeros((0, 0))
    Y = np.zeros((m, m))
    for o in range(3):
        so = [s for s in segs if s[2] == o]
        if not so:
            continue
        L = build_L(so)
        C = cholesky(L, lower=True, overwrite_a=True)
        # 部分インダクタンスは全部の棒を軸の＋向きとして計算しているので、－向きに作った棒（配線・ビア・部品の胴）は電流の符号を反転する
        from scipy.sparse import csc_matrix
        r, c, v = [], [], []
        for k, s in enumerate(so):
            sg = 1.0 if s[3] < s[4] else -1.0
            r += [k, k]; c += [inv[s[0]], inv[s[1]]]; v += [sg, -sg]
        A = csc_matrix((v, (r, c)), shape=(len(so), m))
        # Y += A^T L^-1 A を列のかたまりごとに（密なAを持たずにメモリを抑える）
        for c0 in range(0, m, 2000):
            X = cho_solve((C, True), A[:, c0:c0 + 2000].toarray())
            Y[:, c0:c0 + 2000] += (A.T @ X)
        del C, A
    idx = np.where(keep)[0]
    Yr = Y[np.ix_(idx, idx)]
    pos = {k: i for i, k in enumerate(idx)}
    names = [k for k in terms if k not in refs.values()]
    J = np.zeros((len(idx), len(names)))
    for c, k in enumerate(names):
        J[pos[tn[k]], c] = 1
    cf = cho_factor(Yr, lower=True, overwrite_a=True)
    phi = cho_solve(cf, J)
    Lp = np.array([[phi[pos[tn[a]], c] for c in range(len(names))] for a in names])
    rof = {lab[tn[r]]: r for r in refs.values()}
    solve.termref = {k: rof[lab[tn[k]]] for k in names}
    return names, (Lp + Lp.T) / 2
