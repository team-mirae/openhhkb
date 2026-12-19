# Prior art for the RC1 (C1HJ) firmware: key sensing, Bluetooth module, fuel gauge

Research date: 2026-12-20. Read-only: web pages and GitHub (API, READMEs, file excerpts) only. No code copied; approaches are
described in my own words. "Opened" means I read the page or file text myself in this session. Dates are the GitHub
`pushed_at` of the repository unless stated. Licences are what GitHub's API or the repo's own files state; "none stated"
means no LICENSE file and no SPDX header was found in what I read (this is not permission to reuse).

## Summary

- **l3tnun/hhkb_hybrid** (QMK port for the HHKB Professional HYBRID, 2026-11-24) is the closest match to our RC1 found. The Hybrid is a
  Topre/PFU board with an STM32 (L072), one ADC pin fed through a multiplexed op-amp front end, a discharge pin, and an nRF52832
  Bluetooth module talking to the STM32 over SPI1. Its docs record the stock scan sequence, ADC settings, the SPI frame format and the
  power states. Mixed licence: MIT docs/code, but `matrix.c` is GPL-2.0-or-later and the built firmware is GPL-2.0 as a whole.
- **tomsmalley/custom-topre-guide** (MIT, 2017) gives the clearest written account of the physical sensing circuit: strobe line,
  per-read-line resistor to ground, analogue multiplexer, high-gain fast op-amp into an ADC, and a "drain" pin that shortens the relax time
  between keys. It matches the shape of our emulator observations (drive lines, mux, ADC, discharge control).
- **QMK `keyboards/cipulot/common/ec_switch_matrix.c`** (GPL, last touched 2024-10-28) is a working ADC-based EC scanner with **two
  analogue multiplexers, each with its own enable pin, plus shared select pins**, a peak-hold capacitor discharged through one GPIO, a
  fixed discharge wait, per-key noise floor sampling and bottoming calibration. The enable-pin plus shared-address layout matches our PC2/PC13 half-select
  plus PC14/PC0/PC1 address.
- **sekigon-gonnoc/ec-switch-scan-module** (2021) is the origin of the "discharge pin plus mux plus ADC" scheme used in QMK EC boards. No repo
  licence, but the file header carries a GPL notice (Copyright 2020 sekigon-gonnoc).
- **petejohanson/ec-support-zmk-module** (MIT per source SPDX header, 2025-06-16) is a Zephyr EC scan driver with explicit ADC settle time,
  warm-up, a discarded first sample, per-key calibration from low/high averages and a noise/SNR estimate. Useful as a model for an RTOS-style driver on an STM32.
- **hasu's HHKB documentation in tmk/tmk_keyboard** (GPL-2.0-or-later) shows the *other* Topre design: the HHKB Pro uses 74HC4051 / 74LS145 selectors and a
  TP1684 sensing ASIC with a comparator output (digital KEY state, hysteresis pin), not an ADC. This explains why the RC1 (ADC, per-key depth)
  is a different design.
- **Topre patents** US 9,979,392 B2, US 2017/0338816 A1 and US 10,671,183 B2 describe drive lines, a selected sensing line, peak hold plus A/D
  conversion, cross-key correction, and per-key threshold memory. That is the same architecture, and it is a useful independent confirmation of the emulator findings.
- **Protocol material for the stock USB side** (not sensing): st0nie/toprelinux (R2/R3 configuration protocol; licence none stated),
  ganondorofu/realforce-rc1-led (RC1 USB ID `0853:031B`, MIT), EthanRao1000/realforce_analog_inputs (GX1 raw analogue via HID, MIT).
- **MAX17055**: several MIT-licensed drivers exist; none verified on STM32 by me. No RC1-specific fuel-gauge source was found, and I found no public teardown that names
  the fuel gauge or sensing ICs on the RC1 board.

## Sensing implementations

Notation: "analogue" = ADC depth value per key; "comparator" = digital pass/fail from a threshold circuit.

### Analogue (ADC) designs

