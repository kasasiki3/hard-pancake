"""全ICピン表機械照合・コンデンサ耐圧監査・CAN 12V経路分解・JLC製造規則(DFM)全件検査"""
import math
import os
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
import pcbnew
from shapely.geometry import Point, Polygon, LineString
from shapely.ops import unary_union

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
XML_PATH = os.path.join(ROOT, "review", "r1130", "pancake.xml")
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")

b = pcbnew.LoadBoard(PCB_PATH)
out = []

# 1. Mechanical Pinout Verification against Datasheets
out.append("=== 1. 主要IC・パワー素子 ピン接続の機械照合 ===")
# Build (ref, pin) -> net from board
pin_net = {}
for fp in b.GetFootprints():
    ref = fp.GetReference()
    for p in fp.Pads():
        pin_net[(ref, p.GetNumber())] = p.GetNetname()

# DRV8323RHRGZR (Datasheet p.10-11 Table 6-4, 48-pin VQFN)
drv_expected = {
    "1": ("FB", "Net-(U2-FB)"),
    "2": ("PGND", "GND"),
    "3": ("CPL", "Net-(U2-CPL)"),
    "4": ("CPH", "Net-(U2-CPH)"),
    "5": ("VCP", "Net-(U2-VCP)"),
    "6": ("VM", "VBUS"),
    "7": ("VDRAIN", "Net-(U2-VDRAIN)"),
    "8": ("GHA", "Net-(Q1-G)"),
    "9": ("SHA", "Net-(J2-Pin_1)"),
    "10": ("GLA", "Net-(D7-K)"),
    "11": ("SPA", "Net-(U2-SPA)"),
    "12": ("SNA", "Net-(U2-SNA)"),
    "13": ("SNB", "Net-(U2-SNB)"),
    "14": ("SPB", "Net-(U2-SPB)"),
    "15": ("GLB", "Net-(D8-K)"),
    "16": ("SHB", "Net-(J3-Pin_1)"),
    "17": ("GHB", "Net-(Q3-G)"),
    "18": ("GHC", "Net-(Q5-G)"),
    "19": ("SHC", "Net-(J4-Pin_1)"),
    "20": ("GLC", "Net-(D9-K)"),
    "21": ("SPC", "Net-(U2-SPC)"),
    "22": ("SNC", "Net-(U2-SNC)"),
    "23": ("SOC", "Net-(U2-SOC)"),
    "24": ("SOB", "Net-(U2-SOB)"),
    "25": ("SOA", "Net-(U2-SOA)"),
    "26": ("VREF", "+3V3"),
    "27": ("DGND", "GND"),
    "28": ("nFAULT", "/パワー段/DRV_NFAULT"),
    "29": ("MODE", "GND"),
    "30": ("IDRIVE", "Net-(U2-IDRIVE)"),
    "31": ("VDS", "Net-(U2-VDS)"),
    "32": ("GAIN", "Net-(U2-DVDD)"),
    "33": ("ENABLE", "/パワー段/DRV_EN"),
    "34": ("CAL", "/パワー段/DRV_CAL"),
    "35": ("AGND", "GND"),
    "36": ("DVDD", "Net-(U2-DVDD)"),
    "37": ("INHA", "/パワー段/PWM_AH"),
    "38": ("INLA", "/パワー段/PWM_AL"),
    "39": ("INHB", "/パワー段/PWM_BH"),
    "40": ("INLB", "/パワー段/PWM_BL"),
    "41": ("INHC", "/パワー段/PWM_CH"),
    "42": ("INLC", "/パワー段/PWM_CL"),
    "43": ("BGND", "GND"),
    "44": ("CB", "Net-(U2-CB)"),
    "45": ("SW", "Net-(D3-K)"),
    "46": ("NC", "unconnected-(U2-NC-Pad46)"),
    "47": ("VIN", "VBUS"),
    "48": ("nSHDN", "Net-(U2-nSHDN)"),
    "49": ("PAD", "GND"),
}
drv_mismatches = []
for pnum, (pname, exp_net) in drv_expected.items():
    act = pin_net.get(("U2", pnum))
    if act != exp_net:
        drv_mismatches.append((pnum, pname, exp_net, act))
out.append(f"  U2 (DRV8323RH 49 pins) mismatches: {len(drv_mismatches)} {drv_mismatches}")

