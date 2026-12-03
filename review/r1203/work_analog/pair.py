import re,math,sys
sys.stdout.reconfigure(encoding='utf-8')
s=open('kicad/pancake.kicad_pcb',encoding='utf-8').read()
segs=[]
for m in re.finditer(r'\(segment\s+\(start ([\d.\-]+) ([\d.\-]+)\)\s+\(end ([\d.\-]+) ([\d.\-]+)\)\s+\(width ([\d.]+)\)\s+\(layer "([^"]+)"\)\s+\(net "([^"]*)"\)',s):
    x1,y1,x2,y2,w=map(float,m.group(1,2,3,4,5)); segs.append((m.group(7),m.group(6),x1,y1,x2,y2))
def d(px,py,a,b,c,e):
    dx,dy=c-a,e-b; L=dx*dx+dy*dy; t=0 if L==0 else max(0,min(1,((px-a)*dx+(py-b)*dy)/L)); return math.hypot(px-a-t*dx,py-b-t*dy)
for ph in "ABC":
    sp=[x for x in segs if x[0]==f"Net-(U2-SP{ph})"]; sn=[x for x in segs if x[0]==f"Net-(U2-SN{ph})"]
    Lp=sum(math.hypot(x[4]-x[2],x[5]-x[3]) for x in sp); Ln=sum(math.hypot(x[4]-x[2],x[5]-x[3]) for x in sn)
    ds=[]
    for n,l,x1,y1,x2,y2 in sp:
        L=math.hypot(x2-x1,y2-y1);k=max(1,int(L/0.2))
        for i in range(k):
            px=x1+(x2-x1)*(i+.5)/k;py=y1+(y2-y1)*(i+.5)/k
            ds.append(min(d(px,py,a,b,c,e) for _,_,a,b,c,e in sn))
    ds.sort(); 
    print(ph,f"SP {Lp:.1f}mm SN {Ln:.1f}mm | SP-to-nearest-SN dist: median {ds[len(ds)//2]:.2f} p90 {ds[int(len(ds)*.9)]:.2f} max {ds[-1]:.2f} mm; frac>2mm {sum(1 for v in ds if v>2)/len(ds):.2f}")
print("mean separation x length (mm^2, rough loop area, ignoring layer height):")
for ph in "ABC":
    sp=[x for x in segs if x[0]==f"Net-(U2-SP{ph})"]; sn=[x for x in segs if x[0]==f"Net-(U2-SN{ph})"]
    A=0
    for n,l,x1,y1,x2,y2 in sp:
        L=math.hypot(x2-x1,y2-y1);k=max(1,int(L/0.2))
        for i in range(k):
            px=x1+(x2-x1)*(i+.5)/k;py=y1+(y2-y1)*(i+.5)/k
            A+=min(d(px,py,a,b,c,e) for _,_,a,b,c,e in sn)*L/k
    print(ph,round(A,1))
