from dc import *
P=m['parts']
def pad(ref,num,layers=(0,)):
    out=[]
    for p in P[ref]['pads']:
        if p['num']==num: out+=box_mask(p['box'],layers,p['code'])
    return out
import sys
for nm,drain in (("Q1","Q1"),("Q3","Q3"),("Q5","Q5")):
    print("VBUS XT60+ -> %s drain pad5"%nm)
    r=solve('VBUS',pad('J1','1',(0,1,2,3)),pad(drain,'5'),I=30,crop=(0,40,72,73))
    print("   at 30A: drop %.1f mV, loss %.2f W"%(r['R']*30*1e3, r['R']*900))
