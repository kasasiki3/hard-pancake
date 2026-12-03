from dc import *
from plot2 import *
P=m['parts']
def pad(ref,num,layers=(0,)):
    out=[]
    for p in P[ref]['pads']:
        if p['num']==num: out+=box_mask(p['box'],layers,p['code'])
    return out
B=build('GND'); print("GND cells",B['n'],"vias",B['nvia'])
q7=pad('Q7','1')+pad('Q7','2')+pad('Q7','3')
def sc(name,loads):
    inj=[(pad(r,'2'),I) for r,I in loads]   # 注入 = シャントGND端から電流が入ってQ7へ流れ出る
    V=solve_multi(B,q7,inj,verbose=False)
    out=[(r,I,round(padV(V,B,pad(r,'2'))*1e3,2)) for r,I in loads]
    Ptot=sum(I*padV(V,B,pad(r,'2')) for r,I in loads)
    print(name,"drop mV:",out,"loss %.2f W"%Ptot)
    return V
sc("rot 43A 1/3 each",[("R11",14.43),("R13",14.43),("R15",14.43)])
V=sc("735 30A via R13",[("R13",30)])
Jm=jmap(B,V); draw(Jm,'gnd_R13_30.png',(0,36,72,73),'GND R13->Q7 30A',25)
sc("R11 30A",[("R11",30)]); sc("R15 30A",[("R15",30)])
sc("40A R13",[("R13",40)])
V=sc("rot 43A thirds",[("R11",14.43),("R13",14.43),("R15",14.43)])
Jm=jmap(B,V); draw(Jm,'gnd_rot43.png',(0,36,72,73),'GND thirds 43A',25)
# BATT- : J1 pad2 -> Q7 pad5
B2=build('Net-(J1-Pin_2)')
inj=[(pad('Q7','5'),43.3)]
V=solve_multi(B2,pad('J1','2',(0,1,2,3)),inj,verbose=False)
print("BATT- XT60- -> Q7 drain: R=%.3f mOhm at 43.3A loss %.2f W"%(padV(V,B2,inj[0][0])/43.3*1e3, 43.3*padV(V,B2,inj[0][0])))
