# REALFORCE RC1: specs, features and reviews (source-cited)

Compiled 2026-12-10. Legend: **[S]** = the cited source states it; **[I]** = my inference; **[C]** = sources conflict.
"Official" = realforce.co.jp / Topre press release. Fetches were made through a text-extraction tool, so a few quotes are paraphrased translations; Japanese terms are quoted where they were returned verbatim.

Sources not readable from this environment (blocked or rate-limited): the official manual PDF `https://www.realforce.co.jp/support/manual/data/C1HJ11.pdf` (URL confirmed via a Mastodon post, but the fetch failed), `https://www.realforce.co.jp/support/download/` (JP download page), the REALFORCE Zendesk FAQ (`realforcesupport.zendesk.com`, e.g. 機能キー / ペアリングができない articles), PR TIMES spec sheet PDF, the official EN per-SKU page `/en/products/C1HK11/`, and the GitHub repo's `docs/PROTOCOL.md`. Everything about the manual below comes from the official HTML software/device guide, reviewers quoting the manual, or a third-party manual transcription.

---

## 1. Official sources

### 1.1 Product pages

| Page | URL |
|---|---|
| JP series page "プロのためのコンパクトキーボード" | https://www.realforce.co.jp/products/series_rc1.html |
| EN series page (US layout only) | https://www.realforce.co.jp/en/products/series_rc1.html |
| JP per-SKU pages | https://www.realforce.co.jp/products/C1HJ11/ (pattern `/products/<SKU>/`) |
| Product video | https://www.realforce.co.jp/products/images/vid_RC1_master.mp4 |

### 1.2 Model numbers / SKUs [S]

Source: JP series page (lineup), 2024-10-11 press release, 2025-01-24 white press release, 2026-03-13 ivory release (via GDM).

| SKU | Layout | Keys | Weight (押下荷重) | Body / keycaps | Launch | Source |
|---|---|---|---|---|---|---|
| C1HJ11 | 日本語 (JIS), kana legends | 82 | 45 g | Black body; dark grey / light grey caps (ブラック; ダークグレー／ライトグレー) | 2024-10-18 | press release 20241011; C1HJ11 page |
| C1HJ13 | JIS | 82 | 30 g | Black | 2024-10-18 | same |
| C1HK11 | 英語 (US/ANSI) | 78 | 45 g | Black | 2024-10-18 | same; C1HK11 page |
| C1HK13 | US | 78 | 30 g | Black | 2024-10-18 | same |
| C1HJ21 | JIS | 82 | 45 g | スーパーホワイト body and caps | 2025-02-14 (pre-order 2025-01-24) | https://realforce.co.jp/news/20250124/20250124_REALFORCE_White_Ver_RC1_GX1_rls.pdf |
| C1HJ23 | JIS | 82 | 30 g | Super White | 2025-02-14 | same |
| C1HK21 | US | 78 | 45 g | Super White | 2025-02-14 | same |
| C1HK23 | US | 78 | 30 g | Super White | 2025-02-14 | same |
| C1HJ51 | JIS | 82 | 45 g | アイボリー body; アイボリー／グレー caps ("Ivory Limited Edition") | 2026-03-16 | C1HJ51 page; GDM https://www.gdm.or.jp/pressrelease/2026/0313/626470 |
| C1HJ53 | JIS | 82 | 30 g | Ivory Limited Edition | 2026-03-16 | GDM 2026-03-13 |

