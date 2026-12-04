"""固いパンケーキ: KiCad回路図ジェネレータ。

部品・接続(ネット)・配置をここに書き、シート内の接続は自動配線(迷路法)で線を引いた
.kicad_sch 一式を kicad/ に出力する。ネットラベルは使わない。シートをまたぐ信号だけ
階層ラベルにし、ルートシートでシートピン同士を線でつなぐ。電源は電源シンボル。

実行: python tools/gen_sch.py
"""
import heapq
import math
import os
import subprocess
import sys
import uuid

sys.path.insert(0, os.path.dirname(__file__))
from sexp import Sym, dump, find, first, parse  # noqa: E402

KILIB = "C:/Program Files/KiCad/10.0/share/kicad/symbols/"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "kicad")
PROJECT = "pancake"
POWER_NETS = {"GND": "power:GND", "+3V3": "power:+3V3", "+5V": "power:+5V",
              "+12V": "power:+12V", "VBUS": "power:VBUS",
              "GND_ISO": "pancake:GND_ISO"}
NC = None
GRID = 2.54
G = 1.27          # routing grid


def uid():
    return str(uuid.uuid4())


# 基板のフットプリントは回路図のUUIDで部品を引くので、作り直しても前回のUUIDを引き継ぐ
def load_old_uuids():
    old = {"sym": {}, "file": {}, "sheet": {}, "root": None}
    rootp = os.path.join(OUT, PROJECT + ".kicad_sch")
    if not os.path.exists(rootp):
        return old
    t = parse(open(rootp, encoding="utf-8").read())[0]
    old["root"] = first(t, "uuid")[1]
    for sh in find(t, "sheet"):
        fn = next(p[2] for p in find(sh, "property") if p[1] == "Sheetfile")
        old["sheet"][fn.removesuffix(".kicad_sch")] = first(sh, "uuid")[1]
    for pg in old["sheet"]:
        fp = os.path.join(OUT, pg + ".kicad_sch")
        if not os.path.exists(fp):
            continue
        t = parse(open(fp, encoding="utf-8").read())[0]
        old["file"][pg] = first(t, "uuid")[1]
        for s in find(t, "symbol"):
            if not first(s, "lib_id"):
                continue
            ref = next((p[2] for p in find(s, "property") if p[1] == "Reference"), None)
            if ref and not ref.startswith("#"):
                old["sym"][(pg, ref)] = first(s, "uuid")[1]
    return old


# ---------------------------------------------------------------- symbols
_libcache = {}


def libsym(lib_id):
    """Return a flattened lib symbol (list) named lib_id."""
    lib, name = lib_id.split(":")
    if lib == "pancake":
        return CUSTOM[name](lib_id)
    if lib not in _libcache:
        tree = parse(open(KILIB + lib + ".kicad_sym", encoding="utf-8").read())[0]
        _libcache[lib] = {s[1]: s for s in find(tree, "symbol")}
    syms = _libcache[lib]
    der = syms[name]
    ext = first(der, "extends")
    base = syms[ext[1]] if ext else der
    out = [Sym("symbol"), lib_id]
    props = {p[1]: p for p in find(base, "property")}
    for p in find(der, "property"):
        props[p[1]] = p
    for item in base[2:]:
        if not isinstance(item, list):
            continue
        if item[0] in ("property", "symbol", "extends", "embedded_fonts"):
            continue
        out.append(item)
    out.extend(props.values())
    for sub in find(base, "symbol"):
        sub = list(sub)
        sub[1] = name + sub[1][len(base[1]):]
        out.append(sub)
    if lib_id == "Interface_USB:CH340C":
        # V3 is tied to VCC in 3.3V mode (datasheet); mark it power input so ERC
        # does not see two power outputs on +3V3.
        for sub in find(out, "symbol"):
            for p in find(sub, "pin"):
                if first(p, "number")[1] == "4":
                    p[1] = Sym("power_in")
    return out


def pins_of(sym):
    """[(number, name, type, x, y, angle)] in symbol coordinates."""
    res = []
    for sub in find(sym, "symbol"):
        for p in find(sub, "pin"):
            at = first(p, "at")
            res.append((first(p, "number")[1], first(p, "name")[1], str(p[1]),
                        float(at[1]), float(at[2]), float(at[3]) if len(at) > 3 else 0.0))
    return res


def graphics_pts(sym):
    """Outline points of the symbol body (symbol coordinates)."""
    pts = []
    for sub in find(sym, "symbol"):
        for g in sub:
            if not isinstance(g, list):
                continue
            k = g[0]
            if k == "rectangle":
                for kk in ("start", "end"):
                    p = first(g, kk)
                    pts.append((float(p[1]), float(p[2])))
            elif k in ("polyline", "bezier"):
                for xy in find(first(g, "pts"), "xy"):
                    pts.append((float(xy[1]), float(xy[2])))
            elif k == "circle":
                c, r = first(g, "center"), float(first(g, "radius")[1])
                pts += [(float(c[1]) - r, float(c[2]) - r), (float(c[1]) + r, float(c[2]) + r)]
            elif k == "arc":
                for kk in ("start", "mid", "end"):
                    p = first(g, kk)
                    pts.append((float(p[1]), float(p[2])))
    return pts


def _font():
    return [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]]]


def _prop(name, value, x, y, hide=False):
    eff = _font()
    if hide:
        eff.append([Sym("hide"), Sym("yes")])
    return [Sym("property"), name, value, [Sym("at"), x, y, 0], eff]


def make_ic(name, ref, left, right, width=15.24):
    """Box symbol. left/right: [(num, name, type)] top to bottom; None = gap."""
    n = max(len(left), len(right))
    h = (n + 1) * GRID
    top = math.ceil(h / 2 / GRID) * GRID

    def build(lib_id):
        body = [Sym("symbol"), name + "_0_1",
                [Sym("rectangle"), [Sym("start"), -width / 2, top],
                 [Sym("end"), width / 2, top - h - GRID],
                 [Sym("stroke"), [Sym("width"), 0.254], [Sym("type"), Sym("default")]],
                 [Sym("fill"), [Sym("type"), Sym("background")]]]]
        pins = [Sym("symbol"), name + "_1_1"]
        for side, lst in ((0, left), (1, right)):
            for i, p in enumerate(lst):
                if p is None:
                    continue
                num, pname, ptype = p
                y = top - GRID * (i + 1)
                x = -width / 2 - 5.08 if side == 0 else width / 2 + 5.08
                ang = 0 if side == 0 else 180
                pins.append([Sym("pin"), Sym(ptype), Sym("line"), [Sym("at"), x, y, ang],
                             [Sym("length"), 5.08],
                             [Sym("name"), pname, _font()],
                             [Sym("number"), num, _font()]])
        return [Sym("symbol"), lib_id,
                [Sym("pin_names"), [Sym("offset"), 1.016]],
                [Sym("exclude_from_sim"), Sym("no")], [Sym("in_bom"), Sym("yes")],
                [Sym("on_board"), Sym("yes")],
                _prop("Reference", ref, 0, top + 2.54),
                _prop("Value", name, 0, top - h - 5.08),
                _prop("Footprint", "", 0, 0, True),
                _prop("Datasheet", "", 0, 0, True),
                _prop("Description", "", 0, 0, True),
                body, pins]
    return build


# 絶縁側GNDの電源シンボル (標準のGND2を土台に名前だけ替える)
def make_gnd_iso(lib_id):
    src = libsym("power:GND2")
    src[1] = lib_id
    for p in find(src, "property"):
        if p[1] == "Value":
            p[2] = "GND_ISO"
        elif p[1] == "Description":
            p[2] = "CANの絶縁側GND"
    for sub in find(src, "symbol"):
        sub[1] = sub[1].replace("GND2", "GND_ISO", 1)
    return src


def _rows(d):
    """{row: pin} -> list with gaps (None)."""
    return [d.get(i) for i in range(max(d) + 1)]


# DRV8323RHのピンの並び（回路図の見た目だけ。行番号＝2.54mm刻み）。右側は各相のFETの高さに合わせて
# GH・SH・GL・SP・SNを4行おきに並べ、相の間は PH_PITCH 行。左側は外付け部品をぶら下げる間をあける
PH_ROW0, PH_PITCH = 13, 30
DRV_RIGHT = {0: ("5", "VCP", "passive"), 2: ("6", "VM", "power_in"), 5: ("7", "VDRAIN", "input"),
             7: ("4", "CPH", "passive"), 11: ("3", "CPL", "passive")}
for _k, (_ph, _pins) in enumerate(zip("ABC", [("8", "9", "10", "11", "12"),
                                               ("17", "16", "15", "14", "13"),
                                               ("18", "19", "20", "21", "22")])):
    for _j, (_n, _f, _t) in enumerate(zip(_pins, ("GH", "SH", "GL", "SP", "SN"),
                                          ("output", "passive", "output", "passive", "passive"))):
        DRV_RIGHT[PH_ROW0 + PH_PITCH * _k + 4 * _j] = (_n, _f + _ph, _t)
DRV_LEFT = {0: ("28", "nFAULT", "open_collector"),
            2: ("37", "INHA", "input"), 3: ("38", "INLA", "input"), 4: ("39", "INHB", "input"),
            5: ("40", "INLB", "input"), 6: ("41", "INHC", "input"), 7: ("42", "INLC", "input"),
            8: ("33", "ENABLE", "input"), 9: ("34", "CAL", "input"),
            13: ("25", "SOA", "output"), 20: ("24", "SOB", "output"), 27: ("23", "SOC", "output"),
            34: ("29", "MODE", "input"), 35: ("30", "IDRIVE", "input"), 42: ("31", "VDS", "input"),
            49: ("32", "GAIN", "input"), 50: ("36", "DVDD", "power_out"),
            57: ("26", "VREF", "power_in"),
            59: ("35", "AGND", "power_in"), 60: ("27", "DGND", "power_in"),
            61: ("2", "PGND", "power_in"), 62: ("43", "BGND", "power_in"),
            63: ("49", "PAD", "passive"), 64: ("46", "NC", "no_connect"),
            67: ("47", "VIN", "power_in"), 69: ("48", "nSHDN", "input"),
            72: ("45", "SW", "output"), 76: ("44", "CB", "passive"), 80: ("1", "FB", "input")}

# STM32G474CBT6（LQFP-48）: 機能ごとにまとめた並び。左はエンコーダ・SWD・BOOT0・LED・水晶、
# 右は他のシートへの信号・CAN・電源・未使用ピン
def _io(num, name):
    return (num, name, "bidirectional")


MCU_LEFT = {0: _io("14", "PA6"), 9: _io("12", "PA4"), 18: _io("13", "PA5"),
            32: _io("41", "PB4"), 33: _io("43", "PB6"), 35: _io("40", "PB3"), 36: _io("44", "PB7"),
            38: _io("42", "PB5"),
            43: _io("37", "PA13"), 44: _io("38", "PA14"), 45: ("7", "PG10", "input"),
            48: ("45", "PB8", "input"), 51: _io("46", "PB9"), 54: _io("22", "PB10"),
            60: ("5", "PF0", "input"), 64: ("6", "PF1", "output")}
MCU_RIGHT = {0: _io("8", "PA0"), 1: _io("9", "PA1"), 2: _io("15", "PA7"), 3: _io("16", "PB0"),
             5: _io("25", "PB11"),
             7: _io("30", "PA8"), 8: _io("27", "PB13"), 9: _io("31", "PA9"), 10: _io("28", "PB14"),
             11: _io("32", "PA10"), 12: _io("29", "PB15"),
             14: _io("18", "PB2"), 15: _io("17", "PB1"), 16: _io("26", "PB12"),
             19: _io("10", "PA2"), 20: _io("11", "PA3"),
             22: _io("33", "PA11"), 23: _io("34", "PA12"),
             27: ("24", "VDD", "power_in"), 28: ("36", "VDD", "power_in"), 29: ("48", "VDD", "power_in"),
             30: ("21", "VDDA", "power_in"), 31: ("20", "VREF+", "power_in"), 32: ("1", "VBAT", "power_in"),
             34: ("23", "VSS", "power_in"), 35: ("35", "VSS", "power_in"), 36: ("47", "VSS", "power_in"),
             37: ("19", "VSSA", "power_in"),
             40: _io("2", "PC13"), 41: _io("3", "PC14"), 42: _io("4", "PC15"), 43: _io("39", "PA15")}
