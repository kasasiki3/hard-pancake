import math
R=2.4e-3
print("--- Q7 損失 (Rds max 2.4mΩ, 係数 125℃=1.55, 150℃=1.8) と銅(VBUS1.567+GND0.765+J1→Q7 0.091=2.42mΩ, sim/run/rating/rot50_15_none.log)")
for ib in (10,12,15,20,26,30,35):
    print(" 電池電流 %2dA: Q7 %.2fW(125℃) %.2fW(150℃)  電池経路の銅 %.2fW  XT60接触(0.5mΩ×2) %.2fW"%(ib,ib**2*R*1.55,ib**2*R*1.8,ib**2*2.42e-3,ib**2*1.0e-3))
print("--- 電池電流（BLDC回転 変調率1・力率1）= 0.866×振幅")
for A in (13.7,19.1,30,40,50): print(" 振幅%.1fA → 電池電流 %.1fA"%(A,0.866*A))
print("--- スナバ 2.2nF×V²×f")
for V in (25.2,30):
    for f in (20e3,40e3): print(" V=%.1f f=%dkHz: %.0f mW/個"%(V,f/1e3,2.2e-9*V*V*f*1e3))
print("--- 1206 0.25W(70℃まで定格→155℃で0と仮定: FOJAN資料は未確認) のディレーティング")
for T in (100,110,125): print(" 基板%d℃: 許容 %.0f mW"%(T,250*(155-T)/85))
print("--- ゲート抵抗 4.7Ω: 1個あたり(充電60mA/放電120mA, Qg=52nC)")
q=52e-9
e=(0.06**2*4.7*q/0.06)+(0.12**2*4.7*q/0.12); print(" 1サイクル %.1f nJ ×20kHz = %.2f mW"%(e*1e9,e*20e3*1e3))
print("--- DRV8323R 内部損失の概算 (VM=25.2V, 20kHz/40kHz)")
for f in (20e3,40e3):
    ig=3*52e-9*f   # 高側側/低側側それぞれの平均ゲート電流
    p_q=25.2*10.5e-3; p_ls=(25.2-11)*ig; p_cp=25.2*2*ig - 11*ig  # 倍圧: 入力≈2×出力電流
    pb=(0.3*5)*(1/0.85-1)  # 5V 0.3A 効率85%
    print(" f=%dkHz: 静止 %.2fW + 低側LDO %.2fW + CP損失 %.2fW + 降圧(5V0.3A,η85%%) %.2fW = %.2fW → θJA26.6で +%.0fK"%(f/1e3,p_q,p_ls,p_cp,pb,p_q+p_ls+p_cp+pb,26.6*(p_q+p_ls+p_cp+pb)))
print("--- RT9013 (θJA 250℃/W, PD max 0.4W@25℃)  VINはBAT54C経由 5V-0.5V")
for I in (0.06,0.1,0.15,0.2):
    P=(4.5-3.3)*I; print(" 3.3V負荷%.0fmA: LDO %.2fW → +%.0fK、BAT54C %.0fmW"%(I*1e3,P,250*P,0.5*I*1e3))
print("--- L78M05 (θJA 100℃/W DPAK, ISO1044 ICC2: 平均30〜優性70mA)")
for I in (0.03,0.07):
  for V in (12,14): print(" Vbus=%dV ICC2=%.0fmA: %.2fW → +%.0fK"%(V,I*1e3,(V-5)*I,100*(V-5)*I))
print("--- シャント 0.5mΩ（3W@70℃、170℃で0）")
for I,D in ((15,1),(30,1),(40,0.5),(50,0.5)):
    print(" %gA(通電率%.1f): %.2fW"%(I,D,I*I*0.5e-3*D))
print("--- 電解リップル 735 D別 I√(D(1-D))")
for D in (0.5,0.8,0.95): print(" D=%.2f: %.2f×I"%(D,math.sqrt(D*(1-D))))
