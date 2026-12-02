# BOM

インチ表記。抵抗は指定がなければ0402 1%、指定のないコンデンサはX7R。

表面実装部品は全てJLCで実装し、コネクタだけ自分で手はんだする（2026-11-26）。裏面には部品を置かない。

## JLCで実装

| 部品 | 数量 |
|---|---|
| STM32G474CBT6（C730123） | 1 |
| NTMFS5C628NLT1G（onsemi純正、C145537。Q1〜Q6、逆接保護のQ7） | 7 |
| DRV8323RHRGZR | 1 |
| ISO1044BDR（絶縁CAN FDトランシーバ、TI、C2878225） | 1 |
| L78M05ABDT-TR（CAN側5V、バスの12Vから、DPAK、Basic、C58069） | 1 |
| X322516MLB4SI（16MHz水晶、YXC、Basic、C13738） | 1 |
| TS-1187A-B-A-B（リセットボタン） | 1 |
| BAT54C | 1 |
| SRV05-4-P-T7（エンコーダのESD、C85364） | 2 |
| C 10µF 50V X5R 1206 | 1 |
| C 47nF 50V 0603 | 1 |
| C 100nF 100V 0805 | 4 |
| C 22µF 25V X5R 1206 | 1 |
| C 10µF 25V X5R 0805 | 1 |
| C 4.7µF 16V X5R 0603 | 1 |
| C 1µF 50V X5R 0603 | 9 |
| C 1µF 100V X7R 0805（C45〜C47・並列のC60〜C62、YAGEO、Extended、C5370002） | 6 |
| C 100nF 50V 0402 | 14 |
| C 1nF 50V 0402 | 4 |
| C 4.7nF 50V 0402 | 1 |
| C 2.2nF 100V X7R 0603（スナバ、YAGEO、Extended、C113804） | 6 |
| C 10pF 50V C0G 0402 | 2 |
| R 100Ω | 9 |
| R 120Ω | 4 |
| R 1kΩ | 2 |
| R 5.6kΩ | 1 |
| R 10kΩ | 8 |
| R 18kΩ | 1 |
| R 75kΩ（IDRIVE・VDS） | 2 |
| R 100kΩ（R1・R9・nSHDNのR39・逆接保護のゲートR40） | 4 |
| R 2.2Ω 1206 0.25W（スナバ、FOJAN、Extended、C2907376） | 6 |
| R 4.7Ω 0603（ゲートの直列抵抗 R44〜R49、UNI-ROYAL 0603WAF470KT5E、Basic、C23164） | 6 |
| LED 0603 | 2 |
| ハイブリッド電解コンデンサ 82µF 63V 135℃（日本ケミコン HHXF630ARA820MJA0G、C20233763） | 3 |
| C 2.2µF 100V X7R 1210（CCTC、C5449052） | 4 |
| RLM25FEGMR50M（0.5mΩ 2512） | 3 |
| SWPA6045S220MT（22µH） | 1 |
| SMBJ30A（hongjiacheng、Preferred、C19077584） | 1 |
| SS16（SMA、hongjiacheng、Preferred、C18199176） | 1 |
| ESDCAN24-2BLY | 1 |
| RT9013-33GB | 1 |
| SN74LVC1G17DBVR（エンコーダ2用バッファ、UMW、Extended、C7394021） | 3 |
| RB160M-30（GLx–PGNDのショットキー、宏嘉诚（R+O）、Preferred、C7502715） | 3 |
| BZT52C12（逆接保護のゲートのツェナー 12V、SOD-123、Preferred、C19077410） | 1 |
| NCP18XH103F03RB（NTC 10kΩ） | 3 |

## 手はんだ

| 部品                                                 | 数量  |
| -------------------------------------------------- | --- |
| XT60PW-M（電源入力）                                     | 1   |
| R-RJ45R08P-A004（RJ45）                              | 2   |
| B5B-PH-K-S（SWD、JST PH 5ピン）                         | 1   |
| B06B-XASK-1 / A2508WV-6P（エンコーダ、JST XA 6ピン、C225449） | 2   |
| ピンヘッダ 2.54mm 1×2（CAN終端 JP1・JP2、C124375） | 2   |
| ピンヘッダ 2.54mm 1×3（CAN1/CAN2切替 JP3・JP4、C49257） | 2   |
| ジャンパピン 2.54mm（C100114、基板の部品ではない） | 4   |