# 2026-11-29 CA-IS2062A（LGA-16、JLCのエコノミーPCBAで載らない・LCSCで単体販売なし）→ TI ISO1044BDR（SOIC-8、CAN FD 5Mbps、C2878225）。2026-12-03 JLCの棚のリール品が2個になったので同じチップのチューブ品 ISO1044BD（C2878198）へ。
# 絶縁電源は内蔵しないので、CAN側の5VはRJ45の4-5番の12V（バスから来る）をL78M05で落として作る
U6_LEFT = {0: ("3", "RXD", "output"), 1: ("2", "TXD", "input"),
           8: ("1", "VCCA", "power_in"), 12: ("4", "GNDA", "power_in")}
# 2026-12-04 ISO1044BD が在庫3個で足りず 3PEAK TPT71044-SOAR（WSOP-8 幅広、C37730598）へ。バス側のピン番号が違う（5 GNDB・6 CANL・7 CANH・8 VCCB）
U6_RIGHT = {0: ("7", "CANH", "bidirectional"), 1: ("6", "CANL", "bidirectional"),
            4: ("8", "VCCB", "power_in"), 12: ("5", "GNDB", "power_in")}


def ic_row(left, right, y, i):
    """make_ic の部品を y に置いたときの行 i のピンの y 座標"""
    n = max(len(_rows(left)), len(_rows(right)))
    top = math.ceil((n + 1) * GRID / 2 / GRID) * GRID
    return round(y - top + GRID * (i + 1), 4)


CUSTOM = {
    "DRV8323RH": make_ic("DRV8323RH", "U", _rows(DRV_LEFT), _rows(DRV_RIGHT), 25.4),
    "RT9013-33": make_ic("RT9013-33", "U", [
        ("1", "VIN", "power_in"), ("3", "EN", "input"), ("2", "GND", "power_in")], [
        ("5", "VOUT", "power_out"), ("4", "NC", "no_connect")]),
    "TPT71044": make_ic("TPT71044", "U", _rows(U6_LEFT), _rows(U6_RIGHT), 25.4),
    "STM32G474CBT6": make_ic("STM32G474CBT6", "U", _rows(MCU_LEFT), _rows(MCU_RIGHT), 20.32),
    "GND_ISO": make_gnd_iso,
}

# ---------------------------------------------------------------- design
FP = {
    "R0402": "Resistor_SMD:R_0402_1005Metric", "R0603": "Resistor_SMD:R_0603_1608Metric",
    "R2512": "pancake:RLM25_Shunt_Pad3.1x4.0mm",    # シャント専用（RLM25の推奨ランド、2026-11-28 査読r1128の#1）
    "R1206": "Resistor_SMD:R_1206_3216Metric",
    "C0402": "Capacitor_SMD:C_0402_1005Metric", "C0603": "Capacitor_SMD:C_0603_1608Metric",
    "C0805": "Capacitor_SMD:C_0805_2012Metric", "C1206": "Capacitor_SMD:C_1206_3216Metric",
    "C1210": "Capacitor_SMD:C_1210_3225Metric", "CP10": "Capacitor_SMD:CP_Elec_10x10.5",
    "SMB": "Diode_SMD:D_SMB", "SMA": "Diode_SMD:D_SMA", "LED0603": "LED_SMD:LED_0603_1608Metric",
    "SOT23": "Package_TO_SOT_SMD:SOT-23", "SOT23-5": "Package_TO_SOT_SMD:SOT-23-5",
    "SOT23-6": "Package_TO_SOT_SMD:SOT-23-6", "SOIC8": "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", "SOIC8W": "Package_SO:SOIC-8_7.5x5.85mm_P1.27mm",
    "XTAL3225": "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm",
}

# JLCの部品番号 (Basic または Preferred Extended)。照合で別の部品に置き換わらないように回路図へ入れる
LCSC = {
    ("1uF 50V", "C_0603_1608"): "C15849", ("4.7uF 16V", "C_0603_1608"): "C19666",
    ("100nF 100V", "C_0805_2012"): "C28233", ("47nF 50V", "C_0603_1608"): "C1622",
    ("10uF 50V", "C_1206_3216"): "C13585", ("22uF 25V", "C_1206_3216"): "C12891",
    ("10uF 25V", "C_0805_2012"): "C15850", ("100nF", "C_0402_1005"): "C307331",
    ("100nF 50V", "C_0402_1005"): "C307331", ("10nF", "C_0402_1005"): "C15195",
    ("1nF", "C_0402_1005"): "C1523", ("4.7nF", "C_0402_1005"): "C1538",
    ("10pF", "C_0402_1005"): "C32949", ("120", "R_0402_1005"): "C25079",
    ("100", "R_0402_1005"): "C25076", ("1k", "R_0402_1005"): "C11702",
    ("5.6k", "R_0402_1005"): "C25908", ("10k", "R_0402_1005"): "C25744",
    ("18k", "R_0402_1005"): "C25762", ("75k", "R_0402_1005"): "C25798", ("100k", "R_0402_1005"): "C25741",
    ("LED", "LED_0603_1608"): "C2286", ("TS-1187A-B-A-B", None): "C318884",
    # 値だけで決まるもの（2026-11-26 JLCの在庫で確認）
    # 2026-12-01 入力電解を118EC447(100uF 63V, C46528099)→日本ケミコン HHXF630ARA820MJA0G(82uF 63V, 135℃, 22mΩ, C20233763)へ変更
    ("82uF 63V", None): "C20233763", ("SMBJ30A", None): "C19077584", ("BAT54C", None): "C37704",
    ("XT60PW-M", None): "C98732", ("RT9013-33GB", None): "C47773", ("ESDCAN24-2BLY", None): "C246766",
    ("エンコーダ1", None): "C225449", ("エンコーダ2", None): "C225449", ("SWD", None): "C157993",
    ("RJ45", None): "C-00159", ("STM32G474CBT6", None): "C730123", ("SRV05-4", None): "C85364",
    ("TPT71044-SOAR", None): "C37730598", ("L78M05ABDT-TR", None): "C58069", ("16MHz", None): "C13738", ("2.2uF 100V", None): "C5449052",
    ("SS16", None): "C18199176", ("22uH", None): "C83454", ("NTMFS5C628NLT1G", None): "C145537",
    ("1m", None): "C459678",    # 2026-12-03 0.5mΩ RLM25FEGMR50M(C710260) → 1mΩ RLP25FEGR001（3W ±50ppm、同じTA-I、推奨ランドは0.5mΩと同じ3.1×4.0mm・間1.3mm）
    ("10k NTC", None): "C13564", ("DRV8323RHRGZR", None): "C543035",
    ("1uF 50V", "C_1206_3216"): "C1848", ("SN74LVC1G17", None): "C7394021",    # 2026-11-29 TI純正(DBVT C2862344 $0.42)→UMWのDBVR($0.039、在庫2万)。ピン配置は同じ（1 NC・2 A・3 GND・4 Y・5 VCC）、入力は電源によらず5.5Vまで
    ("2.2", "R_1206_3216"): "C2907376", ("2.2nF 100V", "C_0603_1608"): "C113804",
    ("1uF 100V", "C_0805_2012"): "C5370002", ("0", "R_0603_1608"): "C21189", ("4.7", "R_0603_1608"): "C23164",
    # 手はんだのピンヘッダ（2026-11-29）
    ("RB160M-30", None): "C7502715",
    # 2026-11-29 取付費を減らす置き換え: SMBJ30A・SS16を同じ型番のPreferred（hongjiacheng）へ、水晶を8MHz(Extended)→16MHz(YXC、Basic、CL 9pF)へ、
    # 負荷容量を15pF→10pF（Basic）、相の2.2µF 100V 1210をSamsung→CCTC（どちらもExtended、1個$0.08安い）
    # 逆接保護のゲートのツェナー（2026-11-29。JLCのBasicにツェナーは無く、Preferred＝取付費なし）
    ("BZT52C12", None): "C19077410",
    ("終端ON", "PinHeader_1x02_P2.54mm_Vertical"): "C124375", ("CAN1/CAN2", "PinHeader_1x03_P2.54mm_Vertical"): "C49257",
}

PAGES = {}    # page -> list of comps
PORTS = {}    # page -> list of (net, x, y, side, shape)
FLAGS = {}    # page -> list of (net, x, y)
TIES = {}     # page -> list of (net~tag, x, y, block)
_counts = {}
CUR_BLOCK = ["?"]


def block(name):
    CUR_BLOCK[0] = name


def comp(page, prefix, lib_id, value, nets, at, rot=0, fp=None, mpn=None, in_bom=True,
         txt=None, mirror=False, dnp=False, vlabel=False):
    """at: (x, y) mm. y may be a net name: align with that net's pin already placed."""
    _counts[prefix] = _counts.get(prefix, 0) + 1
    ref = "%s%d" % (prefix, _counts[prefix])
    PAGES.setdefault(page, []).append(dict(ref=ref, lib=lib_id, value=value, nets=nets,
                                           fp=FP.get(fp, fp), mpn=mpn, in_bom=in_bom,
                                           rot=rot, at=at, txt=txt, mirror=mirror, dnp=dnp,
                                           vlabel=vlabel,
                                           block=CUR_BLOCK[0]))
    return ref


def R(page, value, a, b, at, rot=0, fp="R0402", txt=None):
    """rot 0: pin1(a) top / 90: pin1 left / 180: pin1 bottom / 270: pin1 right."""
    return comp(page, "R", "Device:R", value, {"1": a, "2": b}, at, rot, fp, txt=txt)


def C(page, value, a, b, at, rot=0, fp="C0402", txt=None):
    return comp(page, "C", "Device:C", value, {"1": a, "2": b}, at, rot, fp, txt=txt)


def port(page, net, at, side, shape="passive"):
    """Hierarchical label. side 'L': text extends left, wire from the right."""
    PORTS.setdefault(page, []).append((net, at[0], at[1], side, shape))


def flag(page, net, at):
    FLAGS.setdefault(page, []).append((net, at[0], at[1], CUR_BLOCK[0]))


def tie(page, key, at):
    """Power symbol for a locally wired power net 'NET~tag'.
    Pins on 'NET~tag' are joined by drawn wires; this symbol ties them to NET."""
    TIES.setdefault(page, []).append((key, at[0], at[1], CUR_BLOCK[0]))


# ======== 電源シート
P = "power"
block("電源入力・保護")
# 2026-11-29 XT60の−は逆接保護のFET（Q7）のドレインへ（BATT-）。基板のGNDはQ7のソース側
comp(P, "J", "Connector_Generic:Conn_01x02", "XT60PW-M", {"1": "VBUS", "2": "BATT-"},
     (35, 60), 180, txt="left", fp="pancake:XT60PW-M_1plus_2minus")
# SMBJ30Aは単方向。極性が見えるようにツェナーの記号を使う（1=K=VBUS、2=A=GND）
comp(P, "D", "Device:D_Zener", "SMBJ30A", {"1": "VBUS", "2": "GND"}, (55, 60), 270, "SMB")
for i in range(3):
    comp(P, "C", "Device:C_Polarized", "82uF 63V", {"1": "VBUS", "2": "GND"}, (72 + 17 * i, 60),
         0, "CP10", "HHXF630ARA820MJA0G")
