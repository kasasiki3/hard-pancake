import fitz

doc = fitz.open("datasheet/drv8323r.pdf")
# Find IDRIVE, VDS, GAIN, MODE tables and Buck VOUT formula
for i, page in enumerate(doc):
    txt = page.get_text()
    if "75 k" in txt and ("IDRIVE" in txt or "VDS" in txt):
        print(f"=== DRV8323R Page {i+1} (75k table) ===")
        print(txt[:2500])
    if "0.8 V" in txt and "RFB" in txt:
        print(f"=== DRV8323R Page {i+1} (Buck FB) ===")
        print(txt[:2500])
    if "40 V/V" in txt and "GAIN" in txt and "DVDD" in txt:
        print(f"=== DRV8323R Page {i+1} (GAIN table) ===")
        print(txt[:2000])
