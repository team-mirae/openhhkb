# REALFORCE RC1: regulatory filings, teardown and hardware evidence

Research date: 2026-12-10. Read-only web research. Each line gives the claim, the source, and whether the source **states** it or it is my **inference**.

Model numbers, stated by the official series page (https://www.realforce.co.jp/products/series_rc1.html):
- JIS: C1HJ11 (black 45 g), C1HJ13 (black 30 g), C1HJ21 (white 45 g), C1HJ23 (white 30 g), C1HJ51 / C1HJ53 (Ivory Limited Edition 45 g / 30 g).
- US: C1HK11, C1HK13, C1HK21, C1HK23.

## 1. Regulatory filings (FCC / 技適 / KC / CE)

- **No FCC ID was found for the RC1, the R3, or any Topre keyboard, and no Topre FCC grantee code was found.**
  - Searched: web searches for "Topre FCC ID", "fccid.io Topre Corporation", "Topre Corporation grantee" (limited to fccid.io, fcc.report and fcc.gov), "Realforce FCC ID", and "Topre FCC grantee code R3HC".
  - The only Topre FCC hit was an unrelated land-mobile radio licence held by Topre America Corporation (https://wireless2.fcc.gov/UlsApp/UlsSearch/license.jsp?licKey=3392921). That is stated by the source; that it is unrelated is my inference.
  - I could not query fccid.io directly: this environment's proxy blocks that host. fcc.report's company page returned an error.
  - **Inference:** Topre may ship a pre-certified Bluetooth module and carry a "Contains FCC ID" under the module maker's grantee code. This is unconfirmed. Reading the label on the underside of a US unit (C1HK) would settle it.
- **The eBay listing for a C1HK11 transcribes no FCC ID.** It describes a white rear label with the model, serial number and "Made in Japan"; UPC 4560299343210. Stated: https://www.ebay.com/itm/306052586916
- **Update 2026-12-19: the RC1's 技適 number is on its underside label, and it belongs to the Kaga FEI EC2832 (nRF52832) module, the same Bluetooth module as the HHKB Hybrid.**
  - The label photo of the owner's C1HJ53 (regulatory model C1HJ) shows a giteki mark with `005-103090`. Stated by the label.
  - In the MIC giteki database (searched via giteki.lang-ship.com), 005-103090 is a 工事設計認証 to 加賀FEI株式会社, 2.4 GHz band, model **EC2832**, with entries dated 2022-08-05 and 2023-10-20. Stated by the database.
  - [I] Topre puts the module maker's certification on the label instead of certifying the keyboard itself. That would explain why no Topre-held 技適 number exists for the RC1. Topre's own registrations are older BPM730-series filings from 2014–2015.
  - Photos (git-ignored): `firmware/manuals/photos/20261219_203334.jpg` (label) and `20261219_2034{40,52}.jpg` (printed manual).
- **Earlier result (before the label was read): no 技適 / TELEC number for the RC1 was found.** Searched "REALFORCE RC1 技適 認証番号", "東プレ株式会社 工事設計認証", and "REALFORCE R3 技適 番号". Retailer spec tables (Bic Camera, kakaku) list no certification.
- **No KC number was found.** Two Korean reviews of units supplied by Leopold, the Korean distributor, give no KC number: https://quasarzone.com/bbs/qc_user/views/147501 and https://www.inven.co.kr/board/it/2630/18901
- **No EU CE declaration of conformity was found.**
- **The manuals.plus "manual" for C1HK11 has no regulatory statements** (https://manuals.plus/asin/B0DH88ZX26.pdf). **Inference:** this document looks auto-generated rather than Topre's. It calls the board "75%" and describes pairing differently from PC Watch, so treat it as low-confidence.
- **No filing internal photos are available.** None were found.

## 2. Teardowns and disassembly

### Mynavi teardown (most detailed)

Shiota Shinji, "窓辺の小石 190", 2024-11-01, unit C1HJ13: https://news.mynavi.jp/article/pebble_in_the_window-190/

- **Main MCU: STMicroelectronics STM32L433RCT6** (Cortex-M4, 80 MHz, 256 KB flash). It sits in the centre of the control board. Stated, in the caption of photo 02.
- **Bluetooth: a separate shielded module.** The caption calls it a "Bluetoothモジュール" (metal can, top-left of the control board) and gives no maker or part number. Stated.
  - **Inference:** an STM32L433 has no radio, so BLE runs on a separate module, probably over UART or SPI. Its chip (e.g. a Nordic nRF52) is unconfirmed.
- **Board layout:**
  - USB-C receptacle mounted directly on the control board. Stated.
  - Matrix connector on the left-centre of the control board. Stated.
  - Power switch and battery connector on the right edge. Stated.
  - Two unpopulated or unused connectors that the author guesses carry USB signals, possibly for maintenance. Stated as the author's guess.
- **Keyboard matrix board:** a separate board with **three dedicated ICs for capacitive sensing**, not identified, and an unexplained button on its left side. Stated.
- **Back cover:** honeycomb structure, for weight saving. Opening it voids the warranty. Stated.
- **Battery:** built-in Li-ion, to the right of the control board, stuck to the cover and padded with black sponge. Stated.
- **Keycaps:** "キートップはこれまでのものと共通", i.e. the key tops are shared with earlier models. Stated.

### KeebTalk teardown

techbeezin, 2024-11-04, US unit C1HK13: https://www.keebtalk.com/t/realforce-rc1-c1hk13/21300

- **Main PCB is about 29 × 12 cm.** Stated.
- **The daughterboard is "powered by an ARM chip."** It mates to the main PCB by plug and socket and is held by four corner screws, similar to the REALFORCE 23U. Stated. This is consistent with the STM32 above (my inference).
- **Battery: 720 mAh**, in impact-resistant foam. Stated.
- **Power switch:** a side switch wired to the daughterboard enables Bluetooth. Stated.
  - The author assumes a switch on the right of the PCB is a reset switch. That is the author's guess.
- **No separate plate.** The top case is integrated, with the spacebar and stabiliser housings moulded in, and has a hex-pattern underside. Stated.
- **Opening the case:** remove the feet, then two large screws at the top and two small ones at the bottom. Stated.
- **Domes:** Topre domes. The odd-shaped domes are similar to the GX1's. Domes near the posts need modification to swap. Stated.
- **Stabilisers:** purple 2u sliders. Stated in a reply by dejusk.
  - The R4 teardown says only the RC1 has the purple 2u sliders: https://www.keebtalk.com/t/realforce-r4-r4hd11-teardown/23658 (stated).
- **Layout:** 2u left Shift, 1.5u modifiers. JIS and ANSI use separate PCBs (stated by insolentpotato).
- **Battery removed:** Bluetooth stops working, and the Realforce Connect heat map resets when USB is unplugged. Stated, 2025-02-14.
- **Status LED:** a red LED blinks about every 10 s. Stated.

### Case, plate and feet (Korean review)

https://www.inven.co.kr/board/it/2630/18901

- The top housing and reinforcement plate are one injection-moulded plastic part. Stated.
- The plastic housing has a built-in slope, and the board has a one-step flip foot. Stated.
- **Feet:** rubber feet at four corners and a single-position tilt stand. Stated by PC Watch: https://pc.watch.impress.co.jp/docs/column/hothot/1640715.html

### Switches

- **Type:** Topre electrostatic capacitive, non-contact. Stated: https://www.realforce.co.jp/products/series_rc1.html
- **Weight:** 30 g or 45 g. Stated, same page.
- **Silent:** yes, Topre's "静音スイッチ". Stated, same page.
- **APC:** per key at 0.8 / 1.5 / 2.2 / 3.0 mm. Stated, same page.
- **Travel and life:** 4.0 mm travel, over 100 million presses. Stated: https://gdm.or.jp/pressrelease/2024/1011/558549
- **Feel:** the 45 g version is tactile and the 30 g version is linear. Stated: https://pc.watch.impress.co.jp/docs/column/hothot/1640715.html
- **Not hot-swappable.** Stated: https://labmemo.com/?p=58568

### Keycaps

- **Material and profile:** PBT, dye-sublimated, step-sculptured. Stated: https://gdm.or.jp/pressrelease/2024/1011/558549, https://www.biccamera.com/bc/item/13803648/ and https://www.inven.co.kr/board/it/2630/18901 (which calls the profile "Stepped Sculpture 2").
- **Stem: Topre stem, not Cherry MX.**
  - The RC1 replacement keycap sets (RF-M13xxU) are listed as "Stem type: Topre". Stated: https://mechanicalkeyboards.com/products/topre-realforce-rc1-keycap-set
  - **Inference:** the RC1 does not use the GX1's MX-cross sliders. KeebTalk replies discuss MX inserts as a mod.
- **Cross-model fit:** a reviewer used REALFORCE SA for Mac modifiers on the RC1 and notes the fit is not guaranteed. Stated: https://k-tai.watch.impress.co.jp/docs/column/stapa/1653235.html

### Physical

- **Size and weight:** 295 × 130 × 39 mm, 600 g. Stated: https://gdm.or.jp/pressrelease/2024/1011/558549 and https://kakaku.com/item/K0001764582/spec/
- **Cable:** 1.8 m USB-C cable. Stated, same sources.

### Battery

- **720 mAh lithium-polymer, built in; about 4 h to full charge; about 1 month per charge.** Stated: https://quasarzone.com/bbs/qc_user/views/147501 and https://www.inven.co.kr/board/it/2630/18901
- **Not AA cells.** The R3 uses AA cells; the RC1 does not.

### Not found

- PCB revision or board numbers.
- Part numbers for the three sensing ICs.
- Battery connector type.
- Screw sizes.
- Any RC1 teardown on deskthority, geekhack, reddit or YouTube. Searches returned none.

## 3. Bluetooth

- **Version:** Bluetooth 5.0. Stated: https://www.biccamera.com/bc/item/13803648/ and https://pc.watch.impress.co.jp/docs/column/hothot/1640715.html
- **Pairing:** up to 4 Bluetooth devices, plus 1 over USB, so 5 in total.
  - Stated: https://gdm.or.jp/pressrelease/2024/1011/558549 and https://www.realforce.co.jp/products/series_rc1.html
  - Pairing uses Fn+P, then Fn+1 to Fn+4. Stated: https://pc.watch.impress.co.jp/docs/column/hothot/1640715.html
- **Rollover:** N-key rollover is limited over Bluetooth and on Mac. Stated: https://www.realforce.co.jp/products/series_rc1.html
- **Bluetooth chip:** unidentified. It is a shielded module; see section 2.

## 4. Custom firmware and reverse engineering (RC1 and relatives)

### RC1

- **USB VID:PID 0853:031B (wired).** Stated: https://github.com/ganondorofu/realforce-rc1-led
- **Vendor HID interface** (from the same repo):
  - Interface MI_02, Usage Page 0xFF00, 64-byte reports.
  - Request header `AA AA` + cmd + flag + len + data; reply header `55 55`.
  - LED command `0xA1`, mask bits blue/green/red, RAM-only.
  - The repo cites prior work: "FaKeFORCE" (RC1) and "toprelinux" (R3 command set `0xC0`–`0xC4`). I could not find either project.
- **Official firmware:**
  - A0.11 (2024-12-19), files `C1HJ_verA011.rfb` and `C1HK_verA011.rfb`. Stated: https://realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A011
  - A0.12 (2025-02-14) is the latest listed. Stated: https://www.realforce.co.jp/en/support/download/keyboard_win.html
  - No separate Bluetooth firmware is mentioned.
- **No QMK, ZMK or open-firmware port for the RC1 was found.**

### R3 (not RC1)

- **Bluetooth and power:** Bluetooth 5.0, up to 4 devices, two AA cells. Stated: https://www.itmedia.co.jp/pcuser/articles/2110/26/news071.html
- **Construction (Bluetooth models R3HC31 / R3HD21):**
  - Metal plate, 15 silver and 22 black screws, and a warranty sticker over one screw. Stated: https://www.keebtalk.com/t/realforce-r3-bluetooth-r3hc31-r3hd21-disassembly/17646
  - Topre sliders. Stated, same thread.
  - **No MCU or Bluetooth module identification for the R3 was found.**
- **R3S (wired):**
  - The R3SB uses an STM32 and can be recovered through STM32 ROM DFU. Its vendor command `E0` is RebootForUpdate, and its firmware files are `.rfb`. Stated: https://github.com/rocketman2654/TopreRT
  - R3S USB PID is 0x0313 (Linux NKRO patch). Stated: https://lists.openwall.net/linux-kernel/2025/01/29/43
  - R2 and R3S share a 5-pin JST connector and screw layout. Stated: https://www.keebtalk.com/t/realforce-r3s-r3sc41-disassembly/17797
- **Linux `hid-topre` driver:** it originally fixed only the R2 report descriptor. The RC1 is not in it. Stated: https://git.zx2c4.com/linux-dev/tree/drivers/hid/hid-topre.c
- **R4 (2025):** three AAA cells and a capacitive proximity wake wire. Stated: https://www.keebtalk.com/t/realforce-r4-r4hd11-teardown/23658
- **Other projects:**
  - GX1 raw analogue demo: https://github.com/EthanRao1000/realforce_analog_inputs (listing only; README not read).
  - R3SD11 telemetry bridge: https://github.com/marcusenochs/realforce-analog (listing only).
  - macOS HID tool, now on Codeberg: https://github.com/q-p/RealforceControl
  - Open replacement PCB for the R1 family: https://github.com/4pplet/RF_R1_8-9Xu (listing only).

### Not found

- Any QMK or nRF52 port for the R3 or RC1.
- Any Bluetooth chip identification for any Topre Bluetooth model.
- The FCC ID or grantee code.
- 技適, KC or CE numbers.
