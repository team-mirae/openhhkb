#!/usr/bin/env python3
"""hybrid-emu: run a real HHKB Professional Hybrid (PD-KB820, STM32L072) on its own firmware and data EEPROM.

The CPU (Cortex-M0+) runs under Unicorn. The board around it is modelled well enough for PFU's code to boot, scan
keys, enumerate on a virtual USB host and answer the vendor protocol. Everything that makes the keyboard *this*
keyboard comes from files the developer supplies; nothing vendor-made is bundled:

  --flash   ROM-DFU dump of the 128 KB flash (Bank 1 at 0x08000000 = PFU's updater/boot, Bank 2 at 0x08010000 =
            the application). Or give --app with an official .hfb and the Bank 2 image is taken from it (then
            Bank 1 is missing and the application is started directly).
  --eeprom  the 6 KB data EEPROM (0x08080000): keymaps, identity, settings, calibration, boot flags.

EEPROM writes made by the firmware are kept and can be saved (--save), so a session ends with the EEPROM the real
keyboard would have.

Read-only with respect to hardware: this never talks to a real keyboard.
"""
import argparse
import collections
import json
import pathlib
import struct
import sys

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_INTR, UC_HOOK_MEM_UNMAPPED
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12,
                               UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_XPSR, UC_ARM_REG_PRIMASK)

FLASH, EEPROM, RAM = 0x08000000, 0x08080000, 0x20000000
EEPROM_SIZE = 0x1800
APP = 0x08010000
CPI = 1.25             # cycles per instruction assumed for the Cortex-M0+ (flash wait states, loads)

FRAME_REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_LR)

# STM32L0x2 IRQ numbers used by the Hybrid firmware
IRQ_EXTI4_15, IRQ_TIM2, IRQ_TIM6, IRQ_TIM21, IRQ_TIM22, IRQ_SPI1, IRQ_USB = 7, 15, 17, 20, 22, 25, 31
SYSTICK, PENDSV, SVCALL = -1, -2, -5


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Peripheral:
    """Registers backed by a dict; subclasses override read/write per offset."""

    def __init__(self, m, base, size=0x400):
        self.m, self.base, self.size = m, base, size
        self.r = collections.defaultdict(int)

    def read(self, off):
        return self.r[off]

    def write(self, off, value, old):
        self.r[off] = value


class RCC(Peripheral):
    def sysclk_mhz(self):
        """SYSCLK from CFGR.SW (A2.49 and B2.26 both run from HSI16: 16 MHz; reset default MSI 2.1 MHz)."""
        cr, cfgr = self.r[0x00], self.r[0x0C]
        hsi = 4.0 if cr & (1 << 3) else 16.0
        sw = cfgr & 3
        if sw == 0:
            rng = (self.r[0x04] >> 13) & 7 if self.r[0x04] else 5
            return 0.065536 * (1 << rng)
        if sw == 1:
            return hsi
        if sw == 2:
            return 8.0  # HSE: not fitted on the Hybrid (guess)
        mul = (3, 4, 6, 8, 12, 16, 24, 32, 48)[min((cfgr >> 18) & 0xF, 8)]
        div = ((cfgr >> 22) & 3) + 1
        return (hsi if not cfgr & (1 << 16) else 8.0) * mul / div

    def read(self, off):
        v = self.r[off]
        if off == 0x00:  # CR: each oscillator is ready as soon as it is on
            v &= ~((1 << 2) | (1 << 9) | (1 << 17) | (1 << 25))
            v |= (v & 1) << 2 | (v >> 8 & 1) << 9 | (v >> 16 & 1) << 17 | (v >> 24 & 1) << 25
        elif off == 0x08:  # CRRCR: HSI48
            v = (v & ~2) | (v & 1) << 1
        elif off == 0x0C:  # CFGR: SWS follows SW
            v = (v & ~0xC) | (v & 3) << 2
        elif off == 0x50:  # CSR: LSI, LSE
            v &= ~((1 << 1) | (1 << 9))
            v |= (v & 1) << 1 | (v >> 8 & 1) << 9
            v |= 1 << 27  # PINRSTF on first boot
        return v


class PWR(Peripheral):
    def read(self, off):
        if off == 0x04:  # CSR: VOSF/REGLPF never busy
            return self.r[off] & ~0x18
        return self.r[off]


class Flash(Peripheral):
    """FLASH interface (0x40022000): PECR lock/unlock, and flash page erase / program on behalf of the firmware.
    Data EEPROM writes are ordinary stores (they land in mapped memory); the lock is not enforced."""

    def __init__(self, m, base):
        super().__init__(m, base)
        self.r[0x04] = 0x7  # PECR: PELOCK, PRGLOCK, OPTLOCK
        self.keys = []

    def read(self, off):
        if off == 0x18:  # SR: EOP | READY
            return 0x0C
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x0C:  # PEKEYR
            self.keys.append(value)
            if self.keys[-2:] == [0x89ABCDEF, 0x02030405]:
                self.r[0x04] &= ~1
            return
        if off == 0x10:  # PRGKEYR
            self.keys.append(value)
            if self.keys[-2:] == [0x8C9DAEBF, 0x13141516]:
                self.r[0x04] &= ~2
            return
        if off == 0x04:
            self.r[off] = value
            return
        self.r[off] = value