flag(P, "VBUS", (40, 85))
flag(P, "GND", (60, 85))

flag(P, "+5V", (85, 85))

block("3.3V LDO (RT9013)")
comp(P, "U", "pancake:RT9013-33", "RT9013-33GB",
     {"1": "VIN_LDO", "3": "VIN_LDO", "2": "GND", "5": "+3V3", "4": NC}, (190.5, 121.92),
     fp="SOT23-5")
C(P, "1uF 50V", "VIN_LDO", "GND", (165.1, 124.46), fp="C0603")
comp(P, "#FLG", "power:PWR_FLAG", "PWR_FLAG", {"1": "VIN_LDO"}, (154.94, 118.11), in_bom=False,
     txt="left")
# 5V(降圧) と ST-Link(SWD)の5V をダイオードORしてLDOへ。ST-Linkだけでも MCU・エンコーダが動く
comp(P, "D", "Diode:BAT54C", "BAT54C", {"1": "+5V", "2": "SWD_5V", "3": "VIN_LDO"},
     (165.1, 109.22), 0, "SOT23", txt="above")
C(P, "1uF 50V", "+3V3", "GND", (215.9, 124.46), fp="C0603")

block("VBUS電圧検出 (約62Vフルスケール)")
R(P, "100k", "VBUS", "VBUS_SENSE", (260, 63))
R(P, "5.6k", "VBUS_SENSE", "GND", (260, 82))
C(P, "1nF", "VBUS_SENSE", "GND", (272, 82))
port(P, "VBUS_SENSE", (290, 73.66), "R", "output")

port(P, "SWD_5V", (180.34, None), "R", "input")

# ======== パワー段シート
B = "bridge"
block("ゲートドライバ・5V降圧 (DRV8323RH)")
drv = {"37": "PWM_AH", "38": "PWM_AL", "39": "PWM_BH", "40": "PWM_BL", "41": "PWM_CH",
       "42": "PWM_CL", "33": "DRV_EN", "34": "DRV_CAL", "28": "DRV_NFAULT",
       "25": "SOA", "24": "SOB", "23": "SOC",
       "29": "GND", "30": "IDRIVE", "31": "VDS_SET", "32": NC, "36": "DVDD",    # 32 GAIN: 2026-12-03 DVDD(40倍)→開放(Hi-Z、20倍)
       "26": "+3V3", "35": "GND", "27": "GND", "2": "GND", "43": "GND", "49": "GND", "46": NC,
       "6": "VBUS", "7": "VDRAIN", "5": "VCP", "4": "CPH", "3": "CPL",
       "47": "VBUS", "48": "BUCK_EN", "45": "SW_5V", "44": "CB_5V", "1": "FB_5V"}
for ph, (gh, sh, gl, sp, sn) in zip("ABC", [("8", "9", "10", "11", "12"),
                                           ("17", "16", "15", "14", "13"),
                                           ("18", "19", "20", "21", "22")]):
    drv.update({gh: "GATE_%sH" % ph, sh: "PHASE_" + ph, gl: "GATE_%sL" % ph,
                sp: "SP_" + ph, sn: "SN_" + ph})
# DRVのピンの行 i の y 座標（シンボルを (DRV_X, DRV_Y) に置いたとき）
DRV_X, DRV_Y = 114.3, 149.86


def ry(i):
    return ic_row(DRV_LEFT, DRV_RIGHT, DRV_Y, i)


comp(B, "U", "pancake:DRV8323RH", "DRV8323RHRGZR", drv, (DRV_X, DRV_Y),
     fp="Package_DFN_QFN:Texas_RGZ0048A_VQFN-48-1EP_7x7mm_P0.5mm_EP5.15x5.15mm_ThermalVias")
for net in ("PWM_AH", "PWM_AL", "PWM_BH", "PWM_BL", "PWM_CH", "PWM_CL", "DRV_EN", "DRV_CAL"):
    port(B, net, (40, None), "L", "input")
port(B, "DRV_NFAULT", (40, None), "L", "output")
R(B, "10k", "+3V3", "DRV_NFAULT", (55.88, ry(0) - 5.08))
# SOx = 1.65V - 20mV/A (GAIN=Hi-Z で20倍、1mΩ。2026-12-03 0.5mΩ・40倍から。moteusと同じゲイン20倍で、信号2倍・CSAの整定が速い)
for k, ph in enumerate("ABC"):
    R(B, "100", "SO" + ph, "ISENSE_" + ph, (71.12, "SO" + ph), 270)
    C(B, "1nF", "ISENSE_" + ph, "GND", (55.88, ry(13 + 7 * k) + 5.08))
    port(B, "ISENSE_" + ph, (40, "SO" + ph), "L", "output")
# IDRIVE: 18k=30/60mA、75k=60/120mA。VDS: 18k=0.13V、75k=0.26V
# 2026-11-27 パワー段を横並びにして寄生が減ったので 18k(30/60mA) → 75k(60/120mA)。見積もりでSPxの負側 -0.9V（寄生2倍で-1.7V）
R(B, "75k", "IDRIVE", "GND", (86.36, ry(35) + 5.08))
# 2026-11-28 VDS 18k(0.13V) → 75k(0.26V)。犬型ロボット等の50Aピークのため（高温・オン抵抗最大でも約72Aまで止まらない）
R(B, "75k", "VDS_SET", "GND", (86.36, ry(42) + 5.08))
C(B, "1uF 50V", "DVDD", "GND", (86.36, ry(50) + 5.08), fp="C0603")
C(B, "100nF", "+3V3", "GND", (38.1, 271.78))
C(B, "100nF 100V", "VBUS", "GND", (53.34, 271.78), fp="C0805")
C(B, "10uF 50V", "VBUS", "GND", (68.58, 271.78), fp="C1206")
C(B, "2.2uF 100V", "VBUS", "GND", (83.82, 271.78), fp="C1210")
C(B, "1uF 50V", "VCP", "VBUS", (142.24, ry(0) - 5.08), 180, fp="C0603")
C(B, "47nF 50V", "CPH", "CPL", (142.24, ry(9)), fp="C0603")
C(B, "100nF 50V", "CB_5V", "SW_5V", (88.9, ry(74)), 180, txt="left")
comp(B, "D", "Device:D_Schottky", "SS16", {"1": "SW_5V", "2": "GND"}, (71.12, ry(72) + 3.81), 270,
     "SMA", txt="left")
comp(B, "L", "Device:L", "22uH", {"1": "SW_5V", "2": "+5V"}, (58.42, ry(72)), 270,
     "Inductor_SMD:L_Sunlord_SWPA6045S", "SWPA6045S220MT")
# 0.765V x (1 + 100k/18k) = 5.02V
R(B, "100k", "+5V", "FB_5V", (38.1, ry(80) - 5.08))
R(B, "18k", "FB_5V", "GND", (38.1, ry(80) + 5.08))
C(B, "22uF 25V", "+5V", "GND", (25.4, ry(76)), fp="C1206")
# 相のブロック: GH・SH・GL・SP・SNの行（DRVのピンと同じ高さ）を基準に、上から VBUS~ の線、
# 高側FET、相の線、低側FET、シャントの線、GND~ の線
PH_X = 152.4


def ph_org(k):
    return PH_X, ry(PH_ROW0 + PH_PITCH * k)


for k, ph in enumerate("ABC"):
    block("%s相 ハーフブリッジ" % ph)
    ox, oy = ph_org(k)
    fx = ox + 38.1
    comp(B, "Q", "Transistor_FET:NTMFS016N06CT1G", "NTMFS5C628NLT1G",
         {"4": "GATE_%sH_FET" % ph, "5": "VBUS~" + ph, "1": "PHASE_" + ph, "2": "PHASE_" + ph,
          "3": "PHASE_" + ph}, (fx, oy), txt="right")
    comp(B, "Q", "Transistor_FET:NTMFS016N06CT1G", "NTMFS5C628NLT1G",
         {"4": "GATE_%sL_FET" % ph, "5": "PHASE_" + ph, "1": "SHUNT_" + ph, "2": "SHUNT_" + ph,
          "3": "SHUNT_" + ph}, (fx, oy + 20.32), txt="right")
    comp(B, "R", "Device:R", "1m", {"1": "SHUNT_" + ph, "2": "GND~" + ph}, (fx + 2.54, oy + 35.56),
         0, "R2512", "RLP25FEGR001")
    comp(B, "J", "Connector_Generic:Conn_01x01", "モーター%s" % ph,
         {"1": "PHASE_" + ph}, (ox + 106.68, oy + 10.16), txt="right",
         fp="pancake:MotorPad_6x6_moteus", in_bom=False)
    # 入力コンデンサは上FETドレイン〜シャントのGND端の間に置く (スイッチングループを最小に)
    C(B, "100nF 100V", "VBUS~" + ph, "GND~" + ph, (ox + 124.46, oy + 20.32), fp="C0805", txt="left")
    C(B, "2.2uF 100V", "VBUS~" + ph, "GND~" + ph, (ox + 132.08, oy + 20.32), fp="C1210")
    # スナバ（2.2Ω＋2.2nF、裏面の未実装パッド）は2026-11-26に削除。裏面に部品を置かない方針で、シミュでも効果がほぼ無い
    # （VDSの跳ね31.6V対31.3V）。部品番号がずれないよう欠番にする（R12/14/16、C21/24/27）
    _counts["R"] += 1
    _counts["C"] += 1
    tie(B, "VBUS~" + ph, (fx + 2.54, oy - 11.43))
    tie(B, "GND~" + ph, (fx + 2.54, oy + 43.18))
block("FET温度 (TH2=A相 PA2、TH3=B相 PA3、TH1=C相 PB11)")
# 各相のブロックの横に並べる（TH2=A相、TH3=B相、TH1=C相）
NTC_X = 309.88
R(B, "10k", "+3V3", "NTC_SENSE", (NTC_X, ph_org(2)[1] + 3.81))
comp(B, "TH", "Device:Thermistor_NTC", "10k NTC", {"1": "NTC_SENSE", "2": "GND"},
     (NTC_X, ph_org(2)[1] + 16.51), 0, "R0603", "NCP18XH103F03RB")
port(B, "NTC_SENSE", (NTC_X + 22.86, ph_org(2)[1] + 10.16), "R", "output")

# ======== 制御シート (MCU・CAN・エンコーダ)
M = "ctrl"
# MCUは機能ごとにピンをまとめた自作シンボル（MCU_LEFT / MCU_RIGHT）。左にエンコーダ・SWD・BOOT0・LED・水晶、
# 右に他のシートへの信号・CAN・電源
MCU_X, MCU_Y = 190.5, 132.08


def my(i):
    return ic_row(MCU_LEFT, MCU_RIGHT, MCU_Y, i)


block("MCU")
mcu = {"1": "+3V3", "2": NC, "3": NC, "4": NC, "5": "OSC_IN", "6": "OSC_OUT",
       "7": "NRST", "8": "VBUS_SENSE", "9": "ISENSE_A", "10": "NTC_A", "11": "NTC_B",
       "12": "ENC2_B", "13": "ENC2_Z", "14": "ENC2_A", "15": "ISENSE_B", "16": "ISENSE_C",
       "17": "DRV_CAL", "18": "DRV_EN", "19": "GND", "20": "+3V3", "21": "+3V3", "22": "LED1", "23": "GND",
       "24": "+3V3", "25": "NTC_SENSE", "26": "DRV_NFAULT", "27": "PWM_AL", "28": "PWM_BL",
       "29": "PWM_CL", "30": "PWM_AH", "31": "PWM_BH", "32": "PWM_CH", "33": "CAN_RX",
       "34": "CAN_TX", "35": "GND", "36": "+3V3", "37": "SWDIO", "38": "SWCLK", "39": NC,
       "40": "ENC1_B", "41": "ENC1_A", "42": "ENC1_Z", "43": "ENC1_A", "44": "ENC1_B",
       "45": "BOOT0", "46": "LED2", "47": "GND", "48": "+3V3"}
