"""最大25A運用の確認（2026-12-02）その3: 指令25Aのとき瞬間にFETへ流れる電流（PWMのリップル・電流ループの行き過ぎ）。
- 5010（相20µH・相0.04Ω・推定）: 20/40kHz の中央揃え SVPWM、振幅25Aの正弦波、変調率 0.3〜1.0 で1電気周期を細かく積分し、相電流の最大を出す。
- 735（100µH／300µH・0.115Ω）: 20kHz、PI（帯域1kHz、計算遅れ1周期）。(a) 停動から0→25A、(b) 全速（逆起電力24V）で+25A→−25Aの反転（プラギング）。
使い方: python sim/r25_ctrl.py"""
import math
import numpy as np
VB = 25.2


def svpwm_peak(I=25.0, m=0.9, L=20e-6, R=0.04, f=20e3, fe=500.0):
    """変調率 m（相電圧の波高 = m·VB/√3）。電圧と電流は同相に近い（q軸）。リップルの最大を返す"""
    T = 1 / f
    n = 200
    peak = 0.0
    for k in range(int(f / fe)):
        th = 2 * math.pi * fe * k * T
        va, vb, vc = [m * VB / math.sqrt(3) * math.cos(th - 2 * math.pi * j / 3) for j in range(3)]
        off = -(max(va, vb, vc) + min(va, vb, vc)) / 2
        d = [(v + off) / VB + 0.5 for v in (va, vb, vc)]
        t = (np.arange(n) + 0.5) / n
        tri = 1 - np.abs(2 * t - 1)                 # 中央揃え
        sw = np.array([(tri < dd).astype(float) for dd in d]) * VB
        vn = sw.mean(axis=0)
        vph = sw[0] - vn                             # A相の瞬時電圧（中性点基準）
        avg = vph.mean()
        rip = np.cumsum(vph - avg) * T / n / L
        rip -= rip.mean()
        ia = I * math.cos(th)
        peak = max(peak, np.max(np.abs(ia + rip)))
    return peak


def brushed(L, R=0.115, E0=0.0, i0=0.0, iref=25.0, f=20e3, bw=1e3, tend=5e-3):
    """735、B–C の Hブリッジ（バイポーラ相当の平均値モデル＋リップル）。PI は L·ωc, R·ωc、1周期遅れ"""
    T = 1 / f
    kp, ki = L * 2 * math.pi * bw, R * 2 * math.pi * bw
    i, integ, v_next, ipk = i0, E0 + R * i0, E0 + R * i0, abs(i0)
    for k in range(int(tend / T)):
        v = v_next
        # 1周期の中で電圧±VBをデューティで切り替える（リップル込みの最大を拾う）
        d = min(max((v / VB + 1) / 2, 0), 1)
        for seg, vv in ((d, VB), (1 - d, -VB)):
            dt = seg * T
            # L di/dt = vv - R i - E を解析的に
            tau = L / R
            ifin = (vv - E0) / R
            i = ifin + (i - ifin) * math.exp(-dt / tau)
            ipk = max(ipk, abs(i))
        e = iref - i
        integ += ki * e * T
        v_next = min(max(kp * e + integ + 0 * E0, -VB), VB)
        integ = min(max(integ, -VB), VB)
    return ipk


if __name__ == "__main__":
    print("== 5010 振幅25A（相電流の瞬間の最大）")
    for f in (20e3, 40e3):
        print("  %2dkHz " % (f / 1e3) + "  ".join("m=%.1f: %.1fA" % (m, svpwm_peak(m=m, f=f)) for m in (0.3, 0.6, 0.9, 1.0)))
    print("== 735 20kHz PI 帯域1kHz・1周期遅れ")
    for L in (100e-6, 300e-6, 50e-6):
        a = brushed(L, E0=0, i0=0, iref=25)
        b = brushed(L, E0=24.0, i0=25, iref=-25)
        print("  L=%3dµH  停動 0→25A: 最大 %.1fA   全速(24V)で+25→−25A反転: 最大 %.1fA" % (L * 1e6, a, b))
