"""2026-11-26 FET・基板の損失と温度の見積もり（式は報告書と同じ）。python sim/heat_calc.py"""
import math

# --- FET: NTMFS5C628NL（データシート）
RDS25 = 2.4e-3        # Rds(on) max, VGS=10V, 25℃
KT = 1.5              # Tj≈100℃での倍率（推定。データシートの温度特性の図から読む値は未確認）
RDS = RDS25 * KT
QGTH, QGS, QGD, QG = 6e-9, 12e-9, 4.5e-9, 52e-9
QGS2 = QGS - QGTH     # しきい値からプラトーまで
COSS = 1700e-12       # VDS=25V
QRR = 60e-9
VSD = 0.8             # ボディダイオード順電圧（25℃ typ）
RJC = 1.3
VGS = 10.0
# --- 回路
VB = 25.2             # 6S満充電
RSH = 0.5e-3
TDT = 600e-9          # デッドタイム（ファーム500ns + DRV約100ns）
IDRV = {"18k": (30e-3, 60e-3), "75k": (60e-3, 120e-3)}
# --- 熱（推定）
H = 10.0                       # 自然空冷の熱伝達率 W/m²K
A = 2 * 0.092 * 0.068          # 基板両面
RBA = 1 / (H * A)              # 基板→周囲
RSP = 10.0                     # FET底面→基板全体（広がり抵抗、推定）
TA = 40.0


def sw_times(idrv):
    isrc, isnk = IDRV[idrv]
    return (QGS2 + QGD) / isrc, (QGS2 + QGD) / isnk


def bldc(irms, f, idrv):
    """3相正弦波（FOC）。1相あたりの損失の内訳と、全体・最も熱いFET"""
    ton, toff = sw_times(idrv)
    iabs = 2 * math.sqrt(2) / math.pi * irms
    p = dict(
        sw=0.5 * VB * iabs * (ton + toff) * f,
        rr=QRR * VB * f,
        oss=COSS * VB ** 2 * f,
        cond=RDS * irms ** 2,
        dt=VSD * iabs * 2 * TDT * f,
        sh=0.5 * RSH * irms ** 2,
    )
    ph = sum(p.values()) - p["sh"]
    tot = 3 * (ph + p["sh"])
    fet = ph / 2
    tj = TA + tot * RBA + fet * (RJC + RSP)
    return p, tot, fet, tj


def dc(i, f, idrv, d=0.5):
    """ブラシ付き: 片側の足をPWM（高側がスイッチ）、反対側の低側は常時オン"""
    ton, toff = sw_times(idrv)
    hs = 0.5 * VB * i * (ton + toff) * f + QRR * VB * f + COSS * VB ** 2 * f + RDS * i ** 2 * d
    ls = RDS * i ** 2 * (1 - d) + VSD * i * 2 * TDT * f
    other = RDS * i ** 2
    sh = RSH * i ** 2 * (1 - d) + RSH * i ** 2
    tot = hs + ls + other + sh
    tj = TA + tot * RBA + hs * (RJC + RSP)
    return hs, tot, tj


if __name__ == "__main__":
    print("RBA %.1f ℃/W" % RBA)
    for idrv in ("18k", "75k"):
        ton, toff = sw_times(idrv)
        print(idrv, "ton %.0f ns toff %.0f ns" % (ton * 1e9, toff * 1e9))
    for idrv in ("18k", "75k"):
        for f in (20e3, 30e3):
            for irms in (6, 10, 15):
                p, tot, fet, tj = bldc(irms, f, idrv)
                print("BLDC %s %2dkHz %2dA | " % (idrv, f / 1e3, irms) + " ".join("%s %.2f" % kv for kv in p.items())
                      + " | total %.2f W  hotFET %.2f W  Tj %.0f ℃" % (tot, fet, tj))
    for idrv in ("18k", "75k"):
        for f in (20e3, 10e3):
            for i in (15, 20):
                hs, tot, tj = dc(i, f, idrv)
                print("DC   %s %2dkHz %2dA | HS %.2f W total %.2f W Tj %.0f ℃" % (idrv, f / 1e3, i, hs, tot, tj))