comp(M, "U", "pancake:STM32G474CBT6", "STM32G474CBT6", mcu, (MCU_X, MCU_Y),
     fp="Package_QFP:LQFP-48_7x7mm_P0.5mm")
for net in ("VBUS_SENSE", "ISENSE_A", "ISENSE_B", "ISENSE_C", "NTC_SENSE",
            "PWM_AH", "PWM_AL", "PWM_BH", "PWM_BL", "PWM_CH", "PWM_CL",
            "DRV_EN", "DRV_CAL", "DRV_NFAULT"):
    port(M, net, (220.98, None), "R",
         "input" if net.startswith(("ISENSE", "NTC", "VBUS", "DRV_N")) else "output")
block("BOOT0・LED")
R(M, "10k", "GND", "BOOT0", (165.1, "BOOT0"), 90)

block("パスコン (VDD×3, VDDA, VREF+)")
for i, (v, fp) in enumerate([("100nF", None), ("100nF", None), ("100nF", None),
                             ("4.7uF 16V", "C0603"), ("100nF", None), ("1uF 50V", "C0603"),
                             ("100nF", None)]):
    C(M, v, "+3V3", "GND", (226.06 + 12.7 * i, 30.48), fp=fp or "C0402")

block("クロック")
comp(M, "Y", "Device:Crystal_GND24", "16MHz", {"1": "OSC_IN", "3": "OSC_OUT", "2": "GND",
                                              "4": "GND"}, (160.02, my(62)), 270, "XTAL3225",
     "X322516MLB4SI", txt="right")
C(M, "10pF", "OSC_IN", "GND", (142.24, my(60) + 5.08), txt="left")
C(M, "10pF", "OSC_OUT", "GND", (167.64, my(64) + 5.08))

block("BOOT0・LED")
R(M, "1k", "LED2", "LED2_A", (165.1, "LED2"), 270)
comp(M, "D", "Device:LED", "LED", {"2": "LED2_A", "1": "GND"}, (152.4, "LED2"), 0, "LED0603",
     txt="above")
R(M, "1k", "LED1", "LED1_A", (165.1, "LED1"), 270)
comp(M, "D", "Device:LED", "LED", {"2": "LED1_A", "1": "GND"}, (152.4, "LED1"), 0, "LED0603",
     txt="above")

block("エンコーダ1 (ABZ または SSI: A=DO, B=CLK, Z=CSN)")
# A/B は TIM4(PB6/PB7) と SPI3(PB4 MISO / PB3 SCK) の両方へ配線し、ファームでどちらかを使う
e1 = ["ENC1_Z", "ENC1_B", "ENC1_A"]
E1_ROW = {"ENC1_A": 32, "ENC1_B": 35, "ENC1_Z": 38}
for i, s_ in enumerate(e1):
    R(M, "100", s_, s_ + "_C", (81.28, my(E1_ROW[s_])), 270)
# ENC1は3.3V固定なので、ESDのVBUSも+3V3（2026-11-29。+5Vだと、SWDだけの給電で信号の3.3Vが+5Vへ回り込む。クランプもPB4・PB6(FT_c)に合う）
comp(M, "U", "Power_Protection:USBLC6-4SC6", "SRV05-4",
     {"5": "+3V3", "2": "GND", "1": "ENC1_A_C", "3": "ENC1_B_C", "4": "ENC1_Z_C", "6": NC},
     (57.15, my(44)), 0, None, "SRV05-4-P-T7", txt="right")
comp(M, "J", "Connector_Generic:Conn_01x06", "エンコーダ1",
     {"1": "+3V3", "2": "GND", "3": "GND", "4": "ENC1_A_C", "5": "ENC1_B_C", "6": "ENC1_Z_C"},
     (30.48, my(35) - 5.08), 0, txt="left", mirror="y",
     fp="Connector_JST:JST_XA_B06B-XASK-1_1x06_P2.50mm_Vertical")

block("エンコーダ2 (ABZ、5V入力はSN74LVC1G17で3.3Vへ変換)")
e2 = ["ENC2_B", "ENC2_Z", "ENC2_A"]
E2_ROW = {"ENC2_A": 0, "ENC2_B": 9, "ENC2_Z": 18}
for i, s in enumerate(e2):
    R(M, "100", s + "_BUF", s + "_C", (76.2, my(E2_ROW[s])), 270)
comp(M, "U", "Power_Protection:USBLC6-4SC6", "SRV05-4",
     {"5": "+5V", "2": "GND", "1": "ENC2_B_C", "3": "ENC2_Z_C", "4": "ENC2_A_C", "6": NC},
     (57.15, my(18.5)), 0, None, "SRV05-4-P-T7", txt="right")
comp(M, "J", "Connector_Generic:Conn_01x06", "エンコーダ2",
     {"1": "+5V", "2": "GND", "3": "GND", "4": "ENC2_A_C", "5": "ENC2_B_C", "6": "ENC2_Z_C"},
     (30.48, my(9) - 5.08), 0, txt="left", mirror="y",
     fp="Connector_JST:JST_XA_B06B-XASK-1_1x06_P2.50mm_Vertical")

block("SWD (ST-Link V2互換品、5Vで給電も受ける)")
comp(M, "J", "Connector_Generic:Conn_01x05", "SWD",
     {"1": "SWD_5V", "2": "SWDIO", "3": "SWCLK", "4": "NRST", "5": "GND"}, (99.06, my(44)), 0,
     "Connector_JST:JST_PH_B5B-PH-K_1x05_P2.00mm_Vertical", "B5B-PH-K-S", txt="left", mirror="y")
port(M, "SWD_5V", (111.76, None), "R", "output")
C(M, "100nF", "NRST", "GND", (124.46, my(45) + 5.08))
comp(M, "SW", "Switch:SW_Push", "RESET", {"1": "NRST", "2": "GND"}, (114.3, my(45) + 6.35), 270,
     "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", "TS-1187A-B-A-B")

block("絶縁CAN: トランシーバ・保護・スプリット終端・RJ45×2の数珠つなぎ (U6の右側はGND_ISOの島)")
U6_X = 261.62
U6_Y = my(22) - ic_row(U6_LEFT, U6_RIGHT, 0, 0)
comp(M, "U", "pancake:TPT71044", "TPT71044-SOAR",
     {"3": "CAN_RX", "2": "CAN_TX", "1": "+3V3", "4": "GND",
      "7": "CANH", "6": "CANL", "8": "VISO", "5": "GND_ISO"}, (U6_X, U6_Y), fp="SOIC8W")
# 2026-11-29 C38（+5Vの10µF、CA-IS2062AのVDDP用）はISO1044で+5Vを使わなくなったので欠番。C39は+5V→VCC1(+3V3)の100nF
_counts["C"] += 1
C(M, "100nF", "+3V3", "GND", (246.38, my(44)))
C(M, "1uF 50V", "+3V3", "GND", (259.08, my(44)), fp="C0603")
# CAN側: C41・C42はL78M05の出力（VCC2）、C43はL78M05の入力（バスの12V、50V品）
C(M, "10uF 25V", "VISO", "GND_ISO", (289.56, my(25) + 6.35), fp="C0805")
C(M, "100nF", "VISO", "GND_ISO", (299.72, my(25) + 6.35))
C(M, "1uF 50V", "CAN_12V", "GND_ISO", (309.88, my(25) + 6.35), fp="C0603")
flag(M, "GND_ISO", (287.02, my(40)))

block("絶縁CAN: トランシーバ・保護・スプリット終端・RJ45×2の数珠つなぎ (U6の右側はGND_ISOの島)")
CAN_Y = my(22)
comp(M, "D", "Power_Protection:NUP2105L", "ESDCAN24-2BLY",
     {"1": "CANH", "2": "CANL", "3": "GND_ISO"}, (345.44, CAN_Y + 8.89), 0, "SOT23", txt="left")