class GPIO(Peripheral):
    """IDR reflects outputs for output pins, external levels (self.ext) for the rest."""

    def __init__(self, m, base):
        super().__init__(m, base)
        self.ext = 0xFFFF

    def read(self, off):
        if off == 0x10:
            moder = self.r[0x00]
            out = self.r[0x14]
            v = 0
            for pin in range(16):
                mode = moder >> (2 * pin) & 3
                bit = (out >> pin & 1) if mode == 1 else (self.ext >> pin & 1)
                v |= bit << pin
            return v
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x18:  # BSRR
            self.r[0x14] = (self.r[0x14] | (value & 0xFFFF)) & ~(value >> 16)
            self.m.gpio_changed(self)
            return
        if off == 0x28:  # BRR
            self.r[0x14] &= ~(value & 0xFFFF)
            self.m.gpio_changed(self)
            return
        self.r[off] = value
        if off == 0x14:
            self.m.gpio_changed(self)


class EXTI(Peripheral):
    def write(self, off, value, old):
        if off == 0x14:  # PR: write 1 to clear
            self.r[off] &= ~value
            return
        if off == 0x10:  # SWIER
            self.pend(value & ~old)
        self.r[off] = value

    def pend(self, lines):
        lines &= self.r[0x00]
        if not lines:
            return
        self.r[0x14] |= lines
        for line in range(32):
            if lines >> line & 1:
                irq = 5 if line < 2 else 6 if line < 4 else IRQ_EXTI4_15 if line < 16 else None
                if irq is not None:
                    self.m.pend(irq)

    def edge(self, line, rising):
        if (self.r[0x08] if rising else self.r[0x0C]) >> line & 1:
            self.pend(1 << line)


class Timer(Peripheral):
    """General-purpose timer: update events only (enough for PFU's periodic scan / housekeeping ticks)."""

    def __init__(self, m, base, irq):
        super().__init__(m, base)
        self.irq = irq
        self.next = None

    def period_us(self):
        psc, arr = self.r[0x28] & 0xFFFF, self.r[0x2C] & 0xFFFF
        return max((psc + 1) * (arr + 1) / self.m.mhz(), 1.0)

    def read(self, off):
        if off == 0x24:  # CNT
            if self.next is None:
                return self.r[off]
            p = self.period_us()
            frac = 1 - (self.next - self.m.now) / p
            return int(max(0, min(frac, 1)) * ((self.r[0x2C] & 0xFFFF) + 1)) & 0xFFFF
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x10:  # SR: rc_w0
            self.r[off] = old & value
            return
        self.r[off] = value
        if off in (0x00, 0x28, 0x2C):
            if self.r[0x00] & 1:
                if self.next is None or off != 0x00 or not old & 1:
                    self.next = self.m.now + self.period_us()
            else:
                self.next = None
        if off == 0x14 and value & 1:  # EGR.UG
            self.next = self.m.now + self.period_us() if self.r[0x00] & 1 else None

    def tick(self):
        if self.next is None or self.m.now < self.next:
            return
        while self.next <= self.m.now:
            self.next += self.period_us()
        self.r[0x10] |= 1  # UIF
        if self.r[0x0C] & 1:
            self.m.pend(self.irq)
        if self.r[0x00] & 8:  # OPM
            self.r[0x00] &= ~1
            self.next = None


class SPI(Peripheral):
    """SPI1, slave side of the link to the nRF52832 (the nRF is the master and clocks every byte).
    Bytes the STM32 writes to DR go to the nRF model at once (it clocks them out immediately); bytes the nRF sends
    land in RX and raise RXNE."""

    def __init__(self, m, base, irq):
        super().__init__(m, base)
        self.irq = irq
        self.rx = collections.deque()

    def read(self, off):
        if off == 0x08:  # SR: TXE always (the master is always clocking), RXNE when data waits
            return 0x02 | (1 if self.rx else 0)
        if off == 0x0C:
            return self.rx.popleft() if self.rx else 0
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x0C:
            self.m.nrf.miso(value & 0xFF)
            return
        self.r[off] = value
        if off == 0x04 and value & 0x40 and self.rx:
            self.m.pend(self.irq)

    def enabled(self):
        return bool(self.r[0x00] & 0x40)

    def rx_ready(self):
        return self.enabled() and bool(self.r[0x04] & 0x40) and not self.rx

    def mosi(self, b):
        self.rx.append(b)
        if self.r[0x04] & 0x40:
            self.m.pend(self.irq)