| Project | How it senses | Mux / front end | Discharge | Timing, calibration |
|---|---|---|---|---|
| **Cipulot QMK EC** (qmk_firmware `keyboards/cipulot/common`) | Drive one row line high, read the ADC while the peak-hold capacitor charges, then discharge. Analogue, 10-bit range used for thresholds. | Two analogue muxes (`AMUX_COUNT 2`), each with an enable pin, shared select pins; per-mux column channel tables. Mux part number not stated in the file I read. Peak-hold capacitor in the analogue path. | One GPIO (`DISCHARGE_PIN`), driven low to discharge, released (input or open-drain high) to charge. Fixed wait of 10 us in the example config (`DISCHARGE_TIME`). | Reads inside an atomic block; row driven low first "to avoid ghosting". Noise floor sampled 30 times at start (5 ms apart), live noise-floor re-baselining when a reading drops below the floor, bottoming reading per key stored in EEPROM, thresholds rescaled between floor and bottoming. Notes AVR is unsupported because of ADC quality; STM32 boards used. |
| **sekigon-gonnoc EC scan module** | Same scheme in its original, simpler form: select a mux channel, charge a row, one ADC read, discharge. Two thresholds (press 300, release 200 on a 0..1024 scale, defaults). | 8-way analogue mux plus an op-amp on a small module; 3 select pins. | One pin, output-low to discharge, input to charge. Module pin is named for "pulling charge out". | No calibration in this version; fixed hysteresis thresholds. |
| **tomsmalley/custom-topre-guide** and **tomsmalley/strobe** | Strobe a column from a digital pin; the selected read line shows a small pulse proportional to key capacitance divided by total line capacitance; amplify and read with the ADC. | Read lines pulled to ground by individual resistors, analogue mux, ~1 nF capacitor on the selected line, non-inverting amplifier with gain on the order of 200, a very fast op-amp (OPA350 named) because slower ones smear the pulse. | A "drain" pin through a small resistor grounds the read line right after the ADC capture, cutting the relax time from ~100 us to a few us. | Guide covers normalisation, noise floor, calibration and "handling the depths" (digital threshold vs analogue). strobe (Teensy) implements noise floor measurement and a basic calibration; no activation point adjustment yet. |
| **petejohanson/ec-support-zmk-module** | Strobe, wait a configurable ADC settle time, one ADC read per intersection with Zephyr's ADC API. | GPIO mux driver (`zmk_gpio_mux`) plus a kscan EC matrix driver; part numbers are board-specific (not read). | Configurable "matrix relax" delay; strobe unset after the read. | Start-up calibration: warm-up delay, one throwaway sample, low average and noise per intersection; then a high reading is taken, rejected if below half the ADC range, and an SNR estimate is derived. Per-key calibration structures and a shell to inspect them. |
| **l3tnun/hhkb_hybrid** (HHKB Hybrid, stock behaviour recovered by analysis) | One ADC pin, 12-bit, 1.5-cycle sample time, ADC left enabled. Per key: op-amp enable high, select mux halves and column, discharge pin high for a short wait, discharge low, drive row, short wait, one conversion. Press candidates are re-read after about 1 ms to confirm. | Op-amp power/enable pin (C7 in that board), two selector chips chosen by two pins, column select via GPIOB bits, separate "switch board power" pin always on. | Dedicated discharge pin (C8). | Full scan roughly every 11 ms on battery at 4 MHz and 16 ms on USB, per its notes. Calibration data in data EEPROM is read, not written. |
| **Topre patent family** (see Patents) | Drive line low-to-high pulse, multiplexer selects one sensing line, peak hold then A/D, or comparator against per-key threshold from memory. | Multiplexer plus peak-hold plus A/D (US 2017/0338816); or threshold memory plus D/A plus comparator (US 10,671,183). | Not a focus. | Cross-key voltage correction using stored readings of the same sensing line (US 9,979,392). |

Observations relevant to us:

1. Every ADC-based EC design converges on the same four elements: one-at-a-time drive line, analogue mux on the sense side, an
   amplifier or peak-hold stage, and a discharge control pin that clears the sense node before the next key. Our PA1/3/4/5/6/7 drive,
   PC14/PC0/PC1 address, PC2/PC13 half-select, PC3 (ADC1_IN4), PA0/PC4 discharge/reset is consistent with this family.