# 2026-11-29 はんだジャンパ→2.54mmピンヘッダ＋ジャンパピン（手はんだ、JLCのBOM・CPLには入れない）
comp(M, "JP", "Jumper:Jumper_2_Open", "終端ON", {"1": "CANH", "2": "CANH_T"},
     (360.68, CAN_Y + 6.35), 270, "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
comp(M, "JP", "Jumper:Jumper_2_Open", "終端ON", {"1": "CANL_T", "2": "CANL"},
     (360.68, CAN_Y + 39.37), 270, "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")
# 60Ω = 120Ω×2並列 (60.4ΩはJLCのBasicに無い)
for x in (360.68, 370.84):
    R(M, "120", "CANH_T", "CAN_SPLIT", (x, CAN_Y + 17.78))
    R(M, "120", "CAN_SPLIT", "CANL_T", (x, CAN_Y + 27.94))
C(M, "4.7nF", "CAN_SPLIT", "GND_ISO", (382.27, CAN_Y + 22.86), 90)
# ピン配置は桔梗の雛形に合わせる: 1-2 CAN1、3-6 CAN2、4-5 12V(素通し)、7-8 GND。
# 7-8 GNDと素通しの12Vは絶縁側だけで完結させる (基板のGNDとつながない)。
# 2.54mmピンヘッダ（3ピン）。ジャンパピンを1-2に挿すとCAN1、2-3でCAN2（2026-11-29 はんだジャンパから変更）
# 2つのRJ45は向かい合わせにして同じピンどうしを横線でつなぐ。JP3は束の上、JP4は束の下
for k, w in enumerate("HL"):
    comp(M, "JP", "Jumper:Jumper_3_Open", "CAN1/CAN2",
         {"1": "CAN1" + w, "2": "CAN" + w, "3": "CAN2" + w},
         (377.19, CAN_Y + 48.26) if w == "H" else (375.92, CAN_Y + 86.36), 180 if w == "H" else 0,
         "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
         txt="right" if w == "H" else "below")
for i in range(2):
    comp(M, "J", "Connector:RJ45", "RJ45", {"1": "CAN1H", "2": "CAN1L", "3": "CAN2H",
                                            "6": "CAN2L", "4": "CAN_12V", "5": "CAN_12V",
                                            "7": "GND_ISO", "8": "GND_ISO"},
         (398.78 if i == 0 else 348.0, CAN_Y + 66.04), 180 if i == 0 else 0,
         "pancake:RJ45_7810-8P8C", "7810-8P8C", txt="above", mirror=(i == 1),
         vlabel=True)

# ======== 測定用・調整用の追加 (既存の部品番号をずらさないよう最後に置く)


def nettie(page, a, b, at, rot=0):
    comp(page, "NT", "Device:NetTie_2", "NetTie", {"1": a, "2": b}, at, rot,
         "NetTie:NetTie-2_SMD_Pad0.5mm", in_bom=False, txt="above")


def tp(page, name, net, at):
    comp(page, "TP", "Connector:TestPoint", name, {"1": net}, at, 0,
         "TestPoint:TestPoint_Pad_D1.0mm", in_bom=False, txt="above")


for k, ph in enumerate("ABC"):
    block("%s相 ハーフブリッジ" % ph)
    ox, oy = ph_org(k)
    # 検出線はシャントのパッドから引く (ネットタイはシャントの直近に置く)
    nettie(B, "SP_" + ph, "SHUNT_" + ph, (ox + 20.32, oy + 30.48))
    nettie(B, "SN_" + ph, "GND~" + ph, (ox + 20.32, oy + 40.64))
    # 上FETドレイン〜下FETソース (シャントを通らない経路)。表面に実装。JLCの基本部品の 1µF 50V X7R 1206（C1848）。
    # 耐圧は他と同じく50V（TVSのクランプ48.4V）。容量はほぼ効かず、25V時の実効0.3µFでも-1.3V（sim/run_c45C.py）
    # PGND基準に直したシミュ(2026-11-26)でSPxが無いと-3.3V(寄生2倍で-6.3V)。配線の誘導分3nHで-1.6V(-2.0V)、5nHで-2.1V(-2.9V)。
    # 絶対最大は200nsで-3V。FETの真下(裏面)なら1nHで-0.6Vだが、裏面に部品を置かない方針で表面の左横へ
    # 2026-11-26 高側・低側を横に並べる配置で、2つのFETの間（上）に置くため0805に
    # 2026-11-29 TVSクランプ(48.4V)に余裕を持たせるため100V品へ（YAGEO Extended C5370002）
    comp(B, "C", "Device:C", "1uF 100V", {"1": "VBUS~" + ph, "2": "SHUNT_" + ph},
         (ox + 66.04, oy + 25.4), 0, "C0805")
    tp(B, "GH" + ph, "GATE_%sH_FET" % ph, (ox + 20.32, oy - 2.54))   # 2026-12-02 ゲート抵抗のFET側（テストポイントはFETのそばにある）
    tp(B, "GL" + ph, "GATE_%sL_FET" % ph, (ox + 20.32, oy + 17.78))
    tp(B, "SH" + ph, "PHASE_" + ph, (ox + 96.52, oy + 7.62))
block("ゲートドライバ・5V降圧 (DRV8323RH)")
nettie(B, "VDRAIN", "VBUS", (137.16, ry(5)))
for k, ph in enumerate("ABC"):
    tp(B, "SO" + ph, "SO" + ph, (86.36, ry(13 + 7 * k) - 2.54))
tp(B, "VCP", "VCP", (157.48, ry(0) - 2.54))
tp(B, "DVDD", "DVDD", (76.2, ry(50) - 2.54))
tp(B, "nFAULT", "DRV_NFAULT", (71.12, ry(0) - 2.54))
block("テストポイント (電源)")
for k, net in enumerate(("VBUS", "+5V", "+3V3", "GND", "GND")):
    tp(P, net, net, (262 + 16 * k, 125))
# エンコーダ電源は固定（2026-11-29 JP5・JP6をやめた）: ENC1=3.3V（MT6701。PB4・PB6はFT_cで5Vに耐えない）、ENC2=5V（バッファ経由）
block("エンコーダ2 (ABZ、5V入力はSN74LVC1G17で3.3Vへ変換)")
# 3個を斜めにずらして置き、ほかの信号の線が電源記号に重ならないようにする
E2_BUF_X = {"ENC2_A": 152.4, "ENC2_B": 124.46, "ENC2_Z": 96.52}
for i, s in enumerate(e2):
    comp(M, "U", "74xGxx:74LVC1G17", "SN74LVC1G17",
         {"1": NC, "2": s + "_BUF", "3": "GND", "4": s, "5": "+3V3"},
         (E2_BUF_X[s], my(E2_ROW[s])), 0, "SOT23-5", "SN74LVC1G17DBVR(UMW)")
C(M, "100nF", "+3V3", "GND", (124.46, 30.48))
# エンコーダ端子のVCCのすぐ横に置く1µF（ケーブルから入るノイズ・ESD対策。2026-11-26）。番号がずれないよう最後に足す
block("エンコーダ1 (ABZ または SSI: A=DO, B=CLK, Z=CSN)")
C(M, "1uF 50V", "+3V3", "GND", (20.32, my(43)), fp="C0603")
block("エンコーダ2 (ABZ、5V入力はSN74LVC1G17で3.3Vへ変換)")
C(M, "1uF 50V", "+5V", "GND", (43.18, my(1)), fp="C0603")

# ---- 2026-11-26 各FETのRCスナバと相ごとのNTC（40kHz駆動を想定）。部品番号がずれないよう最後に足す
# 2026-11-29 耐圧100V化と40kHz高温時の電力余裕のため 2.2Ω(1206, C2907376) + 2.2nF(100V X7R 0603, C113804) へ変更（損失 0.119→0.056W/個）
for k, ph in enumerate("ABC"):
    block("%s相 ハーフブリッジ" % ph)
    ox, oy = ph_org(k)
    sx = ox + 86.36
    R(B, "2.2", "VBUS~" + ph, "SNUB_%sH" % ph, (sx, oy - 3.81), fp="R1206")
    C(B, "2.2nF 100V", "SNUB_%sH" % ph, "PHASE_" + ph, (sx, oy + 5.08), fp="C0603")
    R(B, "2.2", "PHASE_" + ph, "SNUB_%sL" % ph, (sx, oy + 16.51), fp="R1206")
    C(B, "2.2nF 100V", "SNUB_%sL" % ph, "SHUNT_" + ph, (sx, oy + 25.4), fp="C0603")
# 温度: 相ごとに1個（高側と低側のFETの間に置く想定）。空きのADCは PA2(ADC1_IN3)・PA3(ADC1_IN4) の2本だけなので、
# FET6個それぞれには付けられない。TH1（既存、PB11=NTC_SENSE）はC相、TH2はA相(PA2)、TH3はB相(PA3)。
# 各ADC入力に100nF（FETの近くでスイッチングのノイズを拾うため。5kΩと100nFで0.5ms）
block("FET温度 (TH2=A相 PA2、TH3=B相 PA3、TH1=C相 PB11)")
C(B, "100nF", "NTC_SENSE", "GND", (NTC_X + 12.7, ph_org(2)[1] + 16.51))
for k, ph in enumerate("AB"):
    y = ph_org(k)[1]
    R(B, "10k", "+3V3", "NTC_" + ph, (NTC_X, y + 3.81))
    comp(B, "TH", "Device:Thermistor_NTC", "10k NTC", {"1": "NTC_" + ph, "2": "GND"},
         (NTC_X, y + 16.51), 0, "R0603", "NCP18XH103F03RB")
    C(B, "100nF", "NTC_" + ph, "GND", (NTC_X + 12.7, y + 16.51))
    port(B, "NTC_" + ph, (NTC_X + 22.86, y + 10.16), "R", "output")
    port(M, "NTC_" + ph, (220.98, None), "R", "input")

# ---- 2026-11-28 C45〜C47に並列の1µF（2026-11-29 100V品 C5370002 へ変更）。高周波のループ（C→高側→低側→SP）のコンデンサの誘導分を下げる。
# 置き場所はC45〜C47のすぐ上（2mm遠い）。部品番号がずれないよう最後に足す（C60=A、C61=B、C62=C）
for k, ph in enumerate("ABC"):
    block("%s相 ハーフブリッジ" % ph)
    ox, oy = ph_org(k)
    C(B, "1uF 100V", "VBUS~" + ph, "SHUNT_" + ph, (ox + 76.2, oy + 25.4), fp="C0805")

# ---- 2026-11-28 降圧のnSHDN（48番）を100kΩでVIN(VBUS)へ。浮かせても内部の約4µAで動くが、パワー段の雑音で
# 1.25Vを下回ると降圧（5V→3.3V→MCU）が止まる余地があるため。nSHDNはVINまで加えてよい（データシート8.3.5.4は100kΩ以上を推奨）。
# 低電圧で止めるのはファームで行うので分圧にはしない。部品番号がずれないよう最後に足す（R39）
block("ゲートドライバ・5V降圧 (DRV8323RH)")
R(B, "100k", "VBUS", "BUCK_EN", (76.2, ry(69) - 5.08))

# ---- 2026-11-29 低側ゲートGLxの負の振れのクランプ。GLx（カソード）–PGND（アノード）にショットキー。DRVのGLxのピンのすぐそばに置く。
# GLxの絶対最大は200nsで−1.5V。DRVにGLxの負側のクランプの規定は無い。シミュ（sim/run_glclamp.py、50A・IDRIVE 75kΩ）で
# 無しだと−5.0V（寄生2倍で−6.1V）、RB160M-30で−0.5〜−0.8V。moteus c1（DRV8323S）もGLx–GNDPWRにBAT41KFILM。
# RB160M-30（JLC Preferred C7502715は宏嘉诚（R+O）製。30V 1A、0.55V max@1A、IR 40µA max@30V。2026-12-01 ROHMと書いていたのを訂正）はBAT41（−1.4V）より効き、1N5819WS（Basic）よりリークが1桁小さい。
# 部品番号がずれないよう最後に足す（D7=A、D8=B、D9=C）
for k, ph in enumerate("ABC"):
    block("%s相 ハーフブリッジ" % ph)
    ox, oy = ph_org(k)
    comp(B, "D", "Device:D_Schottky", "RB160M-30", {"1": "GATE_%sL" % ph, "2": "GND"},
         (ox + 10.16, oy + 17.78), 90, "Diode_SMD:D_SOD-123", "RB160M-30", txt="left")

# ---- 2026-11-29 電源の逆接保護。GND側（XT60の−と基板のGNDの間）にNチャネルFET。ドレイン＝XT60の−（BATT-）、ソース＝基板のGND。
# 正しく挿すと内蔵ダイオードでまず通り、ゲートがVBUSから100kΩで上がってチャネルが通る（回生の逆向きの電流もチャネルを通る）。
# 逆に挿すとドレインが＋、内蔵ダイオードは逆向き、ゲートはソースより下なので切れたまま。ゲートは12Vのツェナーで抑える（VGSの絶対最大±20V、
# VBUSはTVSのクランプで48.4Vまで上がる）。負側はツェナーの順方向で約−0.7Vに抑える。FETは相と同じ品番（取付費が増えない）。
# 流れるのは電池の電流（相電流×デューティ）なので、相のFETより発熱は小さい。部品番号がずれないよう最後に足す（Q7・R40・D10）
block("電源入力・保護")
comp(P, "Q", "Transistor_FET:NTMFS016N06CT1G", "NTMFS5C628NLT1G",
     {"5": "BATT-", "1": "GND", "2": "GND", "3": "GND", "4": "RP_GATE"}, (60.96, 111.76), txt="right")
R(P, "100k", "VBUS", "RP_GATE", (40.64, 104.14))
comp(P, "D", "Device:D_Zener", "BZT52C12", {"1": "RP_GATE", "2": "GND"}, (48.26, 119.38), 270,
     "Diode_SMD:D_SOD-123", "BZT52C12", txt="left")

# ---- 2026-11-29 CAN側の5V: バスの12V（RJ45の4-5番）→ L78M05ABDT-TR（ST、DPAK、JLCのBasic C58069、入力35Vまで）→ ISO1044のVCC2。
# 損失は送信中（ドミナント、VCC2最大70mA）で(12-5)×0.07=0.49W、待機（9mA以下）で0.06W＋自己消費6mA×12V。DPAKのタブ（GND_ISO）を島のベタで放熱する
# （SOT-89の78L05は許容損失350mWで足りない）。12Vはバス側（マザボ）が流す前提。部品番号がずれないよう最後に足す（U10）
block("絶縁CAN: トランシーバ・保護・スプリット終端・RJ45×2の数珠つなぎ (U6の右側はGND_ISOの島)")
comp(M, "U", "Regulator_Linear:L7805", "L78M05ABDT-TR", {"1": "CAN_12V", "2": "GND_ISO", "3": "VISO"},
     (312.42, 144.78), 0, "Package_TO_SOT_SMD:TO-252-2", "L78M05ABDT-TR")
# バスの12Vはケーブルから来る（基板の中に電源の出力ピンが無い）ので、ERCのためにPWR_FLAGを付ける
comp(M, "#FLG", "power:PWR_FLAG", "PWR_FLAG", {"1": "CAN_12V"}, (297.18, 139.7), in_bom=False, txt="left")

# ---- 2026-12-01 エンコーダ2のバッファの入力（2番ピン）を10kΩで+5Vへ（査読r1130の#7）。端子を抜くと入力が浮き、雑音でTIM3が数えるため。
# ポート1はマイコンに直接入るので内蔵プルアップで足りる。UMWのSN74LVC1G17は電源によらず入力5.5Vまで。部品番号がずれないよう最後に足す（R41=A、R42=B、R43=Z）
block("エンコーダ2 (ABZ、5V入力はSN74LVC1G17で3.3Vへ変換)")
for s_ in ("ENC2_A", "ENC2_B", "ENC2_Z"):
    R(M, "10k", "+5V", s_ + "_BUF", (E2_BUF_X[s_] - 15.24, my(E2_ROW[s_]) - 5.08))

# ---- 2026-12-02 ゲートの直列抵抗（上下6本、0603、4.7Ω、UNI-ROYAL 0603WAF470KT5E、JLCのBasic C23164）。
# ゲートの線（30〜43nH）の共振を抑える。DRV8323は電流源（IDRIVE 60/120mA）なので4.7Ωでの電圧降下は0.56Vで、スイッチングはほぼ遅くならない。
# sim/loopL/rgate_sweep.py（ドライバ内部のGH−SHダイオード入り、FETのソース1.0nH）: 40Aで0Ω→4.7Ω SHx −9.46→−7.58V、GHx−SHx −1.76→−1.47V、
# オフ側のゲートの浮き（125℃、Vth約0.7V）低側1.20→0.25V・高側0.96→0.12V、1周期の損失+1.1%。25Aでも浮きは低側1.08→0.24V。
# DRVのピン側にGLxのクランプ（D7〜D9）、FET側にテストポイント。
# 部品番号がずれないよう最後に足す（R44=AH、R45=AL、R46=BH、R47=BL、R48=CH、R49=CL）
for k, ph in enumerate("ABC"):
    block("%s相 ハーフブリッジ" % ph)
    ox, oy = ph_org(k)
    R(B, "4.7", "GATE_%sH" % ph, "GATE_%sH_FET" % ph, (ox + 38.1 - 11.43, oy), rot=90, fp="R0603")
    R(B, "4.7", "GATE_%sL" % ph, "GATE_%sL_FET" % ph, (ox + 38.1 - 11.43, oy + 20.32), rot=90, fp="R0603")

SHEETS = [("power", "電源"), ("bridge", "パワー段"), ("ctrl", "制御 (MCU・CAN・エンコーダ)")]
PAPER = {"power": ("A3", 420, 297), "bridge": ("A3", 420, 297), "ctrl": ("A3", 420, 297)}

# ---------------------------------------------------------------- geometry helpers


def snap(v):
    # 1.27mmの倍数で指定された座標はそのまま使う（2本足の部品の足を2.54mmの行に合わせるため）
    if abs(v / G - round(v / G)) < 1e-6:
        return round(v / G) * G
    return round(v / GRID) * GRID


def cell(x, y):
    return (round(x / G), round(y / G))


def outward(angle):
    a = math.radians(angle + 180)
    return round(math.cos(a)), -round(math.sin(a))


def xform(px, py, rot):
    r = math.radians(rot)
    rx = px * math.cos(r) - py * math.sin(r)
    ry = px * math.sin(r) + py * math.cos(r)
    return round(rx, 4), round(-ry, 4)


def place_pins(pins, rot):
    out = []
    for num, name, typ, px, py, ang in pins:
        sx, sy = xform(px, py, rot)
        out.append((num, name, typ, sx, sy, (ang + rot) % 360))
    return out


def text_w(s, size=1.27):
    return sum(size * (1.0 if ord(ch) > 0x2000 else 0.75) for ch in str(s))


# ---------------------------------------------------------------- router
class Router:
    BEND, CROSS, NEAR = 20, 8, 2

    def __init__(self, w, h):
        self.W, self.H = int(w / G), int(h / G)
        self.hard = set()
        self.soft = {}
        self.pins = {}        # cell -> (net, outward(dx,dy))
        self.occ = {}         # cell -> {net: set('H','V')}
        self.edges = {}       # net -> set of (cellA, cellB)

    def block_rect(self, x1, y1, x2, y2, soft=None):
        c1, c2 = cell(min(x1, x2), min(y1, y2)), cell(max(x1, x2), max(y1, y2))
        for i in range(c1[0], c2[0] + 1):
            for j in range(c1[1], c2[1] + 1):
                if soft is None:
                    self.hard.add((i, j))
                else:
                    self.soft[(i, j)] = max(self.soft.get((i, j), 0), soft)

    def add_pin(self, net, x, y, d):
        c = cell(x, y)
        self.pins[c] = (net, d)
        self.hard.discard(c)
        self.hard.discard((c[0] + d[0], c[1] + d[1]))

    def _ok(self, net, c, d, targets, untreed):
        i, j = c
        if not (2 <= i < self.W - 2 and 2 <= j < self.H - 2):
            return None
        others = {n: v for n, v in self.occ.get(c, {}).items() if n != net}
        if c in targets:
            if others:
                return None
            pd = self.pins.get(c)
            if pd and (d[0], d[1]) == pd[1]:
                return None
            return "end"
        if c in self.pins or c in self.hard or c in untreed:
            return None
        if others:
            perp = "V" if d[1] == 0 else "H"
            if len(others) == 1 and list(others.values())[0] == {perp}:
                return "cross"
            return None
        return "free"

    def route(self, net, src, sdir, targets, untreed):
        tx0 = min(t[0] for t in targets)
        tx1 = max(t[0] for t in targets)
        ty0 = min(t[1] for t in targets)
        ty1 = max(t[1] for t in targets)

        def h(c):
            return max(tx0 - c[0], 0, c[0] - tx1) + max(ty0 - c[1], 0, c[1] - ty1)

        first_c = (src[0] + sdir[0], src[1] + sdir[1])
        kind = self._ok(net, first_c, sdir, targets, untreed)
        if kind is None:
            return None
        start = (first_c, sdir)
        prev = {start: None}
        g = {start: 1}
        heap = [(1 + h(first_c), 1, first_c, sdir, kind)]
        while heap:
            f, gc, c, d, kind = heapq.heappop(heap)
            if g.get((c, d), 1e9) < gc:
                continue
            if kind == "end":
                path = []
                st = (c, d)
                while st:
                    path.append(st[0])
                    st = prev[st]
                path.append(src)
                return path[::-1]
            dirs = [d] if kind == "cross" else [(1, 0), (-1, 0), (0, 1), (0, -1)]
            for nd in dirs:
                if nd == (-d[0], -d[1]):
                    continue
                n = (c[0] + nd[0], c[1] + nd[1])
                k2 = self._ok(net, n, nd, targets, untreed)
                if k2 is None:
                    continue
                cost = 1 + self.soft.get(n, 0)
                if nd != d:
                    cost += self.BEND
                if k2 == "cross":
                    cost += self.CROSS
                for side in ((nd[1], nd[0]), (-nd[1], -nd[0])):
                    o = self.occ.get((n[0] + side[0], n[1] + side[1]))
                    if o and any(k != net for k in o):
                        cost += self.NEAR
                ng = gc + cost
                if ng < g.get((n, nd), 1e9):
                    g[(n, nd)] = ng
                    prev[(n, nd)] = (c, d)
                    heapq.heappush(heap, (ng + h(n), ng, n, nd, k2))
        return None

    def commit(self, net, path):
        es = self.edges.setdefault(net, set())
        for a, b in zip(path, path[1:]):
            dd = "H" if a[1] == b[1] else "V"
            for c in (a, b):
                self.occ.setdefault(c, {}).setdefault(net, set()).add(dd)
            es.add((min(a, b), max(a, b)))

    def route_net(self, net, terms):
        """terms: [(cell, outward)]. Returns False on failure."""
        terms = sorted(terms, key=lambda t: (t[0][0], t[0][1]))
        tree = {terms[0][0]}
        rest = terms[1:]
        while rest:
            rest.sort(key=lambda t: min(abs(t[0][0] - c[0]) + abs(t[0][1] - c[1]) for c in tree))
            t = rest.pop(0)
            untreed = {r[0] for r in rest}
            path = self.route(net, t[0], t[1], tree, untreed)
            if path is None:
                return False
            self.commit(net, path)
            tree.update(path)
        return True

    def wires(self, net):
        es = self.edges.get(net, set())
        adj = {}
        for a, b in es:
            adj.setdefault(a, []).append(b)
            adj.setdefault(b, []).append(a)

        def is_node(c):
            nb = adj[c]
            if len(nb) != 2:
                return True
            return (nb[0][0] - c[0], nb[0][1] - c[1]) != (c[0] - nb[1][0], c[1] - nb[1][1])
        segs, seen = [], set()
        for a in adj:
            if not is_node(a):
                continue
            for b in adj[a]:
                if (a, b) in seen:
                    continue
                d = (b[0] - a[0], b[1] - a[1])
                cur, nxt = a, b
                seen.update({(cur, nxt), (nxt, cur)})
                while not is_node(nxt):
                    cur, nxt = nxt, (nxt[0] + d[0], nxt[1] + d[1])
                    seen.update({(cur, nxt), (nxt, cur)})
                segs.append((a, nxt))
        juncs = [c for c in adj if len(adj[c]) >= 3]
        return segs, juncs


# ---------------------------------------------------------------- emitters


def text_item(txt, x, y, size=1.8):
    return [Sym("text"), txt, [Sym("exclude_from_sim"), Sym("no")], [Sym("at"), x, y, 0],
            [Sym("effects"), [Sym("font"), [Sym("size"), size, size], [Sym("bold"), Sym("yes")]],
             [Sym("justify"), Sym("left"), Sym("bottom")]],
            [Sym("uuid"), uid()]]


def rect_item(x1, y1, x2, y2):
    return [Sym("rectangle"), [Sym("start"), x1, y1], [Sym("end"), x2, y2],
            [Sym("stroke"), [Sym("width"), 0.2], [Sym("type"), Sym("dash")],
             [Sym("color"), 132, 132, 132, 1]],
            [Sym("fill"), [Sym("type"), Sym("none")]], [Sym("uuid"), uid()]]


def wire_item(x1, y1, x2, y2):
    return [Sym("wire"), [Sym("pts"), [Sym("xy"), x1, y1], [Sym("xy"), x2, y2]],
            [Sym("stroke"), [Sym("width"), 0], [Sym("type"), Sym("default")]],
            [Sym("uuid"), uid()]]


def junction_item(x, y):
    return [Sym("junction"), [Sym("at"), x, y], [Sym("diameter"), 0],
            [Sym("color"), 0, 0, 0, 0], [Sym("uuid"), uid()]]


def sym_instance(lib_id, ref, value, x, y, rot, path, in_bom=True, hide=False, extra=()):
    s = [Sym("symbol"), [Sym("lib_id"), lib_id], [Sym("at"), x, y, rot], [Sym("unit"), 1],
         [Sym("exclude_from_sim"), Sym("no")], [Sym("in_bom"), Sym("yes" if in_bom else "no")],
         [Sym("on_board"), Sym("yes")], [Sym("dnp"), Sym("no")], [Sym("uuid"), uid()]]
    s.extend(extra)
    return s


class Sheet:
    def __init__(self, page, path):
        self.page = page
        self.path = path
        self.items = []
        self.libs = {}
        _, w, h = PAPER[page]
        self.rt = Router(w, h)
        self.terms = {}          # net -> [(cell, outward)]
        self.bbox = {}           # block -> [x1,y1,x2,y2]
        self.nmem = {}           # block -> number of parts

    def grow(self, blk, x1, y1, x2, y2):
        b = self.bbox.setdefault(blk, [x1, y1, x2, y2])
        b[0], b[1] = min(b[0], x1), min(b[1], y1)
        b[2], b[3] = max(b[2], x2), max(b[3], y2)

    def power(self, net, x, y, dx, dy, blk, vlabel=False):
        """Power symbol whose connection point is (x, y), body pointing (dx, dy)."""
        plib = POWER_NETS[net]
        self.libs.setdefault(plib, libsym(plib))
        if net.startswith("GND"):
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[(dx, dy)]
        else:
            rot = {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[(dx, dy)]
        _counts["#PWR"] = _counts.get("#PWR", 0) + 1
        pref = "#PWR%03d" % _counts["#PWR"]
        vx, vy = x + dx * 5.5, y + dy * 4.5
        if dy:
            vx = x
        elif net == "GND_ISO" and not vlabel:      # 横向きの長い名前は水平に書き、隣の部品に重ねない
            vx = x + dx * (4 + text_w(net) / 2)
        self.items.append(
            [Sym("symbol"), [Sym("lib_id"), plib], [Sym("at"), x, y, rot],
             [Sym("unit"), 1], [Sym("exclude_from_sim"), Sym("no")],
             [Sym("in_bom"), Sym("no")], [Sym("on_board"), Sym("yes")],
             [Sym("dnp"), Sym("no")], [Sym("uuid"), uid()],
             _prop("Reference", pref, x, y, True),
             _prop("Value", net, vx, vy, net == "GND"),
             _prop("Footprint", "", x, y, True),
             _prop("Datasheet", "", x, y, True),
             [Sym("pin"), "1", [Sym("uuid"), uid()]],
             [Sym("instances"), [Sym("project"), PROJECT,
                                 [Sym("path"), self.path, [Sym("reference"), pref],
                                  [Sym("unit"), 1]]]]])
        if net == "GND_ISO" and dx and not vlabel:
            self.items[-1][10][3][3] = 90
        # keep-out: symbol body + value text
        ex, ey = x + dx * 4, y + dy * 4
        self.rt.block_rect(min(x, ex) - 1.3, min(y, ey) - 1.3, max(x, ex) + 1.3, max(y, ey) + 1.3)
        if net != "GND":
            tw = text_w(net)
            if dy:
                self.rt.block_rect(x - tw / 2, vy - 1, x + tw / 2, vy + 1)
            else:
                self.rt.block_rect(vx - tw / 2, vy - 1, vx + tw / 2, vy + 1)
        self.grow(blk, min(x, ex) - 2, min(y, ey) - 2, max(x, ex) + 2, max(y, ey) + 2)

    def add_comp(self, c):
        sym = self.libs.setdefault(c["lib"], libsym(c["lib"]))
        raw = pins_of(sym)
        missing = set(c["nets"]) - {p[0] for p in raw}
        assert not missing, (c["ref"], missing)
        rot = c["rot"]
        pins = place_pins(raw, rot)
        if c["lib"] == "power:PWR_FLAG":         # wire attaches from below the flag
            pins = [(n, nm, t, x, y, 90) for n, nm, t, x, y, a in pins]
        if c["mirror"] == "y":   # (mirror y): flip horizontally; only used with rot 0
            assert rot == 0
            pins = [(n, nm, t, -x, y, (540 - a) % 360) for n, nm, t, x, y, a in pins]
        elif c["mirror"]:        # (mirror x): flip vertically; only used with rot 0
            assert rot == 0
            pins = [(n, nm, t, x, -y, (360 - a) % 360) for n, nm, t, x, y, a in pins]
        X = snap(c["at"][0])
        if isinstance(c["at"][1], str):
            Y = self.terms[c["at"][1]][0][0][1] * G
        else:
            Y = snap(c["at"][1])
        blk = c["block"]

        # body keep-out
        pts = [xform(px, py, rot) for px, py in graphics_pts(sym)]
        if c["mirror"] == "y":
            pts = [(-x, y) for x, y in pts]
        elif c["mirror"]:
            pts = [(x, -y) for x, y in pts]
        pts += [(p[3], p[4]) for p in pins]
        bx1 = X + min(p[0] for p in pts) - 0.6
        bx2 = X + max(p[0] for p in pts) + 0.6
        by1 = Y + min(p[1] for p in pts) - 0.6
        by2 = Y + max(p[1] for p in pts) + 0.6
        self.rt.block_rect(bx1, by1, bx2, by2)
        self.grow(blk, bx1 - 1, by1 - 1, bx2 + 1, by2 + 1)
        self.nmem[blk] = self.nmem.get(blk, 0) + 1

        # reference / value text
        refv, valv = c["ref"], c["value"]
        tw = max(text_w(refv), text_w(valv))
        bl, bt = X + min(p[0] for p in pts), Y + min(p[1] for p in pts)
        br, bb = X + max(p[0] for p in pts), Y + max(p[1] for p in pts)
        vertical2 = len(pins) == 2 and all(abs(p[3]) < 0.01 for p in pins)
        horizontal2 = len(pins) == 2 and not vertical2
        mode = c["txt"] or ("right" if vertical2 else "above" if horizontal2 else "ic")
        if mode == "right":
            x0 = (X + 2.54) if vertical2 else br + 1.5
            rx, ry, vx, vy, just = x0, Y - 1.27, x0, Y + 1.27, "left"
            box = (x0, Y - 2.4, x0 + tw, Y + 2.4)
        elif mode == "left":
            x0 = bl - 1.5
            rx, ry, vx, vy, just = x0, Y - 1.27, x0, Y + 1.27, "right"
            box = (x0 - tw, Y - 2.4, x0, Y + 2.4)
        elif mode in ("above", "below"):
            ty = (min(bt, Y - 1.27) - 1.3) if mode == "above" else (max(bb, Y + 1.27) + 1.3)
            rx, ry, vx, vy, just = X - 0.6, ty, X + 0.6, ty, None
            box = (X - text_w(refv) - 1, ty - 0.9, X + text_w(valv) + 1, ty + 0.9)
        else:
            rx, ry, vx, vy, just = bx2 - 0.6, by1 - 3.8, bx2 - 0.6, by1 - 1.4, "right"
            box = (rx - tw, ry - 1, rx, vy + 0.8)
        self.rt.block_rect(*box, soft=25)
        self.grow(blk, *box)

        def tp(name, val, x, y):
            pr = _prop(name, val, x, y)
            # KiCad keeps fields horizontal/vertical only; under 90/180 rotation it
            # mirrors the justification, so pre-mirror it.
            pr[3][3] = {0: 0, 90: 270, 180: 0, 270: 90}[rot]
            j = just
            if mode in ("above", "below"):
                j = "right" if name == "Reference" else "left"
            if j and (rot == 180) != (c["mirror"] == "y"):
                j = {"left": "right", "right": "left"}[j]
            if j:
                pr[4].append([Sym("justify"), Sym(j)])
            return pr

        s = [Sym("symbol"), [Sym("lib_id"), c["lib"]], [Sym("at"), X, Y, rot]]
        if c["mirror"]:
            s.append([Sym("mirror"), Sym("y" if c["mirror"] == "y" else "x")])
        s += [[Sym("unit"), 1],
             [Sym("exclude_from_sim"), Sym("no")],
             [Sym("in_bom"), Sym("yes" if c["in_bom"] else "no")],
             [Sym("on_board"), Sym("yes")], [Sym("dnp"), Sym("yes" if c["dnp"] else "no")],
             [Sym("uuid"), OLD["sym"].get((self.page, refv)) or uid()],
             tp("Reference", refv, rx, ry), tp("Value", valv, vx, vy)]
        fpv = c["fp"]
        if fpv is None:
            fpv = next((p[2] for p in find(sym, "property") if p[1] == "Footprint"), "")
        s.append(_prop("Footprint", fpv, X, Y, True))
        s.append(_prop("Datasheet", "~", X, Y, True))
        if c["mpn"]:
            s.append(_prop("MPN", c["mpn"], X, Y, True))
        lcsc = LCSC.get((c["value"], (c["fp"] or "").split(":")[-1].removesuffix("Metric")),
                        LCSC.get((c["mpn"], None), LCSC.get((c["value"], None))))
        if lcsc and c["in_bom"]:
            s.append(_prop("LCSC", lcsc, X, Y, True))
        for p in pins:
            s.append([Sym("pin"), p[0], [Sym("uuid"), uid()]])
        s.append([Sym("instances"), [Sym("project"), PROJECT,
                                     [Sym("path"), self.path, [Sym("reference"), c["ref"]],
                                      [Sym("unit"), 1]]]])
        self.items.append(s)

        # pins: signal -> router terminal, power -> stub + symbol, NC -> marker
        ends, sigs, done = [], [], set()
        for p in pins:
            px, py = X + p[3], Y + p[4]
            key = cell(px, py)
            net = c["nets"].get(p[0], "__unset__")
            if key in done:
                continue
            done.add(key)
            if net in ("__unset__", None):
                if p[2] != "no_connect":
                    self.items.append([Sym("no_connect"), [Sym("at"), px, py],
                                       [Sym("uuid"), uid()]])
                continue
            d = outward(p[5])
            if net in POWER_NETS:
                ex, ey = px + d[0] * 2.54, py + d[1] * 2.54
                self.items.append(wire_item(px, py, ex, ey))
                self.rt.block_rect(min(px, ex) - 0.6, min(py, ey) - 0.6,
                                   max(px, ex) + 0.6, max(py, ey) + 0.6)
                ends.append((net, ex, ey, d[0], d[1]))
            else:
                self.terms.setdefault(net, []).append((key, d))
                self.rt.add_pin(net, px, py, d)
                sigs.append((px + d[0] * 2.54, py + d[1] * 2.54, d))
        self._power_ends(ends, sigs, blk, c.get("vlabel", False))

    def _power_ends(self, ends, sigs, blk, vlabel=False):
        handled = set()
        for i, (net, ex, ey, dx, dy) in enumerate(ends):
            if i in handled:
                continue
            grp = [j for j, e in enumerate(ends) if e[0] == net and e[3] == dx and e[4] == dy
                   and (abs(e[2] - ey) < 0.01 if dy else abs(e[1] - ex) < 0.01)]
            # 間に信号ピンがある電源ピン同士は縦棒でつながない (信号の引き出しをふさぐため)
            def cut_by_signal(j):
                k = 2 if dx else 1
                lo, hi = sorted((ends[i][k], ends[j][k]))
                o = 1 if dx else 2
                return any(q[2] == (dx, dy) and abs(q[o - 1] - ends[i][o]) < 0.01
                           and lo < q[k - 1] < hi for q in sigs)
            grp = [j for j in grp if j not in handled and not cut_by_signal(j)]
            if len(grp) > 1:
                pts = [ends[j] for j in grp]
                if dy:
                    lo, hi = min(e[1] for e in pts), max(e[1] for e in pts)
                    clash = any(abs(e[2] - ey) < 0.01 and lo < e[1] < hi
                                for k, e in enumerate(ends) if k not in grp)
                else:
                    lo, hi = min(e[2] for e in pts), max(e[2] for e in pts)
                    clash = any(abs(e[1] - ex) < 0.01 and lo < e[2] < hi
                                for k, e in enumerate(ends) if k not in grp)
                if not clash:
                    handled.update(grp)
                    if dy:
                        self.items.append(wire_item(lo, ey, hi, ey))
                        self.rt.block_rect(lo - 0.6, ey - 0.6, hi + 0.6, ey + 0.6)
                        self.items.extend(junction_item(e[1], ey) for e in pts if lo < e[1] < hi)
                        self.power(net, lo, ey, dx, dy, blk, vlabel)
                    else:
                        self.items.append(wire_item(ex, lo, ex, hi))
                        self.rt.block_rect(ex - 0.6, lo - 0.6, ex + 0.6, hi + 0.6)
                        self.items.extend(junction_item(ex, e[2]) for e in pts if lo < e[2] < hi)
                        self.power(net, ex, hi if net.startswith("GND") else lo, dx, dy, blk, vlabel)
                    continue
            handled.add(i)
            self.power(net, ex, ey, dx, dy, blk, vlabel)

    def add_flag(self, net, x, y, blk):
        x, y = snap(x), snap(y)
        self.libs.setdefault("power:PWR_FLAG", libsym("power:PWR_FLAG"))
        _counts["#FLG"] = _counts.get("#FLG", 0) + 1
        ref = "#FLG%02d" % _counts["#FLG"]
        frot = 0 if net.startswith("GND") else 180
        self.items.append(
            [Sym("symbol"), [Sym("lib_id"), "power:PWR_FLAG"], [Sym("at"), x, y, frot],
             [Sym("unit"), 1], [Sym("exclude_from_sim"), Sym("no")], [Sym("in_bom"), Sym("no")],
             [Sym("on_board"), Sym("yes")], [Sym("dnp"), Sym("no")], [Sym("uuid"), uid()],
             _prop("Reference", ref, x, y, True),
             _prop("Value", "PWR_FLAG", x + 1.5, y + (-4 if frot == 0 else 4)),
             _prop("Footprint", "", x, y, True), _prop("Datasheet", "", x, y, True),
             [Sym("pin"), "1", [Sym("uuid"), uid()]],
             [Sym("instances"), [Sym("project"), PROJECT,
                                 [Sym("path"), self.path, [Sym("reference"), ref],
                                  [Sym("unit"), 1]]]]])
        self.items[-1][10][4].append([Sym("justify"), Sym("left")])
        self.rt.block_rect(x - 2, y - 6, x + 12, y + 6)
        self.power(net, x, y, 0, 1 if net.startswith("GND") else -1, blk)

    def add_tie(self, key, x, y, blk):
        net = key.split("~")[0]
        x, y = snap(x), snap(y)
        d = (0, -1) if net == "GND" else (0, 1)     # wire leaves toward the circuit
        self.power(net, x, y, 0, -d[1], blk)
        self.terms.setdefault(key, []).append((cell(x, y), d))
        self.rt.add_pin(key, x, y, d)

    def add_port(self, net, x, y, side, shape):
        if y is None or isinstance(y, str):     # align with the first pin of that net
            y = self.terms[y or net][0][0][1] * G
        x, y = snap(x), round(y / G) * G
        ang, just, d = (180, "right", (1, 0)) if side == "L" else (0, "left", (-1, 0))
        self.items.append([Sym("hierarchical_label"), net, [Sym("shape"), Sym(shape)],
                           [Sym("at"), x, y, ang],
                           [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]],
                            [Sym("justify"), Sym(just)]],
                           [Sym("uuid"), uid()]])
        tw = text_w(net) + 2.5
        if side == "L":
            self.rt.block_rect(x - tw, y - 1.3, x - 0.1, y + 1.3)
        else:
            self.rt.block_rect(x + 0.1, y - 1.3, x + tw, y + 1.3)
        self.rt.block_rect(x, y - 1.3, x, y + 1.3)
        self.terms.setdefault(net, []).append((cell(x, y), d))
        self.rt.add_pin(net, x, y, d)

    def route_all(self):
        nets = [(n, t) for n, t in self.terms.items() if len(t) >= 2]

        def span(nt):
            cs = [c for c, _ in nt[1]]
            return (max(c[0] for c in cs) - min(c[0] for c in cs)
                    + max(c[1] for c in cs) - min(c[1] for c in cs))
        nets.sort(key=span)
        for _ in range(10):             # rip-up and retry: failed nets go first
            self.rt.occ, self.rt.edges = {}, {}
            failed = [n for n, t in nets if not self.rt.route_net(n, t)]
            if not failed:
                break
            nets = ([x for x in nets if x[0] in failed] +
                    [x for x in nets if x[0] not in failed])
        for net, terms in self.terms.items():
            if len(terms) < 2:
                failed.append(net + "(1 terminal)")
        for net in self.rt.edges:
            segs, juncs = self.rt.wires(net)
            for a, b in segs:
                self.items.append(wire_item(a[0] * G, a[1] * G, b[0] * G, b[1] * G))
            for j in juncs:
                self.items.append(junction_item(j[0] * G, j[1] * G))
        return failed

    def frames(self):
        for name, (x1, y1, x2, y2) in self.bbox.items():
            if self.nmem.get(name, 0) < 2:
                continue
            x1, y1, x2, y2 = x1 - 2, y1 - 6, x2 + 2, y2 + 2
            self.items.append(rect_item(x1, y1, x2, y2))
            self.items.append(text_item(name, x1 + 1.5, y1 + 4))


