import xml.etree.ElementTree as ET
import csv
import re
from collections import Counter, defaultdict

def load_xml(path):
    tree = ET.parse(path)
    root = tree.getroot()
    comps = {}
    for comp in root.findall('.//comp'):
        ref = comp.attrib['ref']
        val = comp.findtext('value', '')
        fp = comp.findtext('footprint', '')
        fields = {}
        for f in comp.findall('.//field'):
            fields[f.attrib.get('name', '')] = f.text or ''
        lcsc = fields.get('LCSC', '')
        dnp = comp.find('property[@name="dnp"]') is not None or 'dnp' in [p.attrib.get('name', '').lower() for p in comp.findall('property')]
        # Also check attribute dnp
        if comp.attrib.get('dnp') is not None:
            dnp = True
        comps[ref] = {
            'ref': ref,
            'value': val,
            'footprint': fp,
            'fp_short': fp.split(':')[-1] if ':' in fp else fp,
            'lcsc': lcsc,
            'dnp': dnp,
            'fields': fields,
        }
    return comps

def load_jlc_bom(path):
    rows = []
    by_ref = {}
    with open(path, 'r', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            refs = [x.strip() for x in r['Designator'].split(',') if x.strip()]
            rows.append((r, refs))
            for ref in refs:
                by_ref[ref] = {
                    'value': r['Comment'].strip(),
                    'fp_short': r['Footprint'].strip(),
                    'lcsc': r['LCSC Part #'].strip(),
                }
    return rows, by_ref

def load_hand_bom(path):
    rows = []
    by_ref = {}
    with open(path, 'r', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            refs = [x.strip() for x in r['Designator'].split(',') if x.strip()]
            rows.append((r, refs))
            for ref in refs:
                by_ref[ref] = {
                    'value': r['Comment'].strip(),
                    'fp_short': r['Footprint'].strip(),
                    'lcsc': r['LCSC Part #'].strip(),
                    'qty': int(r['Qty']),
                }
    return rows, by_ref

def load_cpl(path):
    by_ref = {}
    with open(path, 'r', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            by_ref[r['Designator'].strip()] = r
    return by_ref

def main():
    xml_comps = load_xml('review/r1203/pancake.xml')
    prod_xml_comps = load_xml('kicad/production/pancake.xml')
    jlc_rows, jlc_by_ref = load_jlc_bom('kicad/production/pancake_bom_jlc.csv')
    hand_rows, hand_by_ref = load_hand_bom('kicad/production/pancake_bom_hand.csv')
    cpl_by_ref = load_cpl('kicad/production/pancake_cpl_jlc.csv')

    print(f"XML (r1203): {len(xml_comps)} comps")
    print(f"XML (production): {len(prod_xml_comps)} comps")
    print(f"JLC BOM: {len(jlc_rows)} rows, {len(jlc_by_ref)} refs")
    print(f"Hand BOM: {len(hand_rows)} rows, {len(hand_by_ref)} refs")
    print(f"JLC CPL: {len(cpl_by_ref)} refs")

    # 1. Compare r1203/pancake.xml vs kicad/production/pancake.xml
    diffs_xml = []
    for ref in sorted(set(xml_comps) | set(prod_xml_comps)):
        a = xml_comps.get(ref)
        b = prod_xml_comps.get(ref)
        if a != b:
            diffs_xml.append((ref, a, b))
    print(f"\n[1] r1203/pancake.xml vs kicad/production/pancake.xml diffs: {len(diffs_xml)}")
    for ref, a, b in diffs_xml:
        print(f"  {ref}: r1203={a} vs prod={b}")

    # 2. Check JLC BOM vs CPL
    bom_set = set(jlc_by_ref)
    cpl_set = set(cpl_by_ref)
    print(f"\n[2] JLC BOM vs CPL: in BOM only={sorted(bom_set - cpl_set)}, in CPL only={sorted(cpl_set - bom_set)}")

    # 3. Check all XML comps coverage in JLC BOM + Hand BOM
    all_bom = set(jlc_by_ref) | set(hand_by_ref)
    overlap = set(jlc_by_ref) & set(hand_by_ref)
    print(f"\n[3] Overlap JLC & Hand BOM: {sorted(overlap)}")
    not_in_bom = sorted(set(xml_comps) - all_bom)
    print(f"  In XML but not in JLC/Hand BOM ({len(not_in_bom)}): {not_in_bom}")
    for ref in not_in_bom:
        c = xml_comps[ref]
        if not ref.startswith(('TP', 'NT', 'J2', 'J3', 'J4')):
            print(f"    UNEXPECTED missing from BOM: {ref} | {c['value']} | {c['footprint']} | {c['lcsc']}")

    # 4. Field-by-field comparison XML vs JLC BOM & Hand BOM
    print("\n[4] Field mismatches XML vs JLC BOM:")
    for ref, b in sorted(jlc_by_ref.items()):
        x = xml_comps.get(ref)
        if not x:
            print(f"  {ref}: in JLC BOM but not in XML!")
            continue
        mism = []
        if x['value'] != b['value']:
            mism.append(f"Val: XML={x['value']!r} vs BOM={b['value']!r}")
        if x['fp_short'] != b['fp_short']:
            mism.append(f"FP: XML={x['fp_short']!r} vs BOM={b['fp_short']!r}")
        if x['lcsc'] != b['lcsc']:
            mism.append(f"LCSC: XML={x['lcsc']!r} vs BOM={b['lcsc']!r}")
        if mism:
            print(f"  {ref}: " + "; ".join(mism))

    print("\n[5] Field mismatches XML vs Hand BOM:")
    for ref, b in sorted(hand_by_ref.items()):
        x = xml_comps.get(ref)
        if not x:
            print(f"  {ref}: in Hand BOM but not in XML!")
            continue
        mism = []
        if x['value'] != b['value']:
            mism.append(f"Val: XML={x['value']!r} vs BOM={b['value']!r}")
        if x['fp_short'] != b['fp_short']:
            mism.append(f"FP: XML={x['fp_short']!r} vs BOM={b['fp_short']!r}")
        if x['lcsc'] != b['lcsc']:
            mism.append(f"LCSC: XML={x['lcsc']!r} vs BOM={b['lcsc']!r}")
        if mism:
            print(f"  {ref}: " + "; ".join(mism))

    # 6. Print unique (LCSC, Value, Footprint, count) table for all JLC + Hand BOM items
    print("\n[6] Summary table (JLC BOM):")
    for r, refs in jlc_rows:
        print(f"  {r['LCSC Part #']:10s} | qty={len(refs):2d} | {r['Comment']:18s} | {r['Footprint']:40s} | {r['Designator']}")

    print("\n[7] Summary table (Hand BOM):")
    for r, refs in hand_rows:
        print(f"  {r['LCSC Part #']:10s} | qty={len(refs):2d} | {r['Comment']:18s} | {r['Footprint']:40s} | {r['Designator']}")

if __name__ == '__main__':
    main()
