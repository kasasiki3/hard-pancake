import fitz

# Check DRV8323R strapping tables (MODE, IDRIVE, VDS, GAIN) and Buck FB formula
doc = fitz.open("datasheet/drv8323r.pdf")
for i, page in enumerate(doc):
    txt = page.get_text()
    if any(k in txt for k in ["Table 8-1", "Table 8-2", "Table 8-3", "Table 8-4", "Table 8-5", "Table 8-6", "Table 8-7", "Table 8-8", "Table 8-9", "IDRIVE Pin Settings", "VDS Pin Settings", "GAIN Pin Settings", "MODE Pin Settings", "VFB", "nSHDN"]):
        if any(k in txt for k in ["75 k", "75k", "40 V/V", "0.26 V", "VFB =", "VOUT =", "Buck Regulator", "18 k"]):
            print(f"\n--- DRV8323R Page {i+1} ---")
            print(txt[:2500])