class ADC(Peripheral):
    """ADC1: conversions complete immediately; the value comes from the key model (m.adc_sample)."""

    def write(self, off, value, old):
        if off == 0x00:  # ISR: rc_w1
            self.r[off] &= ~value
            return
        self.r[off] = value
        if off == 0x08:
            if value & 1:  # ADEN -> ADRDY
                self.r[0x00] |= 1
            if value & 2:  # ADDIS
                self.r[0x08] &= ~3
            if value & 4:  # ADSTART
                self.r[0x40] = self.m.adc_sample(self.r[0x28]) & 0xFFF
                self.r[0x00] |= (1 << 2) | (1 << 3)  # EOC, EOS
                self.r[0x08] &= ~4
                if self.r[0x04] & 0x0C:
                    self.m.pend(12)
            if value & (1 << 31):  # ADCAL completes at once
                self.r[0x08] &= ~(1 << 31)
                self.r[0x00] |= 1 << 11  # EOCAL

    def read(self, off):
        if off == 0x40:
            self.r[0x00] &= ~(1 << 2)
        return self.r[off]


class NRF:
    """The nRF52832 Bluetooth module, as far as the STM32 sees it over SPI1 (A2.49 0x08015a1c, 0x08010aac).

    nRF -> STM32: one command byte, or a two-byte message whose first byte is 0x83, 0x85, 0x61 or 0x93.
    STM32 -> nRF: a reply packet that starts 00 AA <type> ..., written byte by byte while the nRF clocks.

    Modelled: an nRF that is up and idle (no Bluetooth host). It says hello (command 0x01), which the application
    waits for at boot without a timeout, then reports ready (83 01)."""

    GAP_US = 200

    def __init__(self, m):
        self.m = m
        self.queue = collections.deque()
        self.next = None
        self.said_hello = False
        self.packet = bytearray()
        self.packets = []

    def miso(self, b):
        """A byte from the STM32."""
        self.packet.append(b)
        if len(self.packet) >= 2 and self.packet[:2] != b"\x00\xaa":
            self.packet = self.packet[-1:] if b == 0 else bytearray()
        self.last_miso = self.m.now

    def flush_packet(self):
        if len(self.packet) > 2:
            self.packets.append((self.m.now, bytes(self.packet)))
            self.on_packet(bytes(self.packet))
        self.packet = bytearray()

    # 31 bytes the nRF returns for the STM32's 0x04 request at boot (A2.49 0x08010700); only used by a
    # diagnostic that types them out as hex (0x0801cfe4). Made up: the first byte must not be 0.
    INFO = bytes([0x01]) + bytes(30)

    def on_packet(self, p):
        t = p[2]
        if t == 0xE5 and not getattr(self, "ready_sent", False):
            self.ready_sent = True
            self.send(0x83, 0x01)  # "ready", awaited for up to 500 ms (0x0801a7ee)
        elif t == 0x40:
            self.send(0x03)        # answer to the status query (0x080106f2)
        elif t == 0x04:
            self.send(*self.INFO)  # bulk read, >= 31 bytes within 100 ms (0x08010758)
        elif t == 0x80:
            self.send(0x05)        # Bank 1: link flush, acknowledged with 05 within ~100 ms (B2.26 0x080006c0)

    def wake(self):
        """PB6 pulsed low: the STM32 has something for the nRF (A2.49 0x0801a804). The nRF polls it with
        command 0x02 (guess, from the reply builder at 0x08010cd2)."""
        self.wakes = getattr(self, "wakes", 0) + 1
        self.send(0x02)

    def send(self, *bs):
        self.queue.extend(bs)
        self.next = self.m.now + self.GAP_US

    def tick(self):
        spi = self.m.spi
        if self.packet and self.m.now - getattr(self, "last_miso", 0) > 100:
            self.flush_packet()
        if not self.said_hello and spi.rx_ready():
            self.said_hello = True
            self.send(0x01)
        if self.queue and self.next is not None and self.m.now >= self.next and spi.rx_ready():
            spi.mosi(self.queue.popleft())
            self.next = self.m.now + self.GAP_US if self.queue else None

    def next_event(self):
        if self.packet:
            return self.m.now + 100
        if self.queue:
            return max(self.next or 0, self.m.now + 20)
        return None


