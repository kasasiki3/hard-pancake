"""最大25A運用の確認（2026-12-02）その2: 逆起電力・回生・全オフ・抜き挿しでVBUSがどこまで上がるか（LTspice、電源系の集中定数）。
ブリッジは6個のスイッチ（2.4mΩ）＋ボディダイオード。全オフの事象は、相のインダクタに電流の初期値を入れて t=0 で全部オフにする。
VBUS: 電解 HHXF630ARA820MJA0G 82µF×3（各22mΩ・6nH）＋セラミック計8µF。TVS SMBJ30A は 33.3V から 1.218Ω の直線（12.4Aで48.4V、データシートの2点）。
電池: 25.2V・25mΩ、電線1µH・5mΩ、Q7 2.4mΩ。モーター: 5010（相20µH・相0.04Ω〔線間0.08Ω〕・7極対・360KV、推定）、735（100µH／300µH・0.115Ω、Lは未確認）。
定格: FET 60V、DRV8323 VM 65V、TVS 600W(10/1000µs)、ボディダイオード IS 120A。
使い方: python sim/r25_bus.py"""
import math, os, re, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
OUT = os.path.join(HERE, "run", "r25"); os.makedirs(OUT, exist_ok=True)
VB = 25.2
M5010 = dict(L=20e-6, R=0.04, pp=7, kv=360)

BUS = """* bus
Le1 dh e1 6n
Re1 e1 e2 {resr}
Ce1 e2 0 246u ic={v0}
Ccer dh 0 8u ic={v0}
Rload dh 0 250
Btvs dh 0 I=limit((V(dh)-33.3)/1.218, 0, 1k)
"""


def bridge(mot3=True):
    s = [".model SWM SW(Ron=2.4m Roff=1Meg Vt=0.5 Vh=0)", ".model DB D(Is=1e-11 N=1.05 Rs=3m Cjo=4n)"]
    for p in ("a", "b", "c") if mot3 else ("b", "c"):
        s += ["Sh%s dh %s gh%s 0 SWM" % (p, p, p), "Dh%s %s dh DB" % (p, p), "Sl%s %s 0 gl%s 0 SWM" % (p, p, p), "Dl%s 0 %s DB" % (p, p),
              "Vgh%s gh%s 0 0" % (p, p), "Vgl%s gl%s 0 0" % (p, p)]
    return s


def battery(on, ibat0):
    if not on:
        return []
    return ["Vbat bat 0 %g" % VB, "Rbat bat b1 30m", "Lcab b1 dh 1u ic=%g" % ibat0]