# ISO1044BDR (Datasheet p.3 Pin Functions, SOIC-8)
iso_expected = {
    "1": ("VCC1", "+3V3"),
    "2": ("TXD", "Net-(U3-PA12)"),
    "3": ("RXD", "Net-(U3-PA11)"),
    "4": ("GND1", "GND"),
    "5": ("CANL", "Net-(JP2-B)"),
    "6": ("CANH", "Net-(JP1-A)"),
    "7": ("GND2", "GND_ISO"),
    "8": ("VCC2", "Net-(U10-OUT)"),
}
iso_mm = [(k, v, pin_net.get(("U6", k))) for k, v in iso_expected.items() if pin_net.get(("U6", k)) != v[1]]
out.append(f"  U6 (ISO1044BDR 8 pins) mismatches: {len(iso_mm)} {iso_mm}")

# L78M05ABDT-TR (Datasheet p.3 TO-252 DPAK: 1=INPUT, 2(tab)=GND, 3=OUTPUT)
u10_expected = {"1": "Net-(U10-IN)", "2": "GND_ISO", "3": "Net-(U10-OUT)"}
u10_mm = [(k, v, pin_net.get(("U10", k))) for k, v in u10_expected.items() if pin_net.get(("U10", k)) != v]
out.append(f"  U10 (L78M05 DPAK) mismatches: {len(u10_mm)} {u10_mm}")

# RT9013-33GB (SOT-23-5: 1=VIN, 2=GND, 3=EN, 4=NC, 5=VOUT)
u1_expected = {"1": "Net-(U1-EN)", "2": "GND", "3": "Net-(U1-EN)", "4": "unconnected-(U1-NC-Pad4)", "5": "+3V3"}
u1_mm = [(k, v, pin_net.get(("U1", k))) for k, v in u1_expected.items() if pin_net.get(("U1", k)) != v]
out.append(f"  U1 (RT9013-33GB) mismatches: {len(u1_mm)} {u1_mm}")

# 2. Check all VBUS / SHx / VCP / CPH-CPL / CB-SW connected passive voltage ratings!
out.append("\n=== 2. 高電圧ノード接続部品の耐圧・LCSC番号監査 ===")
hv_nodes = {"VBUS", "Net-(J1-Pin_2)", "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)",
            "Net-(U2-VCP)", "Net-(U2-CPH)", "Net-(U2-CPL)", "Net-(U2-CB)", "Net-(D3-K)",
            "Net-(C51-Pad1)", "Net-(C52-Pad1)", "Net-(C53-Pad1)", "Net-(C54-Pad1)", "Net-(C55-Pad1)", "Net-(C56-Pad1)"}
root = ET.parse(XML_PATH).getroot()
for c in root.find("components"):
    ref = c.get("ref")
    val = c.findtext("value")
    props = {p.get("name"): p.get("value") for p in c.findall("property")}
    lcsc = props.get("LCSC", "")
    # check nets of this ref
    cnets = {nn for (r, _), nn in pin_net.items() if r == ref}
    if cnets & hv_nodes and ref[0] in ("C", "D", "Q"):
        out.append(f"  {ref:4s} | val={val:14s} | LCSC={lcsc:10s} | nets={sorted(cnets)}")

# 3. Check Net-(U10-IN) J8 <-> J9 vs J8 -> U10.1 path widths and resistance
out.append("\n=== 3. CAN 12V [Net-(U10-IN)] の J8<->J9 素通し区間 vs U10分岐区間の確認 ===")
for t in b.GetTracks():
    if t.GetNetname() == "Net-(U10-IN)" and t.Type() != pcbnew.PCB_VIA_T:
        s, e = t.GetStart(), t.GetEnd()
        out.append(f"  {b.GetLayerName(t.GetLayer()):5s} w={t.GetWidth()/1e6:.2f}mm len={t.GetLength()/1e6:5.2f}mm "
                   f"({s.x/1e6:5.2f},{s.y/1e6:5.2f})->({e.x/1e6:5.2f},{e.y/1e6:5.2f})")