class Machine:
    def __init__(self, flash, eeprom, trace=False):
        self.trace = trace
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.flash = bytearray(flash.ljust(0x20000, b"\xff"))
        uc.mem_map(0x00000000, 0x20000)
        uc.mem_map(FLASH, 0x20000)
        uc.mem_write(FLASH, bytes(self.flash))
        uc.mem_write(0, bytes(self.flash))
        uc.mem_map(EEPROM, 0x2000)
        uc.mem_write(EEPROM, bytes(eeprom).ljust(0x2000, b"\0"))
        uc.mem_map(RAM, 0x5000)
        uc.mem_map(0x1FF00000, 0x100000)  # system memory, option bytes, UID
        uc.mem_map(0x40000000, 0x40000)
        uc.mem_map(0x50000000, 0x2000)
        uc.mem_map(0xE0000000, 0x100000)

        self.now = 0.0              # emulated time, µs
        self.pending = set()
        self.enabled = set()
        self.active = []
        self.vtor = 0
        self.systick = {"ctrl": 0, "load": 0, "next": None}
        self.unknown = collections.Counter()
        self.ee_log = []
        self.resets = 0
        self.nrf = NRF(self)

        self.gpio = [GPIO(self, 0x50000000 + 0x400 * i) for i in range(8)]
        self.exti = EXTI(self, 0x40010400)
        self.timers = [Timer(self, 0x40000000, IRQ_TIM2), Timer(self, 0x40001000, IRQ_TIM6),
                       Timer(self, 0x40010800, IRQ_TIM21), Timer(self, 0x40011400, IRQ_TIM22)]
        self.spi = SPI(self, 0x40013000, IRQ_SPI1)
        self.adc = ADC(self, 0x40012400)
        self.flashif = Flash(self, 0x40022000)
        from usbdev import USB  # noqa: E402
        self.usb = USB(self, 0x40005C00)
        self.rcc = RCC(self, 0x40021000)
        self.periph = [*self.gpio, self.exti, *self.timers, self.spi, self.adc, self.flashif, self.usb,
                       self.rcc, PWR(self, 0x40007000)]
        self.by_page = {}
        for p in self.periph:
            for a in range(p.base, p.base + p.size, 0x400):
                self.by_page[a] = p
        self.usb.map_pma(self.by_page)
        self.generic = Peripheral(self, 0)

        uc.hook_add(UC_HOOK_MEM_READ, self._mmio_read, begin=0x40000000, end=0x5FFFFFFF)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._mmio_write, begin=0x40000000, end=0x5FFFFFFF)
        uc.hook_add(UC_HOOK_MEM_READ, self._ppb_read, begin=0xE000E000, end=0xE000EFFF)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._ppb_write, begin=0xE000E000, end=0xE000EFFF)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._ee_write, begin=EEPROM, end=EEPROM + 0x1FFF)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._flash_write, begin=FLASH, end=FLASH + 0x1FFFF)
        self.flash_log = collections.Counter()
        uc.hook_add(UC_HOOK_INTR, self._intr)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        self.stop_reason = None

        # board inputs
        self.dip = [1, 0, 0, 0, 1, 0]
        self.set_dip(self.dip)
        self.set_usb_power(True)
        self.keys = {}              # matrix cell (col*8+row) -> travel 0.0 (rest) .. 1.0 (bottom)

    # ---- board -----------------------------------------------------------------------------------------------
    def set_dip(self, sw):
        """sw[i] = 1: switch i+1 ON. ON pulls the pin low: SW1-SW5 = PA3-PA7, SW6 = PC4 (A2.49 0x0801c7b8)."""
        self.dip = list(sw)
        for i, pin in enumerate((3, 4, 5, 6, 7)):
            self._set_ext(0, pin, not sw[i])
        self._set_ext(2, 4, not sw[5])

    def set_usb_power(self, on):
        """USB cable (VBUS) sense: PC13, low while powered from USB (A2.49 0x0801d71c, Bank 1 0x0800dafc)."""
        self._set_ext(2, 13, not on)

    def _set_ext(self, port, pin, level):
        g = self.gpio[port]
        old = g.ext >> pin & 1
        g.ext = (g.ext & ~(1 << pin)) | (int(bool(level)) << pin)
        if old != (g.ext >> pin & 1):
            self.exti.edge(pin, bool(level))

    def gpio_changed(self, g):
        if g is self.gpio[1]:
            level = g.r[0x14] >> 6 & 1  # PB6: STM32 -> nRF wake/request line, pulsed low
            if level != getattr(self, "_pb6", 1):
                self._pb6 = level
                if not level:
                    self.nrf.wake()

    ROW_PINS = (0, 1, 2, 10, 11)  # PB, active low: matrix row 0..4 (A2.49 scan, 0x08014534)

    def selected_cell(self):
        """The matrix cell the firmware has selected: row = the PB row line driven low, column = PB15:12."""
        pb = self.gpio[1].r[0x14]
        rows = [r for r, pin in enumerate(self.ROW_PINS) if not pb >> pin & 1]
        if len(rows) != 1:
            return None
        return ((pb >> 12) & 0xF) * 8 + rows[0]

    def calibration(self, idx):
        """Per-key factory calibration from the EEPROM dump: T0 at 0x08081000, T1 at 0x08081100 (s16, index
        col*8+row). A2.49 registers a press when the reading exceeds T0+T1 and a release below T0+T1-50."""
        ee = self.uc.mem_read(EEPROM + 0x1000, 0x200)
        t0 = struct.unpack_from("<h", ee, 2 * idx)[0]
        t1 = struct.unpack_from("<h", ee, 0x100 + 2 * idx)[0]
        return t0, t1

    def adc_sample(self, chselr):
        idx = self.selected_cell()
        if idx is None or chselr != 0x2:
            return 0
        t0, t1 = self.calibration(idx)
        depth = self.keys.get(idx, 0.0) if isinstance(self.keys, dict) else (1.0 if idx in self.keys else 0.0)
        # a linear travel model between rest (T0) and bottom-out (T0 + T1 + 25% headroom)
        level = t0 + depth * (t1 * 1.25)
        return max(0, min(int(level), 0xFFF))

    # ---- MMIO ------------------------------------------------------------------------------------------------
    def _periph(self, addr):
        return self.by_page.get(addr & ~0x3FF)

    def _mmio_read(self, uc, access, addr, size, value, ud):
        base = addr & ~3
        p = self._periph(base)
        if p is None:
            p = self.generic
            self.unknown[("r", base)] += 1
            v = p.r[base]
        else:
            v = p.read(base - p.base)
        uc.mem_write(base, struct.pack("<I", v & 0xFFFFFFFF))

    def _mmio_write(self, uc, access, addr, size, value, ud):
        base = addr & ~3
        sh = (addr & 3) * 8
        mask = ((1 << (size * 8)) - 1) << sh
        p = self._periph(base)
        if p is None:
            self.unknown[("w", base)] += 1
            old = self.generic.r[base]
            self.generic.r[base] = (old & ~mask) | ((value << sh) & mask)
            return
        off = base - p.base
        old = p.raw(off) if hasattr(p, "raw") else p.r[off]
        new = (old & ~mask) | ((value << sh) & mask)
        if self.trace:
            log(f"  W {addr:#010x} <- {value:#x} pc={self.pc():#x}")
        p.write(off, new, old)

    # ---- NVIC / SysTick / SCB ---------------------------------------------------------------------------------
    def _ppb_read(self, uc, access, addr, size, value, ud):
        base = addr & ~3
        st = self.systick
        if base == 0xE000E010:
            v = st["ctrl"] | (st.pop("countflag", 0) << 16)
        elif base == 0xE000E014:
            v = st["load"]
        elif base == 0xE000E018:
            if st["next"] is None:
                v = 0
            else:
                per = (st["load"] + 1) / self.mhz()
                v = int(max(0, st["next"] - self.now) / per * (st["load"] + 1)) & 0xFFFFFF
        elif base == 0xE000ED00:
            v = 0x410CC601
        elif base == 0xE000ED08:
            v = self.vtor
        elif base in (0xE000E100, 0xE000E180):
            v = sum(1 << i for i in self.enabled)
        elif base in (0xE000E200, 0xE000E280):
            v = sum(1 << i for i in self.pending if i >= 0)
        else:
            v = struct.unpack("<I", uc.mem_read(base, 4))[0]
            return
        uc.mem_write(base, struct.pack("<I", v & 0xFFFFFFFF))

    def _ppb_write(self, uc, access, addr, size, value, ud):
        base = addr & ~3
        st = self.systick
        bits = {i for i in range(32) if value >> i & 1}
        if base == 0xE000E100:
            self.enabled |= bits
        elif base == 0xE000E180:
            self.enabled -= bits
        elif base == 0xE000E200:
            self.pending |= bits
        elif base == 0xE000E280:
            self.pending -= bits
        elif base == 0xE000E010:
            st["ctrl"] = value & 7
            st["next"] = self.now + (st["load"] + 1) / self.mhz() if value & 1 else None
        elif base == 0xE000E014:
            st["load"] = value & 0xFFFFFF
        elif base == 0xE000ED08:
            self.vtor = value
        elif base == 0xE000ED04:
            if value & (1 << 26):
                self.pending.add(SYSTICK)
            if value & (1 << 28):
                self.pending.add(PENDSV)
        elif base == 0xE000ED0C and (value >> 16) == 0x05FA and value & 4:
            self.stop_reason = "reset"
            uc.emu_stop()

    def pend(self, irq):
        self.pending.add(irq)

    def mhz(self):
        return self.rcc.sysclk_mhz()

    # ---- exceptions -----------------------------------------------------------------------------------------
    def pc(self):
        return self.uc.reg_read(UC_ARM_REG_PC)

    def _enter(self, exc):
        uc = self.uc
        sp = uc.reg_read(UC_ARM_REG_SP)
        xpsr = uc.reg_read(UC_ARM_REG_XPSR)
        align = 0
        if sp & 4:
            sp -= 4
            align = 1
        frame = [uc.reg_read(r) for r in FRAME_REGS] + [self.pc(), xpsr | align << 9]
        sp -= 32
        uc.mem_write(sp, struct.pack("<8I", *frame))
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_LR, 0xFFFFFFF9)
        handler = struct.unpack("<I", uc.mem_read(self.vtor + 4 * (exc + 16), 4))[0]
        uc.reg_write(UC_ARM_REG_PC, handler | 1)
        self.active.append(exc)

    def _exit(self):
        uc = self.uc
        sp = uc.reg_read(UC_ARM_REG_SP)
        vals = struct.unpack("<8I", uc.mem_read(sp, 32))
        sp += 32 + (4 if vals[7] & (1 << 9) else 0)
        for reg, v in zip(FRAME_REGS, vals):
            uc.reg_write(reg, v)
        uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_XPSR, vals[7] & ~(1 << 9))
        uc.reg_write(UC_ARM_REG_PC, vals[6] | 1)
        if self.active:
            self.active.pop()

    def _intr(self, uc, intno, ud):
        if intno == 8:      # EXCP_EXCEPTION_EXIT: branch to EXC_RETURN
            self._exit()
        elif intno == 2:    # SVC
            self._enter(SVCALL)
        elif intno == 7:    # EXCP_BKPT
            self.stop_reason = f"bkpt at {self.pc():#x}"
            uc.emu_stop()
        else:
            self.stop_reason = f"cpu exception {intno} at {self.pc():#x}"
            uc.emu_stop()

    def _unmapped(self, uc, access, addr, size, value, ud):
        self.stop_reason = f"unmapped access {addr:#x} at pc={self.pc():#x}"
        return False

    def _ee_write(self, uc, access, addr, size, value, ud):
        self.ee_log.append((self.now, addr, size, value & ((1 << (8 * size)) - 1), self.pc()))
        if self.trace:
            log(f"## EEPROM {addr:#010x} <- {value:#x} ({size} B) pc={self.pc():#x}")

    def _flash_write(self, uc, access, addr, size, value, ud):
        """Program memory. ERASE+PROG in PECR: the store erases the 128-byte page (erased flash reads 0 on the
        STM32L0). Otherwise the store programs (the write itself lands in mapped memory)."""
        pecr = self.flashif.r[0x04]
        if pecr & (1 << 9) and pecr & (1 << 3):
            uc.mem_write(addr & ~0x7F, bytes(128))  # the store itself then writes its value (HAL writes 0)
            self.flash_log["erase"] += 1
        else:
            self.flash_log["program"] += 1

    def deliver(self):
        if self.uc.reg_read(UC_ARM_REG_PRIMASK) & 1 or self.active:
            return
        cands = [e for e in self.pending if e < 0 or e in self.enabled]
        if not cands:
            return
        e = min(cands)  # system exceptions first, then lowest IRQ number (PFU leaves all priorities equal)
        self.pending.discard(e)
        self._enter(e)

    # ---- time -----------------------------------------------------------------------------------------------
    def _tick(self):
        st = self.systick
        if st["next"] is not None and self.now >= st["next"]:
            per = (st["load"] + 1) / self.mhz()
            while st["next"] <= self.now:
                st["next"] += per
            st["countflag"] = 1
            if st["ctrl"] & 2:
                self.pending.add(SYSTICK)
        for t in self.timers:
            t.tick()
        self.usb.tick()
        self.nrf.tick()

    def _next_event(self):
        ev = [t.next for t in self.timers if t.next is not None]
        if self.systick["next"] is not None:
            ev.append(self.systick["next"])
        for u in (self.usb.next_event(), self.nrf.next_event()):
            if u is not None:
                ev.append(u)
        return min(ev) if ev else self.now + 1000

    def _sleeping(self):
        pc = self.pc() & ~1
        return struct.unpack("<H", self.uc.mem_read(pc - 2, 2))[0] == 0xBF30  # just executed WFI

    def reset(self):
        """Power-on / system reset: Bank 1 runs from 0x08000000 (the boot alias at 0)."""
        self.resets += 1
        self.vtor = 0
        self.active.clear()
        self.pending.clear()
        self.enabled.clear()
        self.systick.update(ctrl=0, load=0, next=None)
        for t in self.timers:
            t.r.clear()
            t.next = None
        self.usb.reset_hw()
        sp, pc = struct.unpack("<2I", self.uc.mem_read(0, 8))
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.uc.reg_write(UC_ARM_REG_PC, pc)

    def run(self, us, until=None):
        """Run for `us` µs of emulated time (or until until() is true). Returns False on a fault."""
        end = self.now + us
        while self.now < end:
            if until is not None and until():
                return True
            nxt = min(self._next_event(), end)
            span = max(nxt - self.now, 1.0)
            self.stop_reason = None
            try:
                self.uc.emu_start(self.pc() | 1, 0xFFFFFFFF, count=max(int(span * self.mhz() / CPI), 1))
            except UcError as e:
                log(f"!! {e} at pc={self.pc():#x}")
                return False
            if self.stop_reason == "reset":
                log(f"== system reset requested at {self.now / 1e3:.1f} ms (pc {self.pc():#x}, lr "
                f"{self.uc.reg_read(UC_ARM_REG_LR):#x})")
                self.on_reset()
                continue
            if self.stop_reason:
                log(f"!! {self.stop_reason}")
                return False
            # WFI: the core sleeps until the next event; otherwise the slice ran in full
            self.now = nxt
            self._tick()
            self.deliver()
        return True

    def on_reset(self):
        """NVIC_SystemReset: USB drops, the core restarts in Bank 1. The nRF52832 is restarted with it (its
        hello is what the application waits for at boot)."""
        self.usb.disconnect()
        self.nrf = NRF(self)
        self.spi.rx.clear()
        self.reset()

    # ---- EEPROM ---------------------------------------------------------------------------------------------
    def eeprom(self):
        return bytes(self.uc.mem_read(EEPROM, EEPROM_SIZE))


