from dc import *
P=m['parts']
def pad(ref,num,layers=(0,)):
    out=[]
    for p in P[ref]['pads']:
        if p['num']==num: out+=box_mask(p['box'],layers,p['code'])
    return out
B=build('VBUS')
J1=pad('J1','1',(0,1,2,3))
def scen(name,loads):
    inj=[(pad(q,'5'),-I) for q,I in loads]; 
    tot=sum(I for q,I in loads)
    V=solve_multi(B,J1,inj,verbose=False)
    out=[]
    for q,I in loads: out.append((q,I,round(-padV(V,B,pad(q,'5'))*1e3,2)))
    P_=sum(I*(-padV(V,B,pad(q,'5'))) for q,I in loads)
    print(name,"drops mV at pads:",out,"loss %.2f W"%P_)
scen("rot50 ibat43.3 1/3 each",[("Q1",14.43),("Q3",14.43),("Q5",14.43)])
scen("rot50 weights Q1 only",[("Q1",43.3)])
scen("735 Q5 30A",[("Q5",30)])
scen("735 Q5 40A",[("Q5",40)])
scen("Q3 30A",[("Q3",30)])
scen("Q1 30A",[("Q1",30)])
