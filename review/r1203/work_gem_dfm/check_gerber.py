import os, re, subprocess, zipfile, math, sys
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
K = r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
ZIP_PATH = os.path.join(ROOT, "kicad", "production", "pancake_gerber.zip")
WORK = os.path.join(ROOT, "review", "r1203", "work_gem_dfm")
FRESH = os.path.join(WORK, "gerber_fresh")

os.makedirs(FRESH, exist_ok=True)
for f in os.listdir(FRESH):
    os.remove(os.path.join(FRESH, f))

# 1. Fresh export from current kicad_pcb
layers = "F.Cu,In1.Cu,In2.Cu,B.Cu,F.Paste,B.Paste,F.Silkscreen,B.Silkscreen,F.Mask,B.Mask,Edge.Cuts"
subprocess.run([K, "pcb", "export", "gerbers", "--check-zones", "--subtract-soldermask", "-l", layers, "-o", FRESH, PCB], check=True)
subprocess.run([K, "pcb", "export", "drill", "--format", "excellon", "--drill-origin", "absolute", "--excellon-units", "mm",
                "--excellon-separate-th", "--generate-map", "--map-format", "gerberx2", "-o", FRESH + os.sep, PCB], check=True)

# 2. Compare zip contents with fresh export
def normalize_gbr(text):
    lines = []
    for ln in text.splitlines():
        if ln.startswith("%TF.CreationDate,") or ln.startswith("; DRILL file") or ln.startswith("G04 Created"):
            continue
        lines.append(ln)
    return lines

print("=== 1. ZIP CONTENTS & DIFF WITH CURRENT PCB ===")
with zipfile.ZipFile(ZIP_PATH, "r") as z:
    zfiles = sorted(z.namelist())
    ffiles = sorted(os.listdir(FRESH))
    print(f"Zip files ({len(zfiles)}): {zfiles}")
    if zfiles != ffiles:
        print(f"DIFF FILE LIST! only in zip: {set(zfiles)-set(ffiles)}, only in fresh: {set(ffiles)-set(zfiles)}")
    else:
        print("File list matches fresh export exactly.")
    diffs = 0
    for fn in zfiles:
        if fn in ffiles:
            zt = normalize_gbr(z.read(fn).decode("utf-8", errors="replace"))
            ft = normalize_gbr(open(os.path.join(FRESH, fn), encoding="utf-8", errors="replace").read())
            if zt != ft:
                print(f"  CONTENT DIFF in {fn}: zip {len(zt)} lines vs fresh {len(ft)} lines")
                diffs += 1
    if diffs == 0:
        print("ALL files in pancake_gerber.zip match current kicad_pcb (ignoring CreationDate).")

    # Check B_Paste emptiness
    print("\n=== 2. LAYER CHECKS (B_Paste, Edge_Cuts, Drills) ===")
    for fn in zfiles:
        data = z.read(fn).decode("utf-8", errors="replace")
        if "B_Paste" in fn:
            flashes = [l for l in data.splitlines() if re.search(r"D0[123]\*", l)]
            print(f"B_Paste ({fn}): draw/flash cmds = {len(flashes)}")
        if "Edge_Cuts" in fn:
            xs, ys = [], []
            for m in re.finditer(r"X(-?\d+)Y(-?\d+)D0[12]\*", data):
                xs.append(int(m.group(1)) / 1e6)
                ys.append(int(m.group(2)) / 1e6)
            if xs:
                print(f"Edge_Cuts ({fn}): X=[{min(xs):.3f}, {max(xs):.3f}] (W={max(xs)-min(xs):.3f}mm), Y=[{min(ys):.3f}, {max(ys):.3f}] (H={max(ys)-min(ys):.3f}mm)")
        if fn.endswith(".drl"):
            tools = {}
            cur_t = None
            counts = {}
            coords = {}
            for ln in data.splitlines():
                m = re.match(r"^(T\d+)C([\d.]+)", ln)
                if m:
                    tools[m.group(1)] = float(m.group(2))
                    counts[m.group(1)] = 0
                    coords[m.group(1)] = []
                elif re.match(r"^(T\d+)$", ln):
                    cur_t = ln
                elif cur_t and ln.startswith("X"):
                    counts[cur_t] += 1
                    m2 = re.match(r"X(-?[\d.]+)Y(-?[\d.]+)", ln)
                    if m2:
                        coords[cur_t].append((float(m2.group(1)), float(m2.group(2))))
            print(f"Drill ({fn}):")
            for t, d in sorted(tools.items(), key=lambda x: x[1]):
                extra = ""
                if counts[t] <= 6:
                    extra = f" coords={coords[t]}"
                print(f"  {t}: dia={d:.3f}mm, count={counts[t]}{extra}")

# 3. PCBNEW manufacturing checks
print("\n=== 3. PCBNEW MANUFACTURING METRICS ===")
b = pcbnew.LoadBoard(PCB)

# Track widths per layer
track_min = {}
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        continue
    ln = b.GetLayerName(t.GetLayer())
    w = pcbnew.ToMM(t.GetWidth())
    if ln not in track_min or w < track_min[ln][0]:
        p = t.GetStart()
        track_min[ln] = (w, pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), t.GetNetname())
for ln, info in sorted(track_min.items()):
    print(f"Min track width [{ln}]: {info[0]:.4f}mm at ({info[1]:.2f}, {info[2]:.2f}) net={info[3]}")

# Vias: sizes, drills, annular rings
via_stats = {}
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        dia = round(pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)), 4)
        drl = round(pcbnew.ToMM(t.GetDrillValue()), 4)
        ar = round((dia - drl) / 2.0, 4)
        k = (dia, drl, ar)
        via_stats[k] = via_stats.get(k, 0) + 1
