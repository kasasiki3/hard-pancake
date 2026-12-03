import json
from shapely.geometry import Polygon, LineString, Point, MultiPolygon
from shapely.ops import unary_union
G=json.load(open("review/r1203/work_layout_signal/geom.json"))
LAY=["F","In1","In2","B"]
def zpoly(p):
    return Polygon(p[0],p[1]).buffer(0)
def build():
    cu={l:{} for l in LAY}   # layer-> net -> list of geoms
    def add(l,net,g): cu[l].setdefault(net,[]).append(g)
    for l in LAY:
        for z in G["layers"][l]["zones"]:
            for p in z["polys"]: add(l,z["net"],zpoly(p))
        for t in G["layers"][l]["tracks"]:
            add(l,t["net"],LineString([(t["x1"],t["y1"]),(t["x2"],t["y2"])]).buffer(t["w"]/2,cap_style=1))
    for v in G["vias"]:
        for l in LAY: add(l,v["net"],Point(v["x"],v["y"]).buffer(v["d"]/2))
    for p in G["pads"]:
        for l,poly in p["polys"].items():
            add(l,p["net"],Polygon(poly).buffer(0))
    return {l:{n:unary_union(g) for n,g in d.items()} for l,d in cu.items()}
