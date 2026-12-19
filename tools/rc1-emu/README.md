# tools/rc1-emu/

An emulator of the **REALFORCE RC1 (STM32L433RCT6)** that runs Topre's own application from the official `.rfb`,
and the checks that tie **vrc1** (the virtual RC1 in `tools/responder`) to it. Built from `tools/hybrid-emu`
(Unicorn Cortex-M4, the same USB device and host models). Nothing vendor-made is bundled: you supply the `.rfb`.
This never talks to a real keyboard.

```
uv venv v && uv pip install --python v/bin/python unicorn capstone

v/bin/python difftest.py --rfb ../../firmware/C1HJ_verA012.rfb --dump   # rules vs Topre's application, writes the defaults
v/bin/python vrc1_flash.py --cases ../../firmware/C1HJ_verA012.rfb ../../firmware/C1HK_verA012.rfb
python3 ../responder/responder.py realforce-rc1-jis                       # vrc1 in the VM, for REALFORCE CONNECT
```

## What the emulator covers

Boot at 80 MHz, settings pages at `0x08030000` initialised when blank, the Bluetooth bring-up (gives up after
three tries, about 5 s, with no module), USB enumeration (`0853:031A`, EP0 8 bytes, four interfaces, vendor
interface 2 on `0x83`/`0x04`), the vendor commands, flash erase and programming, and `SYSRESETREQ` with every
peripheral put back to its reset value. PC6 low selects USB (high is Bluetooth mode).

**RTOS firmware runs too** (2026-12-20). Exceptions taken from thread mode on the process stack (PSP) stack there
and return with EXC_RETURN `0xFFFFFFFD`, `BASEPRI` masks interrupts, and a PendSV or SysTick set in `ICSR` from
thread mode is taken at once rather than at the next run slice. FreeRTOS needs all three; A0.12, which never uses
PSP, runs exactly as before (difftest gives the same results with and without them). Not modelled: FPU lazy
stacking (a task that uses the FPU would be corrupted) and `CRS` (writes ignored).

There is no bootloader: `0x08000000–0x0800FFFF` is not in the `.rfb`, so the application's own vector table
stands in. With a 256 KB flash dump (`load_flash`), Topre's bootloader would run as it does on the keyboard.

## The files

| File | What |
|---|---|
| `rc1_emu.py` | The machine: `RC1(load_app(rfb)).boot()`, `request(cmd, param, payload)`, `wait(ms)`; `stand_in_bootloader` halts at a reset that asks for an update |
| `difftest.py` | Every application reply the rules give, byte for byte against A0.12, plus E0's reset; `--dump` writes `analysis/realforce-rc1-jis/vrc1-rom-defaults.json` (gitignored) |
| `vrc1_flash.py` | Flashes `.rfb` files into the rules the way CONNECT does (02, E0, E1, E2 × 2301, E3, 02), with `--cases` for refusals |

See `analysis/realforce-rc1-jis/vrc1.md` for what is confirmed and what is a model.