class Hybrid(Machine):
    """The board plus a host-side view: boot it, talk to the vendor interface, watch HID reports."""

    VENDOR_OUT, VENDOR_IN = 0x04, 0x83

    def __init__(self, flash, eeprom, **kw):
        super().__init__(flash, eeprom, **kw)
        self.reports = collections.defaultdict(collections.deque)  # IN endpoint -> received reports
        h = self.usb.host
        for ep in (0x81, 0x82, 0x83):
            h.interrupt_in[ep] = (lambda ep: lambda d: self.reports[ep].append((self.now, bytes(d))))(ep)

    def boot(self, timeout_ms=5000):
        self.reset()
        ok = self.run(timeout_ms * 1000, until=lambda: self.usb.host.state == "configured")
        if self.usb.host.state != "configured":
            raise RuntimeError(f"did not enumerate (ok={ok}, usb={self.usb.host.state})")
        return self

    def send(self, data, timeout_ms=2000):
        """One 64-byte output report on the vendor OUT endpoint. Returns once the device has taken it."""
        done = []
        self.usb.host.submit(self.usb.host.interrupt_out(self.VENDOR_OUT, bytes(data).ljust(64, b"\0")),
                             lambda r: done.append(r))
        self.run(timeout_ms * 1000, until=lambda: done)
        if not done:
            raise TimeoutError("vendor OUT not accepted")
        if isinstance(done[0], Exception):
            raise done[0]

    def request(self, cmd, chunk=0, payload=b"", replies=1, timeout_ms=2000):
        """AA AA <cmd> <chunk> <len> <payload>; waits for `replies` input reports on the vendor IN endpoint."""
        q = self.reports[self.VENDOR_IN]
        q.clear()
        self.send(bytes([0xAA, 0xAA, cmd, chunk, len(payload)]) + bytes(payload))
        self.run(timeout_ms * 1000, until=lambda: len(q) >= replies)
        return [d for _, d in q]

    def power_cycle(self, off_ms=1000, timeout_ms=5000):
        """Unplug and replug: RAM and peripherals are lost, flash and data EEPROM are kept."""
        self.usb.disconnect()
        self.now += off_ms * 1000
        self.nrf = NRF(self)
        self.uc.mem_write(RAM, bytes(0x5000))
        for g in self.gpio:
            g.r.clear()
        for p in (self.spi, self.adc, self.exti):
            p.r.clear()
        self.spi.rx.clear()
        return self.boot(timeout_ms)

    # ---- keys ----------------------------------------------------------------------------------------------------
    MATRIX_TABLE = 0x0801D9AC  # A2.49: 120 bytes, col*8+row -> PFU keymap position (0 = no key)

    def matrix_table(self):
        return bytes(self.uc.mem_read(self.MATRIX_TABLE, 120))

    def cell_of_position(self, pos):
        t = self.matrix_table()
        return t.index(pos) if pos and pos in t else None

    def press(self, pos, depth=1.0):
        """Press the key at PFU keymap position `pos` (69 = Esc ... 1 = Right)."""
        cell = self.cell_of_position(pos)
        if cell is None:
            raise ValueError(f"no key at position {pos}")
        self.keys[cell] = depth

    def release(self, pos):
        self.keys.pop(self.cell_of_position(pos), None)

    def tap(self, pos, ms=60):
        self.press(pos)
        self.wait(ms)
        self.release(pos)
        self.wait(ms)

    def wait(self, ms):
        self.run(ms * 1000)