def run(tag, lines, tend, meas):
    net = "\n".join(["* " + tag] + lines + [".options reltol=1e-3 abstol=1e-6 vntol=1e-4 cshunt=1e-15 maxstep=%g" % (tend / 2000),
                                            ".tran 0 %g 0 uic" % tend] + meas + [".end"]) + "\n"
    f = os.path.join(OUT, tag + ".cir")
    open(f, "w", encoding="utf-8").write(net)
    subprocess.run([LT, "-b", f], timeout=900, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read(); t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", t)}
    if not m:
        print("  失敗", tag, t[-500:])
    return m


MEAS = [".meas TRAN vmax MAX V(dh)", ".meas TRAN itvs MAX (V(dh)-33.3)/1.218", ".meas TRAN etvs INTEG limit((V(dh)-33.3)/1.218,0,1k)*V(dh)",
        ".meas TRAN ptvs MAX limit((V(dh)-33.3)/1.218,0,1k)*V(dh)"]


def alloff(motor, L, R, E, i0, bat, regen, v0=VB, tend=3e-3):
    """t=0 で全オフ。735はB–Cの2端子（E=直流）、5010は3相（最悪角 A=±i0、B・C=∓i0/2、逆起電力はq軸にそろえる）。
    regen=True は電流が逆起電力と逆向き（減速中）＝全オフ後も逆起電力がエネルギーを押し込む向き。"""
    sg = -1 if regen else 1
    s = [BUS.format(resr="7.3m", v0=v0)] + bridge(motor == "5010")
    if motor == "735":
        # 相B→モーター→相C の向きを電流の正。E は電流と同じ向きで電圧降下（力行）、回生は電流を逆にする
        s += ["Lm b m1 %g ic=%g" % (L, sg * i0), "Rm m1 m2 %g" % R, "Vemf m2 c %g" % E]
        ib0 = (E * i0 * sg + R * i0 ** 2) / VB if bat else 0
    else:
        w = 2 * math.pi * 1000
        for k, (p, ii) in enumerate((("a", i0), ("b", -i0 / 2), ("c", -i0 / 2))):
            ph = -2 * math.pi * k / 3
            # 逆起電力: e_a = E·cos(wt) で t=0 の電流（A=+i0）と同相（力行）
            s += ["L%s %s %sm %g ic=%g" % (p, p, p, L, sg * ii), "R%s %sm %se %g" % (p, p, p, R),
                  "V%se %se n SINE(0 %g 1k 0 0 %g)" % (p, p, E, 90 + math.degrees(ph))]
        s += ["Rn n 0 1Meg"]
        ib0 = (1.5 * E * i0 * sg) / VB if bat else 0
    s += battery(bat, ib0)
    return run("off_%s_%g_%g_%s_%s_%g" % (motor, L * 1e6, E, "bat" if bat else "nobat", "regen" if regen else "mot", v0), s, tend,
               MEAS + [".meas TRAN tz WHEN %s=0.5 FALL=1" % ("abs(I(Lm))" if motor == "735" else "abs(I(La))")])


def overspeed(motor, ratio, bat, tend=40e-3):
    """FETは全部オフのまま、外から回されて線間の逆起電力の波高が ratio×25.2V。"""
    s = [BUS.format(resr="7.3m", v0=VB)] + bridge(motor == "5010")
    if motor == "735":
        s += ["Lm b m1 100u", "Rm m1 m2 0.115", "Vemf c m2 %g" % (ratio * VB)]
    else:
        epk = ratio * VB / math.sqrt(3)
        rpm = ratio * VB * M5010["kv"]
        fe = rpm / 60 * M5010["pp"]
        for k, p in enumerate("abc"):
            s += ["L%s %s %sm %g" % (p, p, p, M5010["L"]), "R%s %sm %se %g" % (p, p, p, M5010["R"]),
                  "V%se %se n SINE(0 %g %g 0 0 %g)" % (p, p, epk, fe, -120 * k)]
        s += ["Rn n 0 1Meg"]
    s += battery(bat, 0)
    ms = MEAS + [".meas TRAN vavg AVG V(dh) FROM %g TO %g" % (tend / 2, tend),
                 ".meas TRAN tvsavg AVG limit((V(dh)-33.3)/1.218,0,1k)*V(dh) FROM %g TO %g" % (tend / 2, tend),
                 ".meas TRAN idmax MAX I(Dl%s)" % ("b" if motor == "735" else "a")]
    if bat:
        ms += [".meas TRAN ibat AVG -I(Lcab) FROM %g TO %g" % (tend / 2, tend)]
    if motor == "735":
        ms += [".meas TRAN imot AVG I(Lm) FROM %g TO %g" % (tend / 2, tend)]
    else:
        ms += [".meas TRAN imot RMS I(La) FROM %g TO %g" % (tend / 2, tend)]
    return run("os_%s_%g_%s" % (motor, ratio, "bat" if bat else "nobat"), s, tend, ms)


def hotplug(lcab, rbat):
    s = [BUS.format(resr="7.3m", v0=0), "Vbat bat 0 %g" % VB, "Rbat bat b1 %g" % rbat, "Lcab b1 b2 %g ic=0" % lcab,
         "Rq7 b2 dh 2.4m"]
    return run("hp_%g_%g" % (lcab * 1e6, rbat * 1e3), s, 400e-6, MEAS + [".meas TRAN ipk MAX I(Lcab)", ".meas TRAN icer MAX I(Ccer)"])


def tvs_time(p_avg):
    """SMBJ 系の Ppk–tp 曲線（600W@1ms、片対数でおおむね tp^-0.5）から、平均電力 p_avg を何秒もつか（目安、推定）"""
    return 1e-3 * (600.0 / p_avg) ** 2 if p_avg > 0 else float("inf")


if __name__ == "__main__":
    f = lambda m, k, s="%.1f": (s % m[k]) if k in m else "—"
    print("== 1. 25Aで全オフ（VDS監視・ENABLE断・ブレーク）  初期VBUS 25.2V")
    for motor, L, R, E in (("735", 100e-6, 0.115, 0), ("735", 100e-6, 0.115, 24), ("735", 300e-6, 0.115, 24),
                           ("5010", 20e-6, 0.04, 0), ("5010", 20e-6, 0.04, 13.8)):
        for bat in (True, False):
            for regen in ((False, True) if E else (False,)):
                m = alloff(motor, L, R, E, 25, bat, regen)
                print("  %-4s L=%3gµH E=%4.1fV %-6s %-4s | VBUS最大 %sV  TVS %sA %smJ | 電流が0まで %sµs" % (
                    motor, L * 1e6, E, "電池あり" if bat else "電池なし", "回生" if regen else "力行", f(m, "vmax"),
                    f(m, "itvs") if m.get("itvs", 0) > 0 else "0", f(m, "etvs", "%.2f") if False else ("%.1f" % (m.get("etvs", 0) * 1e3)),
                    ("%.0f" % (m["tz"] * 1e6)) if "tz" in m else "—"), flush=True)
    print("\n== 2. 電池なし（ヒューズ断・XT60抜け）で25A回生→VBUS 30Vで過電圧遮断（COMP3）→全オフ")
    # 回生25A（D≈E/VBUS）でバスへ約24A。246µF+8µFを25.2→30Vまで約51µs、分圧のRC 5.3µs＋遅れで約0.6V行き過ぎて30.6Vで全オフ
    for motor, L, R, E in (("735", 100e-6, 0.115, 24), ("735", 300e-6, 0.115, 24), ("5010", 20e-6, 0.04, 13.8)):
        m = alloff(motor, L, R, E, 25, False, True, v0=30.6)
        print("  %-4s L=%3gµH E=%4.1fV | VBUS最大 %sV  TVS %sA %.1fmJ" % (motor, L * 1e6, E, f(m, "vmax"), f(m, "itvs") if m.get("itvs", 0) > 0 else "0", m.get("etvs", 0) * 1e3), flush=True)
    print("  過電圧遮断が効かない（ファームが回生を続ける）と: TVS に約24Aを押し込む → 33.3+1.218×24 ≈ %.0fV（12.4Aを超える外挿）＝FET 60V・DRV 65V を超える" % (33.3 + 1.218 * 24))
    print("\n== 3. 外から回されて逆起電力がVBUSを超える（FETは全部オフ）")
    for motor in ("735", "5010"):
        for ratio in (1.1, 1.3, 1.5):
            for bat in (True, False):
                m = overspeed(motor, ratio, bat)
                pt = m.get("tvsavg", 0)
                print("  %-4s 逆起電力 %.1f倍（線間波高 %.1fV） %-4s | VBUS平均 %sV 最大 %sV | モーター電流 %sA | 電池への充電 %sA | ダイオード最大 %sA | TVS平均 %.0fW（もつ時間の目安 %s）" % (
                    motor, ratio, ratio * VB, "電池あり" if bat else "電池なし", f(m, "vavg"), f(m, "vmax"), f(m, "imot"), f(m, "ibat") if bat else "—",
                    f(m, "idmax", "%.0f"), pt, ("%.3gs" % tvs_time(pt)) if pt > 1 else "—"), flush=True)
    print("\n== 4. 電源の抜き挿し（空のVBUSへ満充電の6Sを挿す）")
    for lc in (0.3e-6, 1e-6, 2e-6):
        for rb in (10e-3, 30e-3):
            m = hotplug(lc, rb)
            print("  電線 %.1fµH 電池 %gmΩ | VBUS最大 %sV  突入 %sA  TVS %sA %.2fmJ" % (lc * 1e6, rb * 1e3, f(m, "vmax"), f(m, "ipk", "%.0f"),
                                                                                f(m, "itvs") if m.get("itvs", 0) > 0 else "0", m.get("etvs", 0) * 1e3), flush=True)