- The EN series page lists only C1HK11/13/21/23 [S] (https://www.realforce.co.jp/en/products/series_rc1.html). Ivory is JIS-only [S per GDM; I that no US ivory exists, since none is listed].
- US retailer SKUs: RF-C1HK11/13/21/23; FCC ID listed as "R-R-Tpr-C1H" by the retailer [S] (https://mechanicalkeyboards.com/products/topre-realforce-rc1-75-bluetooth-keyboard). That string looks like a Japanese MIC/TELEC-style code rather than an FCC ID [I].
- Third-party special edition: "REALFORCE RC1 Limited Edition" for Ichitaro 40th anniversary (JustSystems × Topre, Just MyShop), ¥43,780 (¥39,899 for owners of listed products), bonus red/grey keycaps [S] (PC Watch 2024-12-09, https://pc.watch.impress.co.jp/docs/news/1646025.html). The extracted article text also gave "455 × 142 × 30 mm, 1.4 kg", which matches a full-size R3, not an RC1; treat as an error in the article or the extraction [I].

### 1.3 Spec table (official per-SKU pages + press releases)

Source unless noted: C1HJ11 page https://www.realforce.co.jp/products/C1HJ11/ and press release https://realforce.co.jp/news/20241011/20241011_REALFORCE_RC1_rls.pdf.

| Item (JP label) | Value | Notes |
|---|---|---|
| キー配列 / キー数 | JIS 82 keys; US 78 keys [S] | |
| スイッチ | 東プレスイッチ（静電容量無接点方式）, silent (静音) [S] | Made in Sagamihara [S, press release] |
| キー荷重 | 45 g or 30 g [S] | "キースイッチの荷重は若干の誤差が発生する場合があります" [S] |
| キーストローク | 4.0 mm [S] | |
| キーピッチ | 19.05 mm [S, white press release; kakaku] | |
| APC | 0.8 / 1.5 / 2.2 / 3.0 mm, per key [S, series page] ; 0.8–3.0 mm in 0.1 mm steps via software [S, ASCII, software guide, reviewers] | See 1.6 |
| キー構造 | ステップスカルプチャー [S] | |
| キーキャップ | PBT, 昇華印刷 (dye-sub) [S] | JIS: かな有り; US: none [S] |
| Nキーロールオーバー | Full N-key over USB (Windows); "N-key rollover" over Bluetooth or on Mac [S, press releases]. Series page: 全キー同時押し limited over Bluetooth [S] | |
| スイッチ寿命 | 1億回以上 [S] | |
| サイズ (外形寸法) | 130 (D) × 295 (W) × 39 (H) mm [S] | Page writes "130mm x 295mm x 39mm" |
| 重量 | 0.6 kg [S] | "smallest and lightest REALFORCE" [S, series page] |
| インターフェイス | Bluetooth 5.0 & USB [S]; PC Watch launch news says "USB 2.0 Type-C" [S] | |
| マルチペアリング | 4 Bluetooth + 1 USB = up to 5 devices [S, press release] | |
| ケーブル | 1.8 m, detachable (ケーブル着脱式), USB Type-A ⇔ Type-C [S] | Connecting to a PC's Type-C port needs a converter cable [S, press release]. PC Watch: the bundled cable has an L-shaped Type-C end [S] |
| 電源 / バッテリー | Built-in lithium-ion, charged over USB; "1回の充電で約1ヶ月利用可能" (not guaranteed) [S] | Capacity 720 mAh [S, ITmedia, KeebTalk, Quasarzone; not on official spec table]. ~4 h full charge [S, Quasarzone only]. 300 charge cycles [S, Mastodon user quoting the manual] |
| 対応OS (システム要件) | Windows 10/11以降 / macOS 14.5〜 [S]. Ivory page: Windows 11以降 / macOS 14.5〜 [S] | Initial setup requires a Windows or Mac PC [S, press release notes]; Quasarzone: manual says it must be cabled once on first use [S] |
| Bluetooth receiver | Not included [S, press release] | |
| バックライト | None [S, PC Watch] | |
| 内容物 | Keyboard, 取扱説明書(保証書), USB cable (Type-A ⇔ Type-C) [S]. Ivory adds spare Capslock and Ctrl keycaps and a keycap puller [S] | |
| 生産国 | 日本 [S] | |
| Polling | 1,000 Hz over USB [S, PC Watch Hothot only] | |
| Price (launch) | ¥35,860 incl. tax (¥32,600 ex. tax), all SKUs [S, press releases] | Ivory ¥37,510 [S, GDM]. From 2026-06-15 the RC1 (JIS, US, ivory) went to ¥38,280 (+¥2,420) [S, https://smhn.info/202606-realforce-6-15-r4-2640 and ASCII https://ascii.jp/elem/000/004/408/4408854/ which labels it "R1 keyboard (hybrid) C1HJ1"; I = typo for RC1] |
| US price | US$235 (black) / US$240 (white) at MechanicalKeyboards.com [S] | AU$369.99 at Switchkeys [S] |
| Optional accessories | RC1 colour keycap sets (dark blue, dark mauve, lilac); key spacer sets 2 mm / 3 mm [S, PC Watch and ASCII launch articles]; Super White keycap set later [S, ASCII sidebar] | |

### 1.4 Press releases

- **2024-10-11** launch release: https://realforce.co.jp/news/20241011/20241011_REALFORCE_RC1_rls.pdf — "70%サイズのワイヤレスキーボード", on sale 2024-10-18 at Amazon, Bic Camera, Sofmap, Rakuten; shown at CEATEC 2024 (Hall 5, 5H140) [S].
- **2025-01-24** white versions (RC1 + GX1): https://realforce.co.jp/news/20250124/20250124_REALFORCE_White_Ver_RC1_GX1_rls.pdf [S].
- **2026-03-13** ivory limited edition (C1HJ51/53) and R4 colours: https://www.gdm.or.jp/pressrelease/2026/0313/626470 [S].
- **2026-06-02** price revision effective 2026-06-15: https://www.techno-edge.net/release/prtimes2/20260602/23555.html (table is an image; RC1 figures from smhn.info/ASCII above).

### 1.5 Manual / device operations (Fn combinations, LEDs, pairing)

**Manual PDF URL:** `https://www.realforce.co.jp/support/manual/data/C1HJ11.pdf` [S, linked from https://mastodon.social/@hitoxu/113376528381638501 and referenced by zatsu-note]. Could not be fetched here.

**Official on-line device guide** "本体機能の操作ガイド": https://www.realforce.co.jp/support/manual/html/device.html — RC1 section [S]:

| Combination (legend printed on key front) | Function |
|---|---|
| Fn + PAIR RUN | Start pairing mode |
| Fn + PAIR ESC | Cancel pairing mode |
| Fn + PAIR SL1–SL4 | In pairing mode: pair to that slot. Otherwise: connect to that slot's device (or start pairing if empty) |
| Fn + USB | Switch to USB connection |
| Fn + PAIR DEL | (in pairing mode) delete all pairing info |
| Fn + PAIR CHK | Show the current slot on the LED |
| Fn + BATT CHK | Show battery level on the LED |
| Fn + ECO | Cycle eco mode Lv1 ⇒ Lv2 ⇒ Lv3 ⇒ Lv4 ⇒ OFF |
| Fn + SAVE | Save settings to the keyboard (retained after power-cycle) |
| Fn + MUTE / VOL DN / VOL UP | Media keys |
| Fn + APC1–APC4 | Switch APC individual setting 1–4 |
| Fn + MAP1–MAP4 | Switch active keymap 1–4 |
| Fn + S + M (hold) | Toggle シンプルモード (simple mode): no app support, no NKRO, no media keys; default off. LED purple while holding = enabling, yellow = disabling; after 3–4 s LED lights white = done |

**Physical key mapping of those legends** (not given on the official page; from reviews):
- PAIR RUN = **P** [S, PC Watch Hothot: "Fn+Pキーでペアリングモードに入り、続けてFn+1～4キーでペアリング情報を保存"; also yoripo, Quasarzone].
- SL1–SL4 = **1–4** [S, PC Watch, analog-san, yoripo, Quasarzone].
- USB = **5** [S, analog-san, yoripo].
- PAIR DEL = **Del** [S, Quasarzone "Fn+Del to clear pairings"].
- MAP1–4 = **F1–F4** [S, ITmedia p3, Mynavi Shioda, analog-san, yoripo].
- BATT CHK = **F10**, ECO = **F11** [S, analog-san only].
- APC1–4 = **Q / W / E / R** [S, ITmedia p3, analog-san].
- ITmedia p3: switching keys run "keymap → connection → APC" from the F row down to the Q row [S].
- Legends for Fn functions are printed on the front face of the keycaps [S, PC Watch caption; Stapa says they are hard to read].
- Mute/Vol, SAVE, PAIR RUN/ESC/CHK physical keys other than P: **not confirmed** (manual not readable).

**LEDs** [S unless noted]
- A single status LED between F12 and Delete [S, ITmedia p2; Mynavi Shioda]. PC Watch: only power and wireless-status LEDs [S]. No Caps Lock LED (FaKeFORCE project, below) [S].
- Blinks 1–4 times to indicate profile / pairing slot / APC change [S, Quasarzone].
- Third-party manual transcription: rapid blink = pairing mode; solid = connected [S, manuals.plus https://manuals.plus/asin/B0DH88ZX26 — low reliability].
- Battery check colours: green ≥30 %, yellow ≥10 %, red <10 % [S, analog-san citing the manual].
- Low battery: manual says red blink once every 10 s; observed double red blink at 10 % [S, analog-san]. Battery-less board also blinks red every 10 s [S, KeebTalk].
- Charging LED is lit while charging and goes off when full; on BT connect the LED shows blue for a few seconds [S, analog-san].

**Power switch**: on the right side [S, Mynavi Shioda; yoripo; Quasarzone]; recessed, about 16 × 6 mm [S, analog-san]. No wired/wireless slide switch [S, analog-san].

**Pairing procedure** [S, PC Watch; device guide]: Fn+P (pairing mode) → Fn+1…4 to choose slot → select "Realforce RC1" on host (name from manuals.plus [S, low reliability]). Mac Keyboard Setup Assistant: press "\ろ" when asked (JIS) [S, analog-san].

**Reset / initialise:** No factory-reset key combination is documented on the device guide [S that it is absent]. Software has 設定リセット (https://www.realforce.co.jp/support/manual/html/r3_reset.html) [S, listed in app.html]. KeebTalk teardown found an unlabelled switch on the right of the PCB, guessed to be a reset switch (unconfirmed) [S]; Mynavi teardown also notes an unidentified button on the matrix board [S].

**DIP switches:** none; customisation is software-only (PC Watch contrasts with HHKB DIP switches) [S].

### 1.6 REALFORCE CONNECT support

Software guide index: https://www.realforce.co.jp/support/manual/html/app.html — keyboard section covers "R4 / R3 / R3S / RC1 / RT1 / GX1 / GX1 Plus" [S].

| Feature | RC1? | Source |
|---|---|---|
| Device name, firmware update, heatmap | Yes | app.html [S] |
| バッテリー残量, エコモード, ペアリング名 | Yes ("R4H / R3H / RC1 のみ") | app.html [S] |
| LED settings | No (R4H/R3U/R3S only) | app.html [S] |
| マクロキー | No in desktop app (R4H/RT1/GX1/GX1 Plus only) [S, app.html]; rincostyle confirms no macros, only simultaneous-press shortcuts [S] | |
| ショートカットキー | Yes, Shortcut 1–8 slots [S, PC Watch, Mynavi Shioda, note/programma] | |
| Dual-APC, polling rate, Scene, illumination | No (GX1 / GX1 Plus only) [S] | |
| APC | "4段階" group: R4, RC1, RT1, GX1. Presets 0.8/1.5/2.2/3.0; "user settings" (R4, RC1, RT1, GX1 Plus) let you create up to 16 custom actuation points (0.1 mm resolution, 0.8–3.0) stored on the device and assign per key; 4 APC maps (APC1–4) switchable with Fn+Q/W/E/R; stroke meter shows live key depth [S, https://www.realforce.co.jp/support/manual/html/r3_apc.html; ITmedia p3] | Default APC 2.2 mm [S, Quasarzone only] |
| Keymaps | 4 keymaps (MAP1–4), each with Normal and Fn+ sides; up from 2 on R3 [S, PC Watch launch news; ITmedia p3; r3_remap.html] | |
| Fn key movable | Yes — "Fnを含めた全てのキーの割り当て変更" [S, PC Watch launch news 1630473]; reviewers moved Fn to Caps Lock [S, note/programma, yoripo, ITmedia p4]. Fn cannot be placed on the Fn+ side [S, r3_remap.html] | |
| Modifier+key output on a single key | Not possible (e.g. Ctrl+H→BS wish) [S, Mynavi Yamada]; shortcut slots allow simultaneous combos [S, rincostyle] — partly conflicting [C] | |
| Onboard memory | Yes [S, series page, ITmedia p3, Stapa] | |
| Key lock | Not listed for RC1 (key lock page is under R2/RGB only) [S that only R2/RGB list it] | |
| Eco mode | RC1 table: Lv1 15 min, Lv2 30 min, Lv3 45 min, Lv4 60 min, all "power off" with LED on; Lv4 customisable (LED on/off; power off / wireless off / always on; interval) [S, https://www.realforce.co.jp/support/manual/html/r3_ecomode.html]. Lv4 interval 10–180 min [S, analog-san]. Default Lv2 [S, analog-san] | |
| Heatmap | Counts wireless keystrokes but displays only when wired; resets after firmware update / on USB disconnect [S, analog-san; KeebTalk] | |
| Mouse mode / Caps Lock LED | Not offered for RC1 in official software (offered for R4/GX1) [S, FaKeFORCE README https://github.com/Cancer-of-Japan/FaKeFORCE-Mouse-Mode-and-Caps-Lock-LED-for-REALFORCE-RC1]; that project reads analog key depth from the RC1 [S] | |
| Connection for software | Wired only [S, Quasarzone]; REALFORCE CONNECT ONLINE (web, https://realforce-connect.online/, Chrome/Edge on Windows 11, USB) supports RC1 [S, EN download page] | |
| Software versions | Connect v3.3 supported RC1 at launch [S, KeebTalk]; 3.3.2 tied to FW A0.12; 4.1.1 (2026-03-16) added RC1 ivory; latest 4.1.3 (2026-11-17) [S, https://www.realforce.co.jp/en/support/download/keyboard_win.html] | |

### 1.7 Firmware (official)

| Version | Date | Changelog | URL |
|---|---|---|---|
| A0.11 | 2024-12-19 | Default Fn-layer keymap changed so modifier keys have the same assignment in the Fn map ("修飾キーの Fn 同時押しのマップにも同じキーを設定"); key-input stability improved; minor bugs fixed | https://realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A011 ; announcement https://x.com/TOPRE_REALFORCE/status/1869567450658029993 |
| A0.12 | 2025-02-14 | Support for Realforce Connect 3.3.2; improved battery-level display accuracy | https://www.realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A012/ |

- Files are `.rfb` per prefix: `C1HJ_verA012.rfb`, `C1HK_verA012.rfb` (applied through REALFORCE CONNECT) [S]. Applicable models listed: C1HJ11/13, C1HK11/13 only [S] (white/ivory SKUs presumably ship with A0.12 or later [I]).
- analog-san reports A0.12 fixed a reconnection problem with a second nearby Windows PC [S].

### 1.8 Hardware internals (non-official teardowns)

- MCU: STMicro **STM32L433RCT6** (Cortex-M4, 80 MHz, 256 KB flash); USB-C on the controller board; separate Bluetooth module; matrix board with three capacitive-sensing ICs; honeycomb-ribbed bottom cover [S, Mynavi Shioda https://news.mynavi.jp/article/pebble_in_the_window-190/].
- PCB 29 × 12 cm; ARM daughterboard on plug/socket; 720 mAh battery in foam on a connector; case underside factory-lubed; spacebar housings integrated in the case; separate JIS and ANSI PCBs [S, KeebTalk https://www.keebtalk.com/t/realforce-rc1-c1hk13/21300].
- No steel plate: switch housings moulded into the resin case [S, PC Watch launch news 1630473; Mynavi Yamada; Quasarzone].
- Battery is on a connector and removable (voids warranty) [S, Mastodon]; official battery replacement ¥7,700 (June 2025) [S, analog-san]; Stapa says Topre planned a replacement service [S].
- USB VID:PID **0853:031a** [S, andrewzah.com keyd config].

### 1.9 Layout details (reviewer-reported)

- **JIS:** Fn added at bottom-left [S, PC Watch: "左下部分では、Fnキーが追加"]; yoripo says default Fn sits at the Windows-key position [S]. Key to the right of ↑ is "\ろ" [S, analog-san]. No right Alt, no Application key [S, PC Watch, Mynavi Yamada]. Left Alt moved and narrower [S, PC Watch]. Kana and R-Ctrl slightly wider than 1u [S, Mynavi Shioda].
- **US:** Fn is directly above → (right of ↑) [S, ITmedia p4 caption "Fnキーの位置が右キーの上"]; right Windows key removed; right Alt and right Shift reduced [S, ITmedia p4]; L-Shift 2u, Space 6u, R-Shift 1u, R-Alt 1u [S, Quasarzone]. Removed vs TKL: Ins, PrtSc, ScrLk, Pause, Home, End, PgUp, PgDn [S, ITmedia p4]; Home/End = Fn+←/→ [S, ITmedia p4].
- Both: F1–F12 shifted left with Del above Backspace [S, PC Watch]; Z row shifted ~2–3 mm left vs a standard Realforce [S, Stapa; analog-san; Quasarzone]; colour change on F5–F8 caps [S, analog-san]; single-step tilt stand; rubber feet in four corners [S, PC Watch, ITmedia p2].

---

## 2. Reviews and launch coverage

| Date | Outlet / author | URL | Key hardware facts and findings |
|---|---|---|---|
| 2024-10-11 | Topre press release | https://realforce.co.jp/news/20241011/20241011_REALFORCE_RC1_rls.pdf | Specs as section 1 |
| 2024-10-11 | ASCII.jp (editorial) | https://ascii.jp/elem/000/004/199/4199645/ | ¥35,860, 2024-10-18, 295×130×39 mm, 600 g, 4.0 mm, 4+1 devices, ~1 month; APC 4 steps or 0.1 mm; accessories (keycap colours, 2/3 mm spacers) |
| 2024-10-11 | PC Watch news | https://pc.watch.impress.co.jp/docs/news/1630473.html | USB 2.0 Type-C; switch mechanism integrated with resin case instead of sheet metal; Fn remappable; 4 keymaps (R3 had 2); black only |
| 2024-10-11 | Dengeki Online | https://dengekionline.com/article/202410/20784 | Announcement only; about half the weight of Topre TKLs |
| 2024-10-12 | GIGAZINE (EN) | https://gigazine.net/gsc_news/en/20241012-realforce-rc1-keyboard | Announcement; dye-sub; 4 BT devices |
| 2024-10-16 | Gizmodo Japan, 武者良太 | https://www.gizmodo.jp/2024/10/realforce-rc1.html | Hands-on impressions only (CEATEC); 30 g "fountain pen" feel; sponsored tone |
| 2024-10-16 | 窓の杜 (CEATEC) | https://forest.watch.impress.co.jp/docs/news/1631558.html | Width close to a 13" laptop; 5 devices |
| 2024-10-24 | PC Gamer, Jacob Ridley | https://www.pcgamer.com/hardware/gaming-keyboards/this-new-keyboard-built-with-switches-also-used-in-atms-across-japan-has-led-me-down-a-rabbit-hole-of-typing-championships-where-contestants-compete-for-a-golden-keyboard/ | News piece; calls the switches "non-capacitive" (wrong) |
| 2024-10-29 | Mynavi, 山田祥平 (compass-461) | https://news.mynavi.jp/article/compass-461/ | JIS 30 g unit; 600 g vs HHKB Hybrid Type-S 540 g; top-row spacing equals full-size; **no metal plate**, different bottom-out; no R-Alt/App key; manual explains battery removal for disposal; cannot map modifier+key to one key |
| 2024-11-01 | Mynavi, 塩田紳二 (窓辺の小石 190) | https://news.mynavi.jp/article/pebble_in_the_window-190/ | C1HJ13; **teardown** (STM32L433RCT6, BT module, 3 sensing ICs); USB-C at rear behind F6/F7; power button on right side; LED between F12 and Del; Fn+F1–F4 keymaps; space bar too long for thumb-shift; small R-Shift |
| 2024-11-04 | KeebTalk, techbeezin | https://www.keebtalk.com/t/realforce-rc1-c1hk13/21300 | C1HK13 teardown: 720 mAh battery, ARM daughterboard, factory-lubed case, integrated spacebar housings; "best-sounding stock Realforce"; 8/10. Follow-up: no battery → no BT/heatmap, red blink every 10 s |
| 2024-11-05 | Keitai Watch, スタパ齋藤 | https://k-tai.watch.impress.co.jp/docs/column/stapa/1636474.html | Prefers 45 g; 30 g has higher-pitched return sound; dark caps hard to read; Fn legends on key fronts hard to read; feet press MacBook Air keys; battery replacement service planned |
| 2024-11-14 | ITmedia PC USER, 瓜生聖 (4 pages) | https://www.itmedia.co.jp/pcuser/articles/2411/14/news150.html (and `_2`, `_3`, `_4`) | C1HK13; 720 mAh ("かなり控えめ"); narrow feet; LED between F12 and Del; APC 0.1 mm steps via 16 user points, 4 APC maps (Fn+Q/W/E/R); 4 keymaps (Fn+F1–F4); 19 mm pitch; Fn above → makes Home/End awkward; recommends remapping |
| 2024-11-20 | PC Watch Hothot, 石田賀津男 | https://pc.watch.impress.co.jp/docs/column/hothot/1640715.html | JIS 45 g; USB port at rear centre with L-shaped cable; 1,000 Hz polling; single tilt step; Fn+P pairing; low "thock" with slight scratch; comparison table vs HHKB Hybrid Type-S (294×120×40 mm, 3.8 mm, BT 4.2) and Studio; no rapid trigger |
| 2024-12-05 | PCファン道場, たけいまこと | https://pcefan.com/diary/?p=23829 | Battery ~10 days at 8 h/day (vs claimed 1 month); Chromebook works; no official case |
| 2024-12-12 (rev. 2026-04) | アナログさん (blog) | https://analog-san.com/realforce-rc1-1/ | Long-term JIS 45 g: drain ~7 %/day at Eco Lv2, ~22 %/day eco off; ~12 % per 10 min charge; Fn+F10 battery, Fn+F11 eco; LED colours; first keystrokes lost after wireless-off wake; battery swap ¥7,700 |
| 2025-01-24 | PC Watch news (white) | https://pc.watch.impress.co.jp/docs/news/1657093.html | White SKUs; 19.05 mm pitch |
| 2025-04-27 | note, プログラマー | https://note.com/programma/n/n78162faa60c5 | Fn moved to Caps Lock; modifier order quirk (Shift+Fn+← vs Fn+Shift+←); 0.8 mm too sensitive |
| 2025-06-03 | Weekly ASCII, 松永 | https://weekly.ascii.jp/elem/000/004/267/4267423/ | Generic buying-guide entry; no backlight cited as drawback |
| 2025-07-18 | note, よりぽ | https://note.com/yoripo/n/n3500d67fc127 | Fn+P/1–4/5/F1–F4; default Fn at Win position; wide power switch on right |
| 2025-10 (purchase) | andrewzah.com | https://andrewzah.com/blog/realforce-rc1-c1hj11.html | C1HJ11 on Linux; USB ID 0853:031a; 30 g "mushy"; keyd remap |
| 2026-07-05 | りんこスタイル | https://rincostyle.blog/realforce-rc1_review/ | 8 months, 30 g JIS; ~3 days with sleep off; accidental input at 30 g; no macros; 4.2/5 |
| Oct 4 (year not shown) | Quasarzone (KR), unit from Leopold | https://quasarzone.com/bbs/qc_user/views/147501 | US 30 g: 720 mAh Li-po, ~4 h charge; default APC 2.2 mm; L-Shift 2u, Space 6u, R-Shift 1u; one-piece housing+plate; must cable once at first use |
| 2025-04-21 | 雑ノート | https://zatsu-note.com/realforce-rc1-ipad-connect/ | iPad: 半角/全角 does not switch IME; latency unnoticeable |
| n/a | GIGAZINE / MechanicalKeyboards / Switchkeys | (see 1.3) | US pricing; retailers call it "75%" while Topre calls it "70%" |

Common complaints across reviews: small right Shift; left-shifted Z row; Home/End via Fn awkward (US); missing right Alt/App (JIS); battery life well under one month for heavy wireless users; legends on dark caps hard to read; Fn legends on key fronts hard to see; no backlight; no macros; no rapid trigger; only one Fn key; software needs wired connection and a Windows/Mac PC. No reviewer published latency or decibel measurements.

---

## 3. Claim check

| Claim | Verdict | Evidence |
|---|---|---|
| 295 × 130 × 39 mm | **True** [S] | Official spec "130mm x 295mm x 39mm" (D × W × H) on https://www.realforce.co.jp/products/C1HJ11/ and press release (D×W×H 130×295×39) |
| 4.0 mm travel | **True** [S] | キーストローク 4.0mm, same sources |
| 45 g switches | **Partly true** [S] | 45 g is one of two options; 30 g SKUs (C1HJ13/23/53, C1HK13/23) also exist |
| USB-C at the rear centre | **True** [S] for location; connector type USB-C [S] | PC Watch Hothot caption "USBケーブルは本体奥の中央部から出る"; Mynavi Shioda: rear edge behind F6/F7. The official spec table does not state the port position |
| 82-key JIS layout | **True for JIS** [S] | キー数 82 (JIS); the US layout has 78 keys |