def load_images(args):
    if args.flash:
        flash = open(args.flash, "rb").read()
        if len(flash) != 0x20000:
            sys.exit("--flash must be the 128 KB dump (Bank 1 + Bank 2)")
    else:
        hfb = open(args.app, "rb").read()
        app = hfb[4:0x10004]
        # No Bank 1: the application starts directly from reset (Bank 1 would start it when its boot checks pass).
        # Any reset (E0, E4) restarts the application; there is no updater to fall back to.
        flash = bytearray(0x20000)
        flash[0:0xC0] = app[0:0xC0]  # the application's vector table stands in for Bank 1's
        flash[0x10000:0x20000] = app
        flash = bytes(flash)
    eeprom = open(args.eeprom, "rb").read()
    if len(eeprom) != EEPROM_SIZE:
        sys.exit("--eeprom must be the 6 KB data EEPROM dump")
    return flash, eeprom


def cmd_info(m, a):
    """Boot, enumerate and print what a host would see."""
    h = m.usb.host
    d = h.descriptors
    log(f"enumerated at {m.now / 1e3:.0f} ms: {d['strings']}, VID:PID "
        f"{struct.unpack_from('<H', d['device'], 8)[0]:04x}:{struct.unpack_from('<H', d['device'], 10)[0]:04x}")
    for itf in h.config["interfaces"]:
        log(f"  interface {itf['num']}: report descriptor {len(d['reports'][itf['num']])} B, "
            f"country {itf.get('country')}, endpoints {[hex(e['addr']) for e in itf['eps']]}")
    m.wait(1500)
    info = m.request(0x02)[0]
    ver = lambda b: f"{b[0]:X}{b[1]:x}.{b[2]:x}{b[3]:x}"  # noqa: E731
    log(f"  02: type {info[6:26].rstrip(bytes(1)).decode()}, revision {info[26:30].rstrip(bytes(1)).decode()}, "
        f"app {ver(info[46:50])}, boot {ver(info[54:58])}, running {'updater' if info[62] else 'application'}")
    log(f"  05: DIP {list(m.request(0x05)[0][6:12])}  06: mode {m.request(0x06)[0][6]}  "
        f"09: sleep {m.request(0x09)[0][6]} min")