def build_sheet(page, root_uuid, sheet_uuid):
    sh = Sheet(page, "/%s/%s" % (root_uuid, sheet_uuid))
    for c in PAGES[page]:
        sh.add_comp(c)
    for net, x, y, blk in FLAGS.get(page, []):
        sh.add_flag(net, x, y, blk)
    for key, x, y, blk in TIES.get(page, []):
        sh.add_tie(key, x, y, blk)
    for net, x, y, side, shape in PORTS.get(page, []):
        sh.add_port(net, x, y, side, shape)
    failed = sh.route_all()
    sh.frames()
    paper = PAPER[page][0]
    doc = [Sym("kicad_sch"), [Sym("version"), Sym("20231120")],
           [Sym("generator"), "eeschema"], [Sym("generator_version"), "8.0"],
           [Sym("uuid"), sheet_file_uuid[page]], [Sym("paper"), paper],
           [Sym("lib_symbols")] + list(sh.libs.values())] + sh.items
    return doc, failed


OLD = load_old_uuids()
sheet_file_uuid = {n: OLD["file"].get(n) or uid() for n, _ in SHEETS}


def sheet_symbol(x, y, w, h, title, fname, su, root_uuid, pnum, pins):
    s = [Sym("sheet"), [Sym("at"), x, y], [Sym("size"), w, h],
         [Sym("exclude_from_sim"), Sym("no")], [Sym("in_bom"), Sym("yes")],
         [Sym("on_board"), Sym("yes")], [Sym("dnp"), Sym("no")],
         [Sym("fields_autoplaced"), Sym("yes")],
         [Sym("stroke"), [Sym("width"), 0.1524], [Sym("type"), Sym("solid")]],
         [Sym("fill"), [Sym("color"), 0, 0, 0, 0.0]],
         [Sym("uuid"), su],
         [Sym("property"), "Sheetname", title, [Sym("at"), x, y - 0.7, 0],
          [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]],
           [Sym("justify"), Sym("left"), Sym("bottom")]]],
         [Sym("property"), "Sheetfile", fname + ".kicad_sch",
          [Sym("at"), x, y + h + 0.6, 0],
          [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]],
           [Sym("justify"), Sym("left"), Sym("top")]]]]
    for name, shape, px, py, right in pins:
        s.append([Sym("pin"), name, Sym(shape), [Sym("at"), px, py, 0 if right else 180],
                  [Sym("uuid"), uid()],
                  [Sym("effects"), [Sym("font"), [Sym("size"), 1.27, 1.27]],
                   [Sym("justify"), Sym("right" if right else "left")]]])
    s.append([Sym("instances"), [Sym("project"), PROJECT,
                                 [Sym("path"), "/" + root_uuid, [Sym("page"), str(pnum)]]]])
    return s