2. Settle and discharge timing is the main per-design tuning parameter: 10 us fixed (Cipulot example), a few us with a drain pin (Tom Smalley),
   and "tens of loop iterations" at low clock on the HHKB Hybrid. Our 2 ms full scan is slow compared with these, which suggests Topre does much
   more settling or averaging per key than hobby designs, or scans in bursts. Not verified.
3. Calibration approaches are per-key noise floor plus a bottoming reading (Cipulot), or low/high averages with SNR (ZMK module). Topre's own patents add
   cross-key correction on a shared sense line (US 9,979,392).
4. Open question none of these answer: how Topre derives its four APC steps (0.8 / 1.5 / 2.2 / 3.0 mm) from the ADC value (probably per-key
   thresholds from factory calibration in flash/EEPROM, as on the Hybrid).

### Comparator-based designs (not our case, for contrast)

- **tmk/tmk_keyboard `keyboard/hhkb`, `keyboard/fc660c`, `keyboard/fc980c`** (hasu): the HHKB Pro/Pro2 PCB uses a 74HC4051 for rows, a 74LS145 for
  columns and the TP1684 ASIC (undocumented) that outputs a key-pressed line with a hysteresis input. The firmware strobes, waits microseconds, and reads a digital pin, with
  the previous key state fed back to the ASIC. The FC660C controller doc lists the same TP1684 plus an I2C digital potentiometer (AD5258) for threshold setting. No depth, no ADC.
  Repos derived from these: tmk/HHKB_controller, evyd13/fc660c-controller (CC-BY-SA-4.0), wlhlm/fc980c-controller, 4pplet/SHKB.
- **Cipulot/HHKB and other alt controllers** reuse the comparator ASIC and add nothing for ADC sensing.

## RC1/Topre-specific material

- **l3tnun/hhkb_hybrid** (above): Topre-built HHKB Hybrid. Same vendor family; the MCU is an STM32L072, not our L433, but the front-end architecture and
  nRF-over-SPI design are directly comparable. Stock power states, EEPROM usage (keymap, calibration, boot flags), bootloader/app split and HID update path are documented.
- **TopreRT** (rocketman2654, AGPL-3.0, 2026-10-23): Windows toolkit that patches user-supplied stock firmware for R3S and HHKB Hybrid. Describes a "live sensor
  Observer". It patches vendor binaries rather than implementing sensing; I only read the README. AGPL, so ideas only.
- **st0nie/toprelinux** (none stated, 2026-09-03): documented HID configuration channel for R2 (command based) and R3/R4/X1 (memory-map based, 32-byte block reads and writes, 192-block ROM, keymaps in blocks 64..95),
  APC commands, battery/capability bitmap, full ROM dump. Says it is untested on real hardware. Relevant to RC1 only as a sibling protocol.
- **ganondorofu/realforce-rc1-led** (MIT, 2026-11-29): RC1 over USB, ID `0853:031B`, vendor commands for the status LED, RAM only. Confirms the RC1 speaks a vendor HID protocol; independent confirmation of the USB identity.
- **Cancer-of-Japan/FaKeFORCE-...-for-REALFORCE-RC1** (none stated, 2026-10-25): Windows app that reads analogue key depth from the RC1 and turns it into mouse control. The stock firmware
  therefore exposes per-key depth over USB on the RC1. I did not open the protocol details. Note the author says reverse engineering was AI assisted and unverified.
- **EthanRao1000/realforce_analog_inputs** (MIT, 2026-10-02) and **marcusenochs/realforce-analog** (none stated, 2026-10-25; R3SD11, own PROTOCOL.md): both read raw key-depth
  telemetry from stock R3-generation keyboards (GX1, R3S) by USB reverse engineering. Useful as **ground truth for validating our ADC readings** if the same depth report exists on the RC1.