def cmd_apply(m, a):
    """Replay the official tool's apply sequence for an openhhkb-json keymap (01 02 05 06, 86 x6, 04, 07, 01)."""
    km = json.load(open(a.keymap))["keymap"]
    m.wait(1500)
    mode = a.mode if a.mode is not None else m.request(0x06)[0][6]
    for cmd, pl in ((0x01, b"\x00"), (0x02, b""), (0x05, b""), (0x06, b"")):
        m.request(cmd, 0, pl)
    for fn, layer in ((0, "normal"), (1, "fn")):
        k = bytes(km[layer])
        for chunk, part in ((0x41, bytes([mode, fn]) + k[0:57]), (0x82, k[57:116]), (0xC3, k[116:128])):
            r = m.request(0x86, chunk, part)
            if not r or r[0][3]:
                sys.exit(f"86 {chunk:#x} refused: {r[0][:6].hex(' ') if r else 'no reply'}")
    for cmd, pl in ((0x04, b""), (0x07, bytes([mode])), (0x01, b"\x01")):
        m.request(cmd, 0, pl)
    m.wait(2000)
    log(f"applied {a.keymap} to profile {mode}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--flash", help="128 KB flash dump (Bank 1 + Bank 2)")
    src.add_argument("--app", help="official .hfb (application only, no Bank 1)")
    ap.add_argument("--eeprom", required=True, help="6 KB data EEPROM dump")
    ap.add_argument("--dip", default="100010", help="DIP switches SW1..SW6, 1 = ON (default: 100010)")
    ap.add_argument("--power-cycles", type=int, default=0, help="unplug/replug this many times at the end")
    ap.add_argument("--save", help="write the resulting EEPROM here")
    ap.add_argument("--expect", help="compare the resulting EEPROM with this dump")
    ap.add_argument("--trace", action="store_true", help="log every peripheral write")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("info", help="boot and print what the host sees (default)")
    p = sub.add_parser("apply", help="apply a keymap JSON with the official tool's sequence")
    p.add_argument("keymap")
    p.add_argument("--mode", type=int, help="profile (default: the keyboard's current mode)")
    a = ap.parse_args()

    flash, ee = load_images(a)
    m = Hybrid(flash, ee, trace=a.trace)
    m.set_dip([int(c) for c in a.dip])
    m.boot()
    (cmd_apply if a.cmd == "apply" else cmd_info)(m, a)
    for _ in range(a.power_cycles):
        m.power_cycle()
        m.wait(2000)
    out = m.eeprom()
    changed = [i for i in range(EEPROM_SIZE) if out[i] != ee[i]]
    log(f"EEPROM: {len(changed)} bytes changed by the firmware")
    if a.save:
        if pathlib.Path(a.save).resolve() == pathlib.Path(a.eeprom).resolve():
            sys.exit("--save must not overwrite the input dump")
        pathlib.Path(a.save).write_bytes(out)
        log(f"saved to {a.save}")
    if a.expect:
        want = open(a.expect, "rb").read()
        diff = [i for i in range(EEPROM_SIZE) if out[i] != want[i]]
        log(f"compared with {a.expect}: {'identical' if not diff else f'{len(diff)} bytes differ'}")
        for i in diff[:32]:
            log(f"  {EEPROM + i:#010x}: emulated {out[i]:02x}, expected {want[i]:02x}")
        sys.exit(1 if diff else 0)


if __name__ == "__main__":
    main()