print("Vias (dia, drill, annular_ring) -> count:")
for k, cnt in sorted(via_stats.items()):
    print(f"  dia={k[0]:.3f}mm, drill={k[1]:.3f}mm, AR={k[2]:.3f}mm : {cnt}")

# PTH pads annular rings
pth_ar = []
npth_pads = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    for p in fp.Pads():
        attr = p.GetAttribute()
        if attr == pcbnew.PAD_ATTRIB_PTH:
            sz = p.GetSize()
            dr = p.GetDrillSize()
            min_w = min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y))
            max_d = max(pcbnew.ToMM(dr.x), pcbnew.ToMM(dr.y))
            ar = (min_w - max_d) / 2.0
            pth_ar.append((ar, ref, p.GetNumber(), min_w, max_d, pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))
        elif attr == pcbnew.PAD_ATTRIB_NPTH:
            dr = p.GetDrillSize()
            npth_pads.append((ref, p.GetNumber(), pcbnew.ToMM(dr.x), pcbnew.ToMM(dr.y), pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)))

pth_ar.sort()
print("Smallest 10 PTH pad annular rings:")
for x in pth_ar[:10]:
    print(f"  AR={x[0]:.3f}mm  {x[1]}.{x[2]} pad_min={x[3]:.3f}mm drill={x[4]:.3f}mm at ({x[5]:.2f}, {x[6]:.2f})")
print(f"NPTH pads ({len(npth_pads)}):")
for x in npth_pads:
    print(f"  {x[0]}.{x[1]} drill={x[2]:.3f}x{x[3]:.3f}mm at ({x[4]:.2f}, {x[5]:.2f})")

# Silkscreen text & line widths
silk_texts = []
silk_lines = []
for g in b.GetDrawings():
    ln = b.GetLayerName(g.GetLayer())
    if "SilkS" not in ln:
        continue
    if isinstance(g, pcbnew.PCB_TEXT):
        if g.IsVisible() and g.GetText().strip():
            silk_texts.append((pcbnew.ToMM(g.GetTextHeight()), pcbnew.ToMM(g.GetTextThickness()), ln, "BOARD", g.GetText().replace("\n", "\\n"), pcbnew.ToMM(g.GetPosition().x), pcbnew.ToMM(g.GetPosition().y)))
    elif isinstance(g, pcbnew.PCB_SHAPE):
        silk_lines.append((pcbnew.ToMM(g.GetWidth()), ln, "BOARD"))

for fp in b.GetFootprints():
    ref = fp.GetReference()
    for item in fp.GraphicalItems():
        ln = b.GetLayerName(item.GetLayer())
        if "SilkS" not in ln:
            continue
        if isinstance(item, pcbnew.PCB_TEXT):
            if item.IsVisible() and item.GetText().strip():
                silk_texts.append((pcbnew.ToMM(item.GetTextHeight()), pcbnew.ToMM(item.GetTextThickness()), ln, ref, item.GetText().replace("\n", "\\n"), pcbnew.ToMM(item.GetPosition().x), pcbnew.ToMM(item.GetPosition().y)))
        elif isinstance(item, pcbnew.PCB_SHAPE):
            silk_lines.append((pcbnew.ToMM(item.GetWidth()), ln, ref))
    for fld in [fp.Reference(), fp.Value()]:
        ln = b.GetLayerName(fld.GetLayer())
        if "SilkS" in ln and fld.IsVisible() and fld.GetText().strip():
            silk_texts.append((pcbnew.ToMM(fld.GetTextHeight()), pcbnew.ToMM(fld.GetTextThickness()), ln, ref, fld.GetText(), pcbnew.ToMM(fld.GetPosition().x), pcbnew.ToMM(fld.GetPosition().y)))

silk_texts.sort()
print(f"\nSilkscreen visible texts ({len(silk_texts)}), smallest 15 by height:")
for t in silk_texts[:15]:
    print(f"  H={t[0]:.3f}mm W={t[1]:.3f}mm [{t[2]}] {t[3]}: '{t[4]}' at ({t[5]:.2f}, {t[6]:.2f})")
silk_texts_w = sorted(silk_texts, key=lambda x: x[1])
print("Smallest 10 silkscreen texts by stroke width:")
for t in silk_texts_w[:10]:
    print(f"  W={t[1]:.3f}mm H={t[0]:.3f}mm [{t[2]}] {t[3]}: '{t[4]}' at ({t[5]:.2f}, {t[6]:.2f})")
silk_lines.sort()
small_lines = [l for l in silk_lines if l[0] < 0.15]
print(f"Silkscreen graphic lines ({len(silk_lines)} total), <0.15mm count={len(small_lines)}:")
by_w = {}
for w, ln, ref in small_lines:
    k = (round(w, 4), ln)
    by_w.setdefault(k, set()).add(ref)
for k, refs in sorted(by_w.items()):
    print(f"  W={k[0]:.3f}mm [{k[1]}]: {len(refs)} footprints, e.g. {sorted(refs)[:10]}")

# Footprint sides (check Bottom)
print("\n=== 4. FOOTPRINT SIDES ===")
bottom_fps = []
for fp in b.GetFootprints():
    if fp.GetLayer() == pcbnew.B_Cu:
        bottom_fps.append((fp.GetReference(), fp.GetValue(), fp.IsDNP(), fp.IsExcludedFromBOM(), fp.IsExcludedFromPosFiles()))
print(f"Bottom footprints ({len(bottom_fps)}): {bottom_fps}")
