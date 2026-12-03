import math
print("== 5V buck (DRV8323RH internal LMR16006X) ==")
R9,R10=100e3,18e3
for tag,vfb,k in (("min",0.747,-1),("typ",0.765,0),("max",0.782,+1)):
    # 1% resistor: worst ratio
    r9=R9*(1+0.01*k); r10=R10*(1-0.01*k)
    print(" Vout %s = %.3f V"%(tag,vfb*(1+r9/r10)))
fsw=700e3
for L,tag in ((22e-6,"22uH nom"),(17.6e-6,"-20%")):
  for vin in (12,25.2,30,48.4):
    vo=5.0
    dI=vo*(1-vo/vin)/(L*fsw)
    print(" L=%s Vin=%.1f  ripple pp=%.3f A  Ipk@0.6A=%.2f A  Ipk@0.15A=%.2f A  D=%.3f ton=%.0f ns"%(tag,vin,dI,0.6+dI/2,0.15+dI/2,vo/vin,vo/vin/fsw*1e9))
print(" CCM boundary Iout at 25.2V (22uH): %.3f A"%(0.5*5*(1-5/25.2)/(22e-6*fsw)))
# output cap
for C in (15e-6,10e-6):
    dI=5*(1-5/30)/(22e-6*fsw)
    print(" Cout=%.0fuF  Vripple(cap only)=%.1f mV  droop for 0.57A step over 2 clk=%.0f mV"%(C*1e6,dI/(8*fsw*C)*1e3,0.57*2/fsw/C*1e3))
print(" Eq6 min C for 3%% overshoot 0.6->0.03A: L*(Ioh^2-Iol^2)/(Vf^2-Vi^2)=%.1f uF"%(22e-6*(0.36-0.0009)/(5.15**2-5**2)*1e6))
print("== 3.3V budget (worst-case, mA) ==")
loads={"STM32G474 170MHz (G431 DS12589 Table 21 max125C 34 + margin)":45,"ISO1044 ICC1 (Table 6.9 max dominant)":3.5,"DRV8323 VREF pin IVREF max (Table 7.5)":3.0,"ENC1 3.3V encoder (assume MT6701-class, UNVERIFIED)":20,"LED x2 (1k, Vf~2V)":2.6,"NTC dividers x3 (NTC 1k hot)":0.9,"nFAULT pullup":0.33,"LVC1G17 x3, SRV05-4 x2 leak":0.05}
typ=0
tot=sum(loads.values())
for k,v in loads.items(): print("  %-70s %6.2f"%(k,v))
print("  total worst = %.1f mA (typ approx 26+2.7+2+15+2.6+0.9+0.3 = %.1f)"%(tot,26+2.7+2+15+2.6+0.9+0.3))
for I in (0.05,0.0764,0.1,0.15):
    for vin5 in (4.815,5.015,5.214):
        vf=0.8*(I/0.1)**0.5 if I>0.1 else 0.8*(I/0.1)**0.5
        vf=min(vf,0.9)
        vin=vin5-vf
        pd=(vin-3.3)*I+vin*50e-6
        print("  I=%.0fmA Vin5=%.2f Vf(worst scaled)=%.2f LDO in=%.2f headroom=%.2f V  Pd=%.0f mW  dTj(250C/W)=%.0f C"%(I*1e3,vin5,vf,vin,vin-3.3,pd*1e3,pd*250))
print("  BAT54C Pd @76mA,Vf0.5 = %.0f mW ; IF util = %.0f %% of 200mA"%(76e-3*0.5*1e3,76/200*100))
print("== 5V rail total ==")
i5=76+20+1.5+0.05
print("  3.3V LDO load 76 + ENC2 20 (assume) + R41-43 1.5 + FB divider 0.04 = %.0f mA of 600 mA (%.0f%%)"%(i5,i5/6))
print("== L78M05 (U10) thermal ==")
for vb in (12.0,12.6,14.0):
  for I,tag in ((0.036,"avg 36mA(typ,60ohm bus,50% dom)"),(0.075,"max dominant 70mA+5"),):
    Id=0.006
    P=(vb-5)*I+vb*Id
    print("  Vbus=%.1f %s  P=%.2f W  dTj(RthJA 100C/W)=%.0f C  Ta_max(Tj125)=%.0f C"%(vb,tag,P,P*100,125-P*100))
print("== TVS (generic SMBJ30A: VRWM30 VBR33.3-36.8 Vc48.4@12.4A) ==")
Rd=(48.4-35.0)/12.4
print("  est dyn R=%.2f ohm ; I at Vc=55V: %.0f A ; at 60V: %.0f A ; Vc at 30A: %.0f V"%(Rd,(55-35)/Rd,(60-35)/Rd,35+30*Rd))
C=3*82e-6+10e-6
for L,I in ((50e-6,30),(50e-6,40),(100e-6,40)):
    E=0.5*L*I*I
    for v0 in (28,30):
        v=math.sqrt(v0**2+2*E/C)
        print("  regen cutoff: L=%.0fuH I=%dA E=%.0f mJ  V0=%d -> Vpk=%.1f V"%(L*1e6,I,E*1e3,v0,v))
print("  dV/dt at 30A into %.0f uF = %.2f V/us ; time from 30V to 33.3V = %.0f us"%(C*1e6,30/C/1e6,3.3/(30/C)*1e6))
print("== Q7 gate RC ==")
tau=100e3*3600e-12
for vth in (1.2,2.0):
    print("  Vth=%.1f: t=%.0f us after VBUS step to 25.2V (zener 12V not yet conducting) (tau=%.0f us)"%(vth,-tau*math.log(1-vth/25.2)*1e6,tau*1e6))