def main():
    os.makedirs(OUT, exist_ok=True)
    root_uuid = OLD["root"] or uid()
    sus = {n: OLD["sheet"].get(n) or uid() for n, _ in SHEETS}
    bad = False
    for fname, _ in SHEETS:
        doc, failed = build_sheet(fname, root_uuid, sus[fname])
        if failed:
            bad = True
            print("UNROUTED on", fname, ":", ", ".join(failed))
        with open(os.path.join(OUT, fname + ".kicad_sch"), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write(dump(doc) + "\n")
    for old in ("mcu", "comm"):
        p = os.path.join(OUT, old + ".kicad_sch")
        if os.path.exists(p):
            os.remove(p)

    # root: power | ctrl | bridge in a row; shared nets wired straight across
    shape = {pg: {n: sh for n, _, _, _, sh in PORTS.get(pg, [])} for pg, _ in SHEETS}
    left = [n for n in shape["power"] if n in shape["ctrl"]]
    right = [n for n in shape["bridge"] if n in shape["ctrl"]]
    W, y0 = 50.8, 40.64
    px, cx, bx = 25.4, 101.6, 177.8
    h = GRID * (max(len(left), len(right)) + 3)
    pins = {"power": [], "ctrl": [], "bridge": []}
    wires = []
    for i, n in enumerate(left):
        py = y0 + GRID * (i + 2)
        pins["power"].append((n, shape["power"][n], px + W, py, True))
        pins["ctrl"].append((n, shape["ctrl"][n], cx, py, False))
        wires.append(wire_item(px + W, py, cx, py))
    for i, n in enumerate(right):
        py = y0 + GRID * (i + 2)
        pins["ctrl"].append((n, shape["ctrl"][n], cx + W, py, True))
        pins["bridge"].append((n, shape["bridge"][n], bx, py, False))
        wires.append(wire_item(cx + W, py, bx, py))
    titles = dict(SHEETS)
    syms = [sheet_symbol(x, y0, W, h, titles[pg], pg, sus[pg], root_uuid, k + 2, pins[pg])
            for k, (pg, x) in enumerate([("power", px), ("ctrl", cx), ("bridge", bx)])]
    root = [Sym("kicad_sch"), [Sym("version"), Sym("20231120")],
            [Sym("generator"), "eeschema"], [Sym("generator_version"), "8.0"],
            [Sym("uuid"), root_uuid], [Sym("paper"), "A4"],
            [Sym("title_block"), [Sym("title"), "固いパンケーキ モータードライバ"],
             [Sym("comment"), 1, "tools/gen_sch.py で生成"]],
            [Sym("lib_symbols")]] + syms + wires + [
            [Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]]]
    with open(os.path.join(OUT, PROJECT + ".kicad_sch"), "w", encoding="utf-8",
              newline="\n") as f:
        f.write(dump(root) + "\n")
    pro = os.path.join(OUT, PROJECT + ".kicad_pro")
    if not os.path.exists(pro):
        with open(pro, "w", encoding="utf-8") as f:
            f.write('{\n  "meta": {\n    "filename": "%s.kicad_pro",\n    "version": 1\n  }\n}\n'
                    % PROJECT)
    lib = [Sym("kicad_symbol_lib"), [Sym("version"), Sym("20231120")],
           [Sym("generator"), "gen_sch"]]
    for name, build in CUSTOM.items():
        lib.append(build(name))
    with open(os.path.join(OUT, "pancake.kicad_sym"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump(lib) + "\n")
    with open(os.path.join(OUT, "sym-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write('(sym_lib_table\n  (version 7)\n  (lib (name "pancake")(type "KiCad")'
                '(uri "${KIPRJMOD}/pancake.kicad_sym")(options "")(descr "固いパンケーキ用"))\n)\n')
    with open(os.path.join(OUT, "fp-lib-table"), "w", encoding="utf-8", newline="\n") as f:
        f.write('(fp_lib_table\n  (version 7)\n  (lib (name "pancake")(type "KiCad")'
                '(uri "${KIPRJMOD}/pancake.pretty")(options "")(descr "固いパンケーキ用"))\n)\n')
    print("written to", OUT)
    return 1 if bad else 0


if __name__ == "__main__":
    # 配線結果が set の順序 (文字列ハッシュ) に依存するので、毎回同じ結果になるよう固定する
    if os.environ.get("PYTHONHASHSEED") != "0":
        os.environ["PYTHONHASHSEED"] = "0"
        sys.exit(subprocess.call([sys.executable] + sys.argv))
    sys.exit(main())
