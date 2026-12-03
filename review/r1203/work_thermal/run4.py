exec(open("ext.py",encoding="utf-8").read())
# 逆転: B相がPWM（Q3高側・Q4低側）、C相低側Q6を常時オン。銅の経路のうち応答ファイルに無いもの（GND・VBUSの電池経路）は省く（近似）
def rev(i,D):
    FSW=T5.FSW; ibat=i*D
    fet={"Q3":(i**2*D,T5.psw(i) if D<1 else 0.0),"Q4":(i**2*(1-D),T5.VSD*i*2*T5.TDT*FSW if D<1 else 0.0),"Q6":(i**2,0.0),"Q7":(ibat**2,0.0)}
    cu=[("Net-(J3-Pin_1)",[("Q3","1",1/3),("Q3","2",1/3),("Q3","3",1/3)],[("J3","1")],i**2*D),
        ("Net-(J4-Pin_1)",[("Q6","5",1.0)],[("J4","1")],i**2),
        ("Net-(C47-Pad2)",[("Q6","1",1/3),("Q6","2",1/3),("Q6","3",1/3)],[("R15","1")],i**2)]
    if D<1:
        cu+=[("Net-(J3-Pin_1)",[("Q4","5",1.0)],[("J3","1")],i**2*(1-D)),
             ("Net-(C46-Pad2)",[("Q4","1",1/3),("Q4","2",1/3),("Q4","3",1/3)],[("R13","1")],i**2*(1-D))]
    cu+=[("Net-(J1-Pin_2)",[("J1","2",1.0)],[("Q7","5")],ibat**2)]
    shunt={"R15":T5.RSH*i**2}
    if D<1: shunt["R13"]=T5.RSH*i**2*(1-D)
    return dict(name="rev",fet=fet,cu=cu,shunt=shunt,ibat=ibat)
o2=TC.scen
def p2(key):
    if key.startswith("r735_"):
        i,D=key[5:].split("_"); return rev(float(i),float(D))
    return o2(key)
TC.scen=p2
def tmax(key,I):
    t,T,sc=M.sim(key,I); return T[:,:7].max(axis=1)[-1]
def cont(keyf,lim=125.0,lo=3,hi=40):
    for _ in range(8):
        mid=(lo+hi)/2
        if tmax(keyf(mid),mid)<lim: lo=mid
        else: hi=mid
    return lo
print("REVERSE 735 (PWM on B)",flush=True)
t,T,sc=M.sim("r735_15.1_0.8",15.1); print(" D=.8 15.1A 1800s:"," ".join("%s%.0f"%(q,T[-1,j]) for j,q in enumerate(FETS) if q in sc["fet"]),flush=True)
t,T,sc=M.sim("d735_15.1_0.8",15.1); print(" (forward) D=.8 15.1A 1800s:"," ".join("%s%.0f"%(q,T[-1,j]) for j,q in enumerate(FETS) if q in sc["fet"]),flush=True)
for D in (0.5,0.8,0.95):
    print(" reverse D=%.2f cont %.1fA"%(D,cont(lambda i,D=D:"r735_%g_%g"%(i,D))),flush=True)
for D in (0.5,0.85):
    t,T,sc=M.sim("r735_30_%g"%D,30); y=T[:,:7].max(axis=1); k=int(np.argmax(y>=150))
    print(" reverse 30A D=%.2f t150=%.1f 3s=%.0f"%(D,t[k] if y[k]>=150 else 9999,np.interp(3,t,y)),flush=True)
