C=3*82e-6+10e-6
ESR=0.022/3
def run(L,Rb,V0=25.2,Vd=0.7,Rd=0.0015,dt=20e-9,T=600e-6):
    i=0.0;v=0.0;ip=0;vp=0;i2t=0;tp=0;t=0
    while t<T:
        vb=v+ESR*i
        di=(V0-Rb*i-((Vd+Rd*i) if i>0 else 0)-vb)/L
        i+=di*dt
        if i<0: i=0
        v+=i/C*dt
        vb=v+ESR*i
        if i>ip: ip=i;tp=t
        if vb>vp: vp=vb
        i2t+=i*i*dt
        t+=dt
    return ip,vp,i2t,tp*1e6
for L in (0.2e-6,0.5e-6,1e-6):
  for Rb in (0.01,0.03,0.06):
    ip,vp,i2t,tp=run(L,Rb)
    print("L=%.1fuH Rbat+wire=%.0fmOhm  Ipeak=%.0fA at %.0fus  Vpeak(VBUS)=%.1fV  I2t=%.2f A2s"%(L*1e6,Rb*1e3,ip,tp,vp,i2t))
