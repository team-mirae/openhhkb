# Sources (REALFORCE RC1)

Read 2026-12-10 unless noted. "Checked" = re-read first-hand for this write-up; the rest come from research notes
and were not re-read line by line.

## Official (Topre)

- Series page: https://www.realforce.co.jp/products/series_rc1.html · English: https://www.realforce.co.jp/en/products/series_rc1.html
- Product page (C1HJ11): https://www.realforce.co.jp/products/C1HJ11/
- Launch press release (2024-10-11): https://realforce.co.jp/news/20241011/20241011_REALFORCE_RC1_rls.pdf
- White version press release (2025-01-24): https://realforce.co.jp/news/20250124/20250124_REALFORCE_White_Ver_RC1_GX1_rls.pdf
- Manual PDF (not readable from our environment): https://www.realforce.co.jp/support/manual/data/C1HJ11.pdf
- On-line guides: device https://www.realforce.co.jp/support/manual/html/device.html · CONNECT https://www.realforce.co.jp/support/manual/html/app.html · APC https://www.realforce.co.jp/support/manual/html/r3_apc.html · eco https://www.realforce.co.jp/support/manual/html/r3_ecomode.html · reset https://www.realforce.co.jp/support/manual/html/r3_reset.html
- Firmware A0.12 (checked): https://www.realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A012/ · A0.11: https://realforce.co.jp/en/support/download/firmware/keyboard_win/RC1/A011
- Software downloads: https://www.realforce.co.jp/en/support/download/keyboard_win.html · CONNECT ONLINE (WebHID): https://realforce-connect.online/

## Teardowns

- Mynavi, 塩田紳二, 窓辺の小石 190, 2024-11-01, C1HJ13 (checked; STM32L433RCT6, BT module, 3 sensing ICs): https://news.mynavi.jp/article/pebble_in_the_window-190/
- KeebTalk, C1HK13, 2024-11-04: https://www.keebtalk.com/t/realforce-rc1-c1hk13/21300
- KeebTalk R4 teardown (RC1 slider note): https://www.keebtalk.com/t/realforce-r4-r4hd11-teardown/23658
- Related models: R3 https://www.keebtalk.com/t/realforce-r3-bluetooth-r3hc31-r3hd21-disassembly/17646 · R3S https://www.keebtalk.com/t/realforce-r3s-r3sc41-disassembly/17797

## Reviews and news

- PC Watch launch news 2024-10-11 (checked): https://pc.watch.impress.co.jp/docs/news/1630473.html
- PC Watch Hothot 2024-11-20: https://pc.watch.impress.co.jp/docs/column/hothot/1640715.html
- PC Watch follow-ups: https://pc.watch.impress.co.jp/docs/news/1646025.html · https://pc.watch.impress.co.jp/docs/news/1657093.html
- ASCII: https://ascii.jp/elem/000/004/199/4199645/ · https://ascii.jp/elem/000/004/408/4408854/ · https://weekly.ascii.jp/elem/000/004/267/4267423/
- ITmedia PC USER (4 pages): https://www.itmedia.co.jp/pcuser/articles/2411/14/news150.html
- Mynavi: https://news.mynavi.jp/article/compass-461/
- Keitai Watch (Stapa): https://k-tai.watch.impress.co.jp/docs/column/stapa/1636474.html · https://k-tai.watch.impress.co.jp/docs/column/stapa/1653235.html
- 窓の杜: https://forest.watch.impress.co.jp/docs/news/1631558.html · Gizmodo Japan: https://www.gizmodo.jp/2024/10/realforce-rc1.html · Dengeki: https://dengekionline.com/article/202410/20784
- GDM: https://gdm.or.jp/pressrelease/2024/1011/558549 · https://www.gdm.or.jp/pressrelease/2026/0313/626470
- GIGAZINE (EN): https://gigazine.net/gsc_news/en/20241012-realforce-rc1-keyboard · PC Gamer: https://www.pcgamer.com/hardware/gaming-keyboards/this-new-keyboard-built-with-switches-also-used-in-atms-across-japan-has-led-me-down-a-rabbit-hole-of-typing-championships-where-contestants-compete-for-a-golden-keyboard/
- Korean: https://quasarzone.com/bbs/qc_user/views/147501 · https://www.inven.co.kr/board/it/2630/18901
- Blogs: https://analog-san.com/realforce-rc1-1/ · https://note.com/yoripo/n/n3500d67fc127 · https://note.com/programma/n/n78162faa60c5 · https://rincostyle.blog/realforce-rc1_review/ · https://zatsu-note.com/realforce-rc1-ipad-connect/ · https://pcefan.com/diary/?p=23829 · https://labmemo.com/?p=58568
- Linux use, USB ID `0853:031a` (checked): https://andrewzah.com/blog/realforce-rc1-c1hj11.html

## Reverse engineering and tools (third party)

- realforce-rc1-led (MIT; RC1 LED command `0xA1`, PID `031B`; checked): https://github.com/ganondorofu/realforce-rc1-led
- FaKeFORCE (RC1; protocol memory map, static analysis of `C1HK_verA012.rfb`; checked): https://github.com/Cancer-of-Japan/FaKeFORCE-Mouse-Mode-and-Caps-Lock-LED-for-REALFORCE-RC1
- toprelinux (MIT; R2/R3-gen protocol, PID ranges, `.rfb` CRC; checked): https://github.com/st0nie/toprelinux
- TopreRT (R3S, STM32 ROM DFU recovery): https://github.com/rocketman2654/TopreRT
- ECK (open firmware for HHKB and REALFORCE R3S US TKL; R3S updater, Bank 1 dump via ST ROM DFU; checked 2026-12-11): https://github.com/jlpoltrack/ECK (`docs/r3s-hardware.md`, `tools/r3s/r3s_backup.py`)
- r3s-rapid-trigger (R3SC31 A0.11 patch builder, installed through Topre's updater; checked): https://github.com/unagiattack/r3s-rapid-trigger
- realforce-analog (R3SD11 key-depth telemetry, read-only; checked): https://github.com/marcusenochs/realforce-analog
- realforce_analog_inputs (GX1 analog reads, from USBPcap; checked): https://github.com/EthanRao1000/realforce_analog_inputs
- realforce-r3 (out-of-tree `hid-topre` build for R3 descriptors; checked): https://github.com/FlamurMustafa/realforce-r3
- rf_rgb (2017 REALFORCE RGB, PID `013a`; older generation): https://github.com/xxx/rf_rgb
- Linux `hid-topre` driver: https://git.zx2c4.com/linux-dev/tree/drivers/hid/hid-topre.c · R3S patch: https://lists.openwall.net/linux-kernel/2025/01/29/43
- Low-reliability: manuals.plus copy of a C1HK11 manual, looks auto-generated: https://manuals.plus/asin/B0DH88ZX26