- **4pplet/RF_R1_8-9Xu** (MIT, 2022): replacement PCB for Realforce R1 plates; STM32F401. Mechanical and EC front-end reference for a Realforce-compatible matrix, not RC1.
- **Teardowns**: KeebTalk "Realforce rc1 (c1hk13)" by techbeezin (2024-11-04) is a mechanical teardown: daughterboard with "an ARM chip", battery connector, integrated spacebar housings,
  PCB 29 x 12 cm. **No IC part numbers found.** For R3 Bluetooth boards, Mynavi (2022-05-13) identifies the main-board MCU as STM32L072RBT6 and the Bluetooth module as Taiyo Yuden EYSHCNZWZ (nRF52832 inside), and a Chinese
  HHKB Hybrid review (CSDN, republished 2024-09-01) says the key PCB has two TI ICs for capacitance conversion (part numbers not given). Both are secondary sources, ICs on those boards not independently checked.
  I found no public teardown naming the RC1's MCU, fuel gauge or sensing ICs.
- **Deskthority/Geekhack threads** referenced by the above (designing a custom Topre board T11734; hasu's HHKB thread geekhack topic 12047; Cipulot/Gondolindrim EC reference design): **not opened by me, unverified**.
  Microck/DeskthorityWiki-TopreECArchive (2025-07-26, no licence stated) is an archive of Topre/EC pages; not opened beyond its description.

## Bluetooth module and fuel gauge

- **Kaga FEI EC2832AA1/AA2**: official datasheet (Ver. 1.1, 2024-03-25) opened. Hybrid IC with Nordic nRF52832 (QFAA, 512 KB flash, 64 KB RAM), 9.6 x 12.9 x 2.0 mm, 47-pin LGA, SPI/UART/I2C/12-bit ADC available; AA1 and AA2 differ in chip revision and
  therefore in debug/program access method (their "Firmware Writing Manual" covers it). The datasheet is for the bare module: it contains **no Topre/PFU application protocol**. Source: kagafei.com datasheet PDF.
- **Protocol between the STM32 and an nRF52832 on a Topre/PFU board**: l3tnun/hhkb_hybrid docs `bluetooth-protocol.md`, `nrf-image.md`, `implementation.md` (not read in full by me). From `hardware.md` and `stm32-analysis.md` I read: STM32 is SPI1 **slave**
  (mode 3, 8-bit, PA15 NSS, PB3 SCK, PB4 MISO, PB5 MOSI), the nRF is master at about 125 kHz; a request pulse line (PB6) and an enable line (PD2); frames start `00 AA <cmd> ...`; nRF polls commands
  0x02 (keyboard/consumer report), 0x03 (control), 0x05 (battery), 0x06 (slot select). **This is the best public lead for our SPI1 link**; verify against our emulator trace before relying on it, since the RC1 module is not the same model as the Hybrid's.
- **PFU/HHKB Hybrid hardware** per the above Mynavi and CSDN pages: Taiyo Yuden EYSHCNZWZ, nRF52832 inside. Our RC1 uses Kaga FEI EC2832, so the module vendor differs while the SoC is the same.
- **MAX17055 drivers**: AwotG/Arduino-MAX17055_Driver (MIT, 2021), mikucukyilmaz/max17055-driver (MIT, 2023-10-04; C files `max17055.c/.h/_reg.h`), akkoyun/MAX17055 (MIT, 2026-05-11), yucandu/ModelGaugeM5 (MIT, 2026-11-08; MAX17055 and MAX17260),
  embedcod/MAX17055 (MIT, ESP-IDF, 2026-05-18), VRaktion/mbed-MAX17055 (none stated), Tinkerbug-Robotics/MAX17055_TR (GPL-3.0), ThingPulse/MAX17055-fuel-gauge (none stated). I confirmed
  the repository metadata and, for mikucukyilmaz, the file list; **I did not verify any of them on STM32 hardware or read their register sequences**. Analog Devices' MAX17055 datasheet and
  ModelGauge m5 EZ application notes are the authoritative references (not fetched in this session). Note the 0x36 address in our notes matches the 7-bit I2C address used by the MAX1705x family; I did not open a datasheet page to verify.
  Whether the RC1's gauge is truly a MAX17055 is an observation from our emulator, not confirmed by public teardown.

## Patents

All assignee TOPRE CORPORATION. Opened via USPTO full-text/Google Patents pages. Claim wording not reproduced beyond a phrase.

| Number | Title | Dates | What it covers | Relevance |
|---|---|---|---|---|
| US 9,979,392 B2 (also US 2017/0346488 A1) | Capacitive keyboard | filed 2015-11-27, priority JP 2014-264871, granted 2018-05-22; inventor Shigeki Minezaki | Drive lines pulsed low to high; sensing circuit selects one sensing line and detects its voltage; per-key storage of voltages and **correction of a pressed key's reading using the stored readings of other keys** on the same sensing line (multi-key accuracy). | High: explains why per-key readings need cross-key correction when many keys on a sense line are down. |
| US 2017/0338816 A1 | Capacitive keyboard | filed 2015-11-04, priority JP 2014-232584, published 2017-11-23; Minezaki | Same drive/sense matrix with a **peak hold circuit** on the sensing line output followed by multi-stage A/D conversion; detects which key and how far, plus speed. Grant status not checked. | High: matches mux plus peak-hold plus ADC. |
| US 10,671,183 B2 | Keyboard device | filed 2017-10-10, priority JP 2016-205083, granted 2020-06-02; Sato, Toyosawa | Per-key **threshold data in writable memory**, converted to analogue (D/A) and compared with the key-capacitance-derived voltage to decide press. | Medium: comparator plus per-key DAC threshold design, an alternative to ADC depth; may describe older Realforce (R2). |
| US 10,684,700 B2 | Keyboard threshold change apparatus and keyboard | priority JP 2016-208491, granted 2020-06-16; Toyosawa, Sato | Per-key ON thresholds changed from a PC, with key illumination showing the setting. | Medium: the APC-via-host model. |
| US 12,580,567 B2 | Key switch device and key switch control method | filed 2023-09-08, priority JP 2022-145313, granted 2026-03-17; Seiji Hiraki | Key outputs a signal proportional to pressing amount; A/D converts it; RAM stores **multiple operating points** for ON/OFF switching. | High: matches ADC depth plus RAM-held per-key actuation points. |
| US 12,632,126 B2 | Input device and control method | filed 2025-01-17, priority JP 2024-028514, granted 2026-05-19; Hiraki | ON-threshold and OFF-threshold (hysteresis) logic on detected press amount, to allow fast re-presses; mentions drive/sense lines and electrodes. | High: release/press hysteresis behaviour for rapid trigger-like features. |
| US 11,621,710 B2 (also US 2021/0159900 A1) | Capacitance switch | filed 2020-08-26, priority JP 2019-210973, granted 2023-04-04; Asano, Mitsumori | Mechanical: a moving member with two surfaces driven by central/peripheral projecting parts, giving two-stage capacitance change. | Low for firmware; context for the switch response curve. |
| US 4,772,874 (JPS60181815A) | Keyboard apparatus | filed 1987-12-07 (JP 1984-02-29), granted 1988-09-20; Hiroshi Hasegawa | Original capacitive keyboard: column drive, multiplexed row sense amp, pulse width proportional to key depth, double sampling for hysteresis. Expired. | Low: historical; shows the long lineage of drive/mux/sense. |

These patents are listed for understanding and attribution. This is not a freedom-to-operate opinion; the recent grants (2026) are in force. Anyone shipping firmware should have the claims reviewed before copying any specific correction or threshold scheme.

## Sources

| # | URL | Owner / author | Licence | Last update | Covers | Relevance |
|---|---|---|---|---|---|---|
| 1 | https://github.com/l3tnun/hhkb_hybrid | l3tnun | Mixed: MIT for SPDX-MIT files; `matrix.c` GPL-2.0-or-later; `mcuconf.h` Apache-2.0; built firmware GPL-2.0 (GitHub shows NOASSERTION) | 2026-11-24 | QMK port and reverse-engineering notes for HHKB Hybrid (STM32L072, nRF52832 over SPI): scan sequence, ADC config, power states, BT frame format. Note: the README says it was built with generative AI help. | **High**: nearest sibling hardware, readable notes. Verify claims on our own board. |
| 2 | https://github.com/tomsmalley/custom-topre-guide | Tom Smalley | MIT | 2017-02-09 | Circuit guide for custom Topre boards: strobe/read lines, mux, op-amp, drain pin, calibration, depth handling. | **High**: best explanation of the physical sensing method. |
| 3 | https://github.com/tomsmalley/strobe | Tom Smalley | none stated | 2016-07-06 | Teensy capacitive sensing firmware: noise floor, calibration, USB. | Medium: simple reference implementation. |
| 4 | https://github.com/qmk/qmk_firmware (`keyboards/cipulot/common/ec_switch_matrix.c`, `ec_board.c`, `via_ec.c`) | Cipulot, QMK contributors | GPL-2.0 (repo; file carries a GPL header, copyright 2023 Cipulot) | file last commit 2024-10-28; repo pushed 2026-12-19 | Two-AMUX EC scanner on STM32 boards, discharge, noise floor, bottoming calibration, rapid-trigger style modes. | **High**: closest open scanner structure for a 2-mux ADC design. GPL, so ideas only unless our licence allows. |
| 5 | https://github.com/sekigon-gonnoc/ec-switch-scan-module | sekigon-gonnoc | none stated for repo; `ec_switch_matrix.c` has a GPL v2-or-later notice (Copyright 2020 sekigon-gonnoc) | 2021-01-30 | Module with mux plus op-amp for EC scanning, QMK scan code. | Medium: origin of the QMK EC approach. |
| 6 | https://github.com/petejohanson/ec-support-zmk-module | Pete Johanson (Kan-Ru Chen copyright on the kscan driver) | MIT (SPDX header in `zmk_kscan_ec_matrix.c`; no repo LICENSE seen via API) | 2025-06-16 | Zephyr EC driver: settle time, calibration, SNR. | Medium: good model for calibration and timing instrumentation. |
| 7 | https://github.com/tmk/tmk_keyboard (`keyboard/hhkb`, `fc660c`, `fc980c`) | Jun Wako (hasu) | GPLv2 or later (README; some protocol files modified BSD) | 2026-08-05 | HHKB/FC660C alt controllers; comparator ASIC (TP1684), HC4051 / LS145. Doc files `HHKB.txt`, `Power.txt`. | Medium: shows the comparator design and the pin-level behaviour of the stock Topre ASIC; not ADC. |
| 8 | https://github.com/rocketman2654/TopreRT | rocketman2654 | AGPL-3.0 | 2026-10-23 | R3S/HHKB Hybrid firmware patch toolkit, sensor Observer. | Medium: shows what the stock firmware exposes; copyleft, do not reuse. |
| 9 | https://github.com/st0nie/toprelinux | st0nie | none stated | 2026-09-03 | R2/R3/R4/X1 USB configuration protocols and ROM layout. | Medium: sibling protocol for stock behaviour. |
| 10 | https://github.com/ganondorofu/realforce-rc1-led | ganondorofu | MIT | 2026-11-29 | RC1 USB ID `0853:031B`; vendor commands for the LED, RAM only. | Medium: RC1-specific USB confirmation. |
| 11 | https://github.com/Cancer-of-Japan/FaKeFORCE-Mouse-Mode-and-Caps-Lock-LED-for-REALFORCE-RC1 | Cancer-of-Japan | none stated | 2026-10-25 | RC1 analogue key-depth reading used for mouse mode. | Medium: indicates a depth report exists over USB on the RC1; AI-assisted, unverified. |
| 12 | https://github.com/EthanRao1000/realforce_analog_inputs | EthanRao1000 | MIT | 2026-10-02 | GX1 raw analogue values via HID (Wireshark RE). | Medium: ground truth for depth values. |
| 13 | https://github.com/marcusenochs/realforce-analog | marcusenochs | none stated | 2026-10-25 | R3SD11 key-depth telemetry bridge, PROTOCOL.md. | Medium: same, for R3S. |
| 14 | https://github.com/4pplet/RF_R1_8-9Xu | 4pplet | MIT | 2022-12-13 | Open PCB for Realforce R1 plates, STM32F401. | Low: Realforce-compatible EC PCB design. |
| 15 | https://github.com/4pplet/EC60, https://github.com/ramonimbao/EC87 | 4pplet, ramonimbao | MIT | 2022-08-15; 2022-04-21 | Open STM32 EC PCBs (F401, F411); EC87 notes a reworked analogue stage. | Low-Medium: hardware reference designs for the analogue front end. |
| 16 | https://github.com/thockco/qmk | thockco | GPL-2.0 | 2023-07-05 | QMK fork for Thock.co EC keyboards. | Low: another EC QMK variant (not opened beyond metadata). |
| 17 | https://github.com/aroum/dmk | aroum | MIT | 2026-12-19 | Modular keyboard firmware with FreeRTOS, analogue keyboards and rapid trigger tooling. | Low: possible structural model; I did not find EC-specific sensing in the README. |
| 18 | https://github.com/bsakatu/split_EC, https://github.com/ssbb/tako, https://github.com/grassfedreeve/katori | bsakatu, ssbb, grassfedreeve | MIT, MIT, CERN-OHL-S-2.0 | 2019-05-19, 2026-06-19, 2025-03-08 | Hobby EC builds (Realforce 23U conversion; ZMK/QMK EC split boards). | Low: not read in depth. |
| 19 | https://github.com/Microck/DeskthorityWiki-TopreECArchive | Microck | none stated | 2025-07-26 | Archive of Topre/EC wiki pages. | Low: unopened; pointer only. |
| 20 | https://www.kagafei.com/jp/products/wireless-modules/bluetooth/File/__icsFiles/afieldfile/2025/12/09/EC2832AA1_AA2_DataSheet_V1_1_20240325E.pdf | KAGA FEI Co., Ltd. | Proprietary datasheet (copyright KAGA FEI) | 2024-03-25 (doc), listed 2025-12-09 | EC2832 module (nRF52832). | Medium: confirms module facts only; no protocol. |
| 21 | https://www.keebtalk.com/t/realforce-rc1-c1hk13/21300 | techbeezin (KeebTalk) | none stated | 2024-11-04 | RC1 (C1HK13, ANSI) mechanical teardown. | Low: no part numbers. |
| 22 | https://www.keebtalk.com/t/realforce-r3-bluetooth-r3hc31-r3hd21-disassembly/17646 | techbeezin (KeebTalk) | none stated | 2022-07-14 | R3 Bluetooth disassembly. | Low: no IC identification in the text I read. |
| 23 | https://news.mynavi.jp/article/pebble_in_the_window-61 | Mynavi News | none stated | 2022-05-13 | R3HC22 main board: STM32L072RBT6 and Taiyo Yuden EYSHCNZWZ (nRF52832). | Medium: Topre BT board IC identification (R3, not RC1). |
| 24 | https://blog.csdn.net/weixin_39609953/article/details/111677429 | CSDN blog | none stated | 2024-09-01 (repost) | HHKB Hybrid teardown: STM32L072RBT6, EYSHCNZWZ, two TI conversion ICs on the key board. | Low: secondary source, TI part numbers not given. |
| 25 | https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9979392 (also 12580567, 12632126, 10671183, 10684700, 11621710, 20170338816) and https://patents.google.com/patent/US4772874A/en | USPTO / Google Patents | Public record | see table | Topre patents. | See Patents section. |
| 26 | https://github.com/AwotG/Arduino-MAX17055_Driver, https://github.com/mikucukyilmaz/max17055-driver, https://github.com/akkoyun/MAX17055, https://github.com/yucandu/ModelGaugeM5, https://github.com/embedcod/MAX17055 | various | MIT (all five per GitHub) | 2021-05-11; 2023-10-04; 2026-05-11; 2026-11-08; 2026-05-18 | MAX17055 driver libraries (Arduino, C, ESP-IDF). | Low-Medium: register sequence references; unverified on STM32. |

## Not verified

- hasu's geekhack and Deskthority threads, the Gondolindrim/Cipulot "standard" EC analogue circuit, and the parts used on Cipulot boards (mux and op-amp part numbers) were not opened.
- None of the GitHub projects was run, built or tested; behaviours are as described in their READMEs and the source excerpts I read.
- Which of the above RC1-specific USB projects use the same depth report format as the RC1 firmware is unknown.
- No public source was found for the RC1's STM32L433 pin usage, the fuel gauge part, or the RC1 SPI protocol.
