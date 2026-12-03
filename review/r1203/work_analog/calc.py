import math
V=3.3; N=4096; LSB=V/N
print("LSB mV",LSB*1e3)
# NTC
def R(T,B):
    return 10e3*math.exp(B*(1/(T+273.15)-1/298.15))
def Bsel(T): return 3434 if T<=85 else 3455
print("\nNTC 10k(pullup 10k to 3V3) B25/85=3434 (T<=85) / B25/100=3455 (T>85)")
print("T,Rntc,Vpin,code,K/LSB,dV/dT mV/K,Rsrc(kOhm),selfheat K(1mW/K)")
for T in (-20,0,25,50,75,100,125,135,150):
    B=Bsel(T); r=R(T,B); v=V*r/(r+10e3); code=v/LSB
    dR=r*B/(T+273.15)**2; dV=V*10e3*dR/(r+10e3)**2
    rs=r*10e3/(r+10e3); P=(v**2)/r
    print(f"{T:5d} {r:10.1f} {v:6.3f} {code:6.0f} {LSB/dV:6.3f} {dV*1e3:6.2f} {rs/1e3:5.2f} {P*1e3/1.0:5.2f}mW")
# B tolerance error
for T in (25,50,85,100,125,150):
    B=Bsel(T)
    dlnR=B*0.01*(1/(T+273.15)-1/298.15)  # 1% B tol
    dT=abs(dlnR)/(B/(T+273.15)**2)
    r25=0.01/(B/(T+273.15)**2)
    print(f"T={T}: B+-1% -> +-{dT:.2f}K, R25 +-1% -> +-{r25:.2f}K, resistor 1% pullup -> +-{0.01*(10e3/(R(T,B)+10e3))/(B/(T+273.15)**2)*1:.2f}K approx")
# VBUS
print("\nVBUS divider")
k=5.6/105.6
print("ratio",k,"FS VBUS",3.3/k,"LSB mV at VBUS",LSB/k*1e3)
for vb in (9,12.6,25.2,30,48.4,60,62.3): print(vb, round(vb*k,3),"V",round(vb*k/LSB))
print("Rsrc kOhm",100*5.6/105.6, "tau us",100e3*5.6e3/105.6e3*1e-9*1e6)
# ratio tolerance (1%/1%)
print("ratio tol worst +-%.2f%%"%(100*(0.01+0.01*(100/105.6))))
print("COMP3 30V ->",30*k,"V ; DAC code",30*k/3.3*4096)
for sr in (0.05,0.17,0.5,1.0): print("VBUS slew V/us",sr,"overshoot from RC delay V",sr*5.3,"+comp 31ns")
# charge sharing
Cadc=5e-12
print("\nCharge sharing droop (Cadc 5pF) per 1.0V step prior sample")
for name,C,Rs in (("ISENSE 1nF/100R",1e-9,100),("VBUS 1nF/5.3k",1e-9,5.3e3),("NTC 100nF/5k",100e-9,5e3)):
    d=Cadc*1.0/C
    print(name,"droop mV per V step",d*1e3,"= LSB",d/LSB, "tau us",Rs*C*1e6)
    for fadc in (42.5e6,48.57e6):
      for cyc in (2.5,6.5,12.5,24.5,47.5,92.5,247.5):
        ts=cyc/fadc; res=d*math.exp(-ts/(Rs*C))/LSB
        if cyc in (2.5,12.5,92.5,247.5): print(f"   fadc {fadc/1e6:.2f}MHz Ts={cyc} ({ts*1e9:.0f}ns) residual {res:.2f} LSB per V step")
# CSA
print("\nCSA")
for I in (-70,-40,-20,0,20,40,70): print(I,"A -> SO",round(1.65-0.02*I,3),"V code",round((1.65-0.02*I)/LSB))
print("1LSB =",LSB/0.02*1e3,"mA")
# CSA step settle
print("\nSettling after step; tau from tSET 1.2us to 1% -> tau=",1.2/math.log(100),"us ; from UGB10MHz/40 -> tau=",1/(2*math.pi*10e6/40)*1e6,"us")
for tau in (1.2/math.log(100),1/(2*math.pi*10e6/40)):
  for step in (10,25,50):
    for t in (1.0,1.5,2.0):
        e=step*math.exp(-t/tau)
        print(f" tau={tau:.2f}us step {step}A t={t}us -> residual {e:.3f}A ({e/0.04:.1f}LSB)")
  for step in (50,):
    t=tau*math.log(step/0.04); print(f" tau={tau:.2f}us: to <1LSB(40mA) from {step}A step needs {t:.2f}us; to <0.5A needs {tau*math.log(step/0.5):.2f}us")
# duty limit
for f in (20e3,40e3):
    T=1/f
    for win in (3e-6,5e-6,6e-6,9.4e-6):
        print(f"fPWM {f/1e3:.0f}k window {win*1e6:.1f}us -> Dmax {100*(1-win/T):.1f}%")
# comp threshold budget
print("\nCOMP trip error budget at Itrip=40A (20mV/A):")
gainerr=0.03+0.01  # CSA + shunt
print(" gain CSA3%+shunt1% ->",40*gainerr,"A")
print(" COMP offset -9/+3mV ->",-9/20,3/20,"A ; ES0430 Rev Z/Y -20..+3mV ->",-20/20,"A")
print(" DAC unbuffered offset +-8mV +INL 4LSB(3.2mV)->",(8+3.2)/20,"A")
print(" CSA input offset +-4mV*40=160mV at SO ->",4e-3/0.5e-3,"A (uncalibrated)")
print(" ADC multi ET 7.1LSB ->",7.1*LSB/0.02,"A ; SNR 62.9dB rms noise mV",1.167/10**(62.9/20)*1e3,"-> mA",1.167/10**(62.9/20)/0.02*1e3)