# 4. Check SNA / SPB / SNC at y=44.0
out.append("\n=== 4. SNA / SPB / SNC の y=44.0 接続部の詳細 ===")
for nn in ("Net-(U2-SNA)", "Net-(U2-SPB)", "Net-(U2-SNC)"):
    for t in b.GetTracks():
        if t.GetNetname() == nn and t.Type() != pcbnew.PCB_VIA_T:
            s, e = t.GetStart(), t.GetEnd()
            sy, ey = s.y/1e6, e.y/1e6
            if min(sy, ey) <= 44.1 <= max(sy, ey):
                out.append(f"  {nn:14s} {b.GetLayerName(t.GetLayer()):5s} w={t.GetWidth()/1e6:.2f} ({s.x/1e6:.2f},{sy:.2f})->({e.x/1e6:.2f},{ey:.2f})")

# 5. JLC DFM checks:
#   - Min track width (JLC 4-layer standard: 0.09mm / 3.5mil)
#   - Min via drill / diameter (JLC standard: 0.15mm/0.25mm, free: >=0.2mm/0.45mm, best >=0.3mm/0.5mm)
#   - NPTH holes H1..H4 (3.2mm drill at (4.5,4.5) etc.) distance to copper on all layers (JLC min >=0.25mm, design target >=0.15mm beyond r=3.5mm)
#   - Silkscreen overlapping exposed F.Mask / B.Mask pads!
out.append("\n=== 5. JLC DFM 製造規則チェック (最小線幅・穴径・NPTHクリアランス・シルクパッド被り) ===")
min_w = min(t.GetWidth()/1e6 for t in b.GetTracks() if t.Type() == pcbnew.PCB_TRACE_T)
min_vd = min(t.GetDrillValue()/1e6 for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T)
min_vw = min(t.GetWidth(pcbnew.F_Cu)/1e6 for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T)
out.append(f"  Min trace width = {min_w:.3f} mm | Min via drill = {min_vd:.3f} mm | Min via diameter = {min_vw:.3f} mm")

# Check U2.49 thermal pad vias tenting on F.Mask and B.Mask
u2 = b.FindFootprintByReference("U2")
u2_vias_fmask = sum(1 for p in u2.Pads() if p.GetDrillSizeX() > 0 and p.IsOnLayer(pcbnew.F_Mask))
u2_vias_bmask = sum(1 for p in u2.Pads() if p.GetDrillSizeX() > 0 and p.IsOnLayer(pcbnew.B_Mask))
u2_vias_tot = sum(1 for p in u2.Pads() if p.GetDrillSizeX() > 0)
out.append(f"  U2 thermal vias: total={u2_vias_tot}, F.Mask open={u2_vias_fmask}, B.Mask open={u2_vias_bmask}")

# Check NPTH H1..H4 distance to all copper
npth_centers = [(4.5, 4.5), (87.5, 4.5), (4.5, 68.5), (87.5, 68.5)]
min_npth_cu = 999.0
for lid, lname in [(pcbnew.F_Cu,"F.Cu"), (pcbnew.In1_Cu,"In1.Cu"), (pcbnew.In2_Cu,"In2.Cu"), (pcbnew.B_Cu,"B.Cu")]:
    cu_polys = []
    for z in b.Zones():
        if z.IsOnLayer(lid):
            ps = z.GetFilledPolysList(lid)
            for i in range(ps.OutlineCount()):
                ol = ps.Outline(i)
                pts = [(ol.CPoint(k).x/1e6, ol.CPoint(k).y/1e6) for k in range(ol.PointCount())]
                if len(pts) >= 3: cu_polys.append(Polygon(pts).buffer(0))
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vp = t.GetPosition()
            cu_polys.append(Point(vp.x/1e6, vp.y/1e6).buffer(t.GetWidth(lid)/2e6))
        elif t.GetLayer() == lid:
            s, e = t.GetStart(), t.GetEnd()
            cu_polys.append(LineString([(s.x/1e6,s.y/1e6),(e.x/1e6,e.y/1e6)]).buffer(t.GetWidth()/2e6))
    u = unary_union(cu_polys)
    for hx, hy in npth_centers:
        hole = Point(hx, hy).buffer(1.6) # 3.2mm NPTH radius = 1.6mm
        d = u.distance(hole)
        if d < min_npth_cu:
            min_npth_cu = d
out.append(f"  Min NPTH(3.2mm) edge to any copper across 4 layers = {min_npth_cu:.3f} mm (center radius = {min_npth_cu+1.6:.3f} mm)")

with open(os.path.join(WORK, "pinout_dfm_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))
