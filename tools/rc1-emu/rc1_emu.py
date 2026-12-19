"""Emulator of the REALFORCE RC1 (STM32L433RCT6) running Topre's own application image from an .rfb.

Built from the Hybrid emulator (tools/hybrid-emu). Peripherals are modelled only as far as the application needs to
boot, enumerate on USB, answer its vendor interface and take a system reset. See README.md.
"""
import collections, ctypes, struct, sys, os
sys.path.insert(0, os.environ.get("HYBRID_EMU", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hybrid-emu")))
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS
from unicorn import UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_INTR, UC_HOOK_MEM_UNMAPPED, UC_HOOK_CODE
from unicorn.arm_const import *
import usbdev

FLASH, RAM, SRAM2 = 0x08000000, 0x20000000, 0x10000000
FLASH_SIZE, RAM_SIZE, SRAM2_SIZE = 0x40000, 0x10000, 0x4000
APP = 0x08010000
USB_BASE, PMA_BASE = 0x40006800, 0x40006C00
IRQ_USB = 67
SYSTICK, PENDSV, SVCALL = -1, -2, -5
FRAME_REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R12, UC_ARM_REG_LR)
CPI = 1.25


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Peripheral:
    name = "?"

    def __init__(self, m, base, size=0x400):
        self.m, self.base, self.size = m, base, size
        self.r = collections.defaultdict(int)

    def read(self, off):
        return self.r[off]

    def write(self, off, value, old):
        self.r[off] = value


class RCC(Peripheral):
    """STM32L4 RCC: every oscillator and the PLL are ready as soon as they are switched on."""

    def __init__(self, m, base):
        super().__init__(m, base)
        self.r[0x00] = 0x63      # CR reset: MSION, MSIRDY, MSIRANGE 6 (4 MHz)
        self.r[0x0C] = 0x1000

    def sysclk_mhz(self):
        sw = self.r[0x08] & 3
        msi = [0.1, 0.2, 0.4, 0.8, 1, 2, 4, 8, 16, 24, 32, 48][min((self.r[0x00] >> 4) & 0xF, 11)]
        if sw == 0:
            return msi
        if sw == 1:
            return 16
        if sw == 2:
            return 8
        p = self.r[0x0C]
        src = {1: msi, 2: 16, 3: 8}.get(p & 3, 16)
        m = ((p >> 4) & 7) + 1
        n = (p >> 8) & 0x7F
        r = (((p >> 25) & 3) + 1) * 2
        return max(src / m * n / r, 1)

    def read(self, off):
        v = self.r[off]
        if off == 0x00:
            v &= ~(1 << 1 | 1 << 10 | 1 << 17 | 1 << 25 | 1 << 27)  # RDY bits are read-only: never the stored ones
        if off in (0x90, 0x94, 0x98):
            v &= ~2
        if off == 0x00:  # CR: MSIRDY<-MSION, HSIRDY<-HSION, HSERDY<-HSEON, PLLRDY<-PLLON, PLLSAI1RDY
            v |= (v & 1) << 1 | (v & (1 << 8)) << 2 | (v & (1 << 16)) << 1 | (v & (1 << 24)) << 1 | (v & (1 << 26)) << 1
        elif off == 0x08:  # CFGR: SWS follows SW
            v = (v & ~0xC) | (v & 3) << 2
        elif off == 0x90:  # BDCR: LSERDY<-LSEON
            v |= (v & 1) << 1
        elif off == 0x94:  # CSR: LSIRDY<-LSION
            v |= (v & 1) << 1
        elif off == 0x98:  # CRRCR: HSI48RDY<-HSI48ON
            v |= (v & 1) << 1
        return v


class PWR(Peripheral):
    def read(self, off):
        if off == 0x14:  # SR2: VOSF, REGLPF never busy
            return 0
        return self.r[off]


class Flash(Peripheral):
    """STM32L4 flash interface: unlock keys, page erase (2 KB, to FF) on STRT, programming lands in memory."""

    def __init__(self, m, base):
        super().__init__(m, base)
        self.r[0x14] = 0xC0000000  # CR: LOCK, OPTLOCK
        self.keys = []

    def read(self, off):
        if off == 0x10:
            return self.r[0x10] & ~(1 << 16)  # SR: never BSY
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x08:  # KEYR
            self.keys = (self.keys + [value])[-2:]
            if self.keys == [0x45670123, 0xCDEF89AB]:
                self.r[0x14] &= ~(1 << 31)
            return
        if off == 0x10:  # SR: rc_w1
            self.r[0x10] = old & ~value
            return
        if off == 0x14:
            if value & (1 << 31):
                self.r[0x14] = value
                return
            self.r[0x14] = value
            if value & (1 << 16) and value & 2:  # STRT + PER
                page = (value >> 3) & 0xFF
                addr = FLASH + page * 0x800
                self.m.uc.mem_write(addr, b"\xff" * 0x800)
                self.m.flash_log.append((self.m.now, "erase", addr, self.m.pc()))
                self.r[0x14] &= ~(1 << 16)
                self.r[0x10] |= 1  # EOP
            return
        self.r[off] = value


class GPIO(Peripheral):
    def __init__(self, m, base):
        super().__init__(m, base)
        self.ext = 0xFFFF

    def read(self, off):
        if off == 0x10:  # IDR: outputs read back, inputs from the board
            moder = self.r[0x00]
            v = 0
            for pin in range(16):
                mode = (moder >> (2 * pin)) & 3
                bit = (self.r[0x14] if mode == 1 else self.ext) >> pin & 1
                v |= bit << pin
            return v
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x18:  # BSRR
            self.r[0x14] = (self.r[0x14] | (value & 0xFFFF)) & ~(value >> 16)
            return
        if off == 0x28:  # BRR
            self.r[0x14] &= ~value
            return
        self.r[off] = value


class Timer(Peripheral):
    def __init__(self, m, base, irq):
        super().__init__(m, base)
        self.irq, self.next = irq, None

    def period_us(self):
        return ((self.r[0x28] + 1) * (self.r[0x2C] + 1)) / self.m.mhz()

    def read(self, off):
        if off == 0x24:
            if self.next is None:
                return self.r[0x24]
            per = self.period_us()
            left = max(0.0, self.next - self.m.now)
            return int((1 - left / per) * (self.r[0x2C] + 1)) % (self.r[0x2C] + 1 or 1)
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x10:
            self.r[0x10] = old & value
            return
        self.r[off] = value
        if off == 0x00:
            if value & 1 and (self.next is None or not old & 1):
                self.next = self.m.now + self.period_us()
            elif not value & 1:
                self.next = None
        if off == 0x14 and value & 1:
            self.r[0x24] = 0

    def tick(self):
        if self.next is not None and self.m.now >= self.next:
            per = max(self.period_us(), 1.0)
            while self.next <= self.m.now:
                self.next += per
            self.r[0x10] |= 1
            if self.r[0x0C] & 1 and self.irq is not None:
                self.m.pend(self.irq)


class SPI(Peripheral):
    """SPI master: every byte goes out at once and the slave answers with miso(byte) (default 0)."""

    def __init__(self, m, base):
        super().__init__(m, base)
        self.rx = collections.deque()
        self.count = 0
        self.miso = lambda b: 0

    def read(self, off):
        if off == 0x08:  # SR: TXE, RXNE while data waits, FRLVL
            return 0x2 | (1 if self.rx else 0) | (min(len(self.rx), 3) << 9)
        if off == 0x0C:
            return self.rx.popleft() if self.rx else 0
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x0C:
            self.count += 1
            self.rx.append(self.miso(value & 0xFF) & 0xFF)
            return
        self.r[off] = value


class L4USB(usbdev.USB):
    def map_pma(self, by_page):
        by_page[PMA_BASE] = L4PMA(self)

    def update_irq(self):
        if self.istr() & self.r[0x40] & 0xFF80:
            self.m.pend(IRQ_USB)


class L4PMA(usbdev.PMAView):
    def __init__(self, usb):
        super().__init__(usb)
        self.base = PMA_BASE


class Machine:
    def __init__(self, flash, trace=False):
        self.trace = trace
        self.uc = uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M4)
        self._flash_buf = ctypes.create_string_buffer(bytes(flash).ljust(FLASH_SIZE, b"\xff"), FLASH_SIZE)
        uc.mem_map_ptr(0x00000000, FLASH_SIZE, 7, ctypes.addressof(self._flash_buf))
        uc.mem_map_ptr(FLASH, FLASH_SIZE, 7, ctypes.addressof(self._flash_buf))
        self._ram = ctypes.create_string_buffer(RAM_SIZE)
        uc.mem_map_ptr(RAM, RAM_SIZE, 7, ctypes.addressof(self._ram))
        uc.mem_map_ptr(SRAM2, SRAM2_SIZE, 7, ctypes.addressof(self._ram) + 0xC000)  # SRAM2 alias
        uc.mem_map(0x1FFF0000, 0x10000)  # system memory, OTP, UID, flash size, option bytes
        uc.mem_write(0x1FFF7590, bytes(range(0x30, 0x3C)))   # made-up 96-bit UID
        uc.mem_write(0x1FFF75E0, struct.pack("<H", 256))      # flash size, KB
        uc.mem_map(0x40000000, 0x40000)
        uc.mem_map(0x48000000, 0x2000)
        uc.mem_map(0x50000000, 0x70000)
        uc.mem_map(0xE0000000, 0x100000)

        self.now = 0.0
        self.pending, self.enabled, self.active = set(), set(), []
        self.vtor = 0
        self.systick = {"ctrl": 0, "load": 0, "next": None}
        self.unknown = collections.Counter()
        self.flash_log = []
        self.resets = 0
        self.gpio = [GPIO(self, 0x48000000 + 0x400 * i) for i in range(8)]
        self.timers = [Timer(self, 0x40000000, 28), Timer(self, 0x40001000, 54), Timer(self, 0x40001400, 55),
                       Timer(self, 0x40012C00, 25), Timer(self, 0x40014000, 24), Timer(self, 0x40014400, 25)]
        self.rcc = RCC(self, 0x40021000)
        self.flashif = Flash(self, 0x40022000)
        self.usb = L4USB(self, USB_BASE)
        self.spi = SPI(self, 0x40013000)
        self.periph = [*self.gpio, *self.timers, self.rcc, self.flashif, self.usb, self.spi, PWR(self, 0x40007000)]
        self.by_page = {}
        for p in self.periph:
            for a in range(p.base, p.base + p.size, 0x400):
                self.by_page[a] = p
        self.usb.map_pma(self.by_page)
        self.generic = Peripheral(self, 0)
        for lo, hi in ((0x40000000, 0x4003FFFF), (0x48000000, 0x48001FFF), (0x50000000, 0x5006FFFF)):
            uc.hook_add(UC_HOOK_MEM_READ, self._mmio_read, begin=lo, end=hi)
            uc.hook_add(UC_HOOK_MEM_WRITE, self._mmio_write, begin=lo, end=hi)
        uc.hook_add(UC_HOOK_MEM_READ, self._ppb_read, begin=0xE000E000, end=0xE000EFFF)
        uc.hook_add(UC_HOOK_MEM_READ, self._dwt_read, begin=0xE0001004, end=0xE0001007)
        self._dwt = [None, 0]  # [now at the last read, reads since now changed]
        uc.hook_add(UC_HOOK_MEM_WRITE, self._ppb_write, begin=0xE000E000, end=0xE000EFFF)
        uc.hook_add(UC_HOOK_MEM_WRITE, self._flash_write, begin=FLASH, end=FLASH + FLASH_SIZE - 1)
        uc.hook_add(UC_HOOK_INTR, self._intr)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        self.stop_reason = None
        self.halted = None
        self.stand_in_bootloader = False
        self.repoll = False   # dmk-rc1: see _ppb_write (ICSR)
        self.set_usb_power(True)

    def set_usb_power(self, on):
        """USB cable present: PC6 reads low (A0.12 0x08015ce4 reads PC6 at mode select; low = start USB)."""
        g = self.gpio[2]
        g.ext = (g.ext & ~(1 << 6)) | (0 if on else 1 << 6)

    # ---- MMIO ------------------------------------------------------------------------------------------------
    def _periph(self, addr):
        return self.by_page.get(addr & ~0x3FF)

    def _mmio_read(self, uc, access, addr, size, value, ud):
        base = addr & ~3
        p = self._periph(base)
        if p is None:
            self.unknown[("r", base)] += 1
            v = self.special_read(base)
            if v is None:
                v = self.generic.r[base]
        else:
            v = p.read(base - p.base)
        uc.mem_write(base, struct.pack("<I", v & 0xFFFFFFFF))

    def special_read(self, base):
        return None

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
        p.write(off, (old & ~mask) | ((value << sh) & mask), old)

    # ---- NVIC / SysTick / SCB --------------------------------------------------------------------------------
    def _dwt_read(self, uc, access, addr, size, value, ud):
        """DWT_CYCCNT: cycles since reset at the current clock. Time only moves between run slices, so each read in a
        slice adds 8 cycles (one turn of a busy-wait loop); busy-waits on the counter then end."""
        if self._dwt[0] != self.now:
            self._dwt = [self.now, 0]
        self._dwt[1] += 1
        uc.mem_write(0xE0001004, struct.pack("<I", (int(self.now * self.mhz()) + 8 * self._dwt[1]) & 0xFFFFFFFF))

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
            v = 0x410FC241  # Cortex-M4 r0p1
        elif base == 0xE000ED08:
            v = self.vtor
        elif base == 0xE000ED0C:
            v = 0xFA050000 | getattr(self, "prigroup", 0)
        elif 0xE000E100 <= base < 0xE000E180:
            v = sum(1 << i for i in range(32) if i + 32 * ((base - 0xE000E100) // 4) in self.enabled)
        elif 0xE000E180 <= base < 0xE000E200:
            v = sum(1 << i for i in range(32) if i + 32 * ((base - 0xE000E180) // 4) in self.enabled)
        elif 0xE000E200 <= base < 0xE000E300:
            k = ((base - 0xE000E200) % 0x80) // 4
            v = sum(1 << i for i in range(32) if i + 32 * k in self.pending)
        else:
            return
        uc.mem_write(base, struct.pack("<I", v & 0xFFFFFFFF))

    def _ppb_write(self, uc, access, addr, size, value, ud):
        base = addr & ~3
        st = self.systick
        if 0xE000E100 <= base < 0xE000E300:
            k = ((base - 0xE000E100) % 0x80) // 4
            bits = {i + 32 * k for i in range(32) if value >> i & 1}
            grp = (base - 0xE000E100) // 0x80
            [self.enabled.__ior__, self.enabled.__isub__, self.pending.__ior__, self.pending.__isub__][grp](bits)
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
            if value & (5 << 26) and not self.active:   # dmk-rc1: a software-pended exception is taken now, not at the next tick boundary
                self.repoll = self.pc()   # the store's address: emu_stop leaves the PC on it
                uc.emu_stop()
        elif base == 0xE000ED0C and (value >> 16) == 0x05FA:
            self.prigroup = value & 0x700
            if value & 4:   # SYSRESETREQ: write-only, never read back
                self.stop_reason = "reset"
                uc.emu_stop()

    def pend(self, irq):
        self.pending.add(irq)

    def mhz(self):
        return self.rcc.sysclk_mhz()

    # ---- exceptions ------------------------------------------------------------------------------------------
    def pc(self):
        return self.uc.reg_read(UC_ARM_REG_PC)

    def _enter(self, exc):
        uc = self.uc
        # dmk-rc1: an RTOS runs its tasks on PSP. From thread mode with CONTROL.SPSEL set, the frame goes on PSP,
        # EXC_RETURN is 0xFFFFFFFD and the handler runs on MSP (Topre's A0.12 never uses PSP, so it saw no change).
        use_psp = not self.active and uc.reg_read(UC_ARM_REG_CONTROL) & 2
        if use_psp:
            uc.reg_write(UC_ARM_REG_CONTROL, uc.reg_read(UC_ARM_REG_CONTROL) & ~2)  # handler mode: SP is MSP
            sp = uc.reg_read(UC_ARM_REG_PSP)
        else:
            sp = uc.reg_read(UC_ARM_REG_SP)
        xpsr = uc.reg_read(UC_ARM_REG_XPSR)
        align = 0
        if sp & 4:
            sp -= 4
            align = 1
        frame = [uc.reg_read(r) for r in FRAME_REGS] + [self.pc(), xpsr | align << 9]
        sp -= 32
        uc.mem_write(sp, struct.pack("<8I", *frame))
        if use_psp:
            uc.reg_write(UC_ARM_REG_PSP, sp)
            uc.reg_write(UC_ARM_REG_LR, 0xFFFFFFFD)
        else:
            uc.reg_write(UC_ARM_REG_SP, sp)
            uc.reg_write(UC_ARM_REG_LR, 0xFFFFFFF1 if self.active else 0xFFFFFFF9)
        handler = struct.unpack("<I", uc.mem_read(self.vtor + 4 * (exc + 16), 4))[0]
        uc.reg_write(UC_ARM_REG_PC, handler | 1)
        self.active.append(exc)

    def _exit(self):
        uc = self.uc
        exc_return = self.pc() | 1
        to_psp = (exc_return & 0xF) == 0xD   # dmk-rc1: return to thread mode on PSP (FreeRTOS tasks)
        sp = uc.reg_read(UC_ARM_REG_PSP) if to_psp else uc.reg_read(UC_ARM_REG_SP)
        vals = struct.unpack("<8I", uc.mem_read(sp, 32))
        sp += 32 + (4 if vals[7] & (1 << 9) else 0)
        for reg, v in zip(FRAME_REGS, vals):
            uc.reg_write(reg, v)
        if to_psp:
            uc.reg_write(UC_ARM_REG_PSP, sp)
            uc.reg_write(UC_ARM_REG_CONTROL, uc.reg_read(UC_ARM_REG_CONTROL) | 2)  # thread mode: SP is PSP
        else:
            uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_XPSR, vals[7] & ~(1 << 9))
        uc.reg_write(UC_ARM_REG_PC, vals[6] | 1)
        if self.active:
            self.active.pop()
        self.deliver()  # tail-chaining: a pending exception runs straight after the one that returned

    def _intr(self, uc, intno, ud):
        if intno == 8:
            self._exit()
        elif intno == 2:
            self._enter(SVCALL)
        elif intno == 7:
            self.stop_reason = f"bkpt at {self.pc():#x}"
            uc.emu_stop()
        else:
            self.stop_reason = f"cpu exception {intno} at {self.pc():#x}"
            uc.emu_stop()

    def _unmapped(self, uc, access, addr, size, value, ud):
        self.stop_reason = f"unmapped access {addr:#x} at pc={self.pc():#x}"
        return False

    def _flash_write(self, uc, access, addr, size, value, ud):
        self.flash_log.append((self.now, "program", addr, value & ((1 << 8 * size) - 1), self.pc()))

    def prio(self, e):
        """Priority from the NVIC IPR / SCB SHPR bytes the firmware wrote (4 bits on the STM32L4)."""
        addr = {SYSTICK: 0xE000ED23, PENDSV: 0xE000ED22, SVCALL: 0xE000ED1F}.get(e, 0xE000E400 + e)
        return self.uc.mem_read(addr, 1)[0] >> 4

    def deliver(self):
        if self.uc.reg_read(UC_ARM_REG_PRIMASK) & 1:
            return
        cands = [e for e in self.pending if e < 0 or e in self.enabled]
        if not cands:
            return
        e = min(cands, key=lambda x: (self.prio(x), x))
        basepri = self.uc.reg_read(UC_ARM_REG_BASEPRI) & 0xFF   # dmk-rc1: FreeRTOS critical sections mask by BASEPRI
        if basepri and (self.prio(e) << 4) >= basepri:
            return
        if self.active and self.prio(e) >= self.prio(self.active[-1]):
            return  # no preemption at the same or a lower priority
        self.pending.discard(e)
        self._enter(e)

    # ---- time ------------------------------------------------------------------------------------------------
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

    def _next_event(self):
        ev = [t.next for t in self.timers if t.next is not None]
        if self.systick["next"] is not None:
            ev.append(self.systick["next"])
        u = self.usb.next_event()
        if u is not None:
            ev.append(u)
        return min(ev) if ev else self.now + 1000

    def reset(self):
        self.resets += 1
        self.vtor = 0
        self.prigroup = 0
        self.active.clear()
        self.pending.clear()
        self.enabled.clear()
        self.systick.update(ctrl=0, load=0, next=None)
        for t in self.timers:
            t.r.clear()
            t.next = None
        self.usb.reset_hw()
        # Peripherals with no model of their own (ADC, DMA, EXTI...) are plain memory: back to zero.
        for lo, n in ((0x40000000, 0x40000), (0x48000000, 0x2000), (0x50000000, 0x70000)):
            self.uc.mem_write(lo, bytes(n))
        self.generic.r.clear()
        # A system reset puts every peripheral back to its reset values (SRAM and flash keep their contents).
        for per in self.periph:
            if per is self.usb:
                continue
            keep = {k: getattr(per, k) for k in ("ext", "irq") if hasattr(per, k)}
            per.__init__(self, per.base, *([keep["irq"]] if "irq" in keep else []))
            if "ext" in keep:
                per.ext = keep["ext"]
        # RCC_CSR reset flags: BOR+PIN at power-on, SFT+PIN after SYSRESETREQ (MSISRANGE 6 in both)
        self.rcc.r[0x94] = 0x0C000600 if self.resets == 1 else 0x14000600
        sp, pc = struct.unpack("<2I", self.uc.mem_read(0, 8))
        self.uc.reg_write(UC_ARM_REG_CONTROL, 0)   # dmk-rc1: back to MSP, privileged
        self.uc.reg_write(UC_ARM_REG_BASEPRI, 0)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.uc.reg_write(UC_ARM_REG_PC, pc)

    def run(self, us, until=None):
        end = self.now + us
        if self.halted:
            self.now = end
            return True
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
                log(f"== system reset requested at {self.now / 1e3:.1f} ms (pc {self.pc():#x})")
                self.on_reset()
                if self.halted:
                    return True
                continue
            if self.stop_reason:
                log(f"!! {self.stop_reason}")
                return False
            if self.repoll:   # dmk-rc1: stopped early so a pended PendSV (an RTOS yield) is taken at once
                if self.pc() == self.repoll:   # step over the ICSR store, or the PendSV return would redo it
                    hw = struct.unpack("<H", self.uc.mem_read(self.pc(), 2))[0]
                    self.uc.reg_write(UC_ARM_REG_PC, (self.pc() + (4 if hw >> 11 in (0x1D, 0x1E, 0x1F) else 2)) | 1)
                self.repoll = False
                self.now = min(self.now + 1.0, nxt)   # charge 1 us; the instructions run are not counted
                if self.now >= nxt:
                    self._tick()
                self.deliver()
                continue
            self.now = nxt
            self._tick()
            self.deliver()
        return True

    def on_reset(self):
        """SYSRESETREQ. Topre's bootloader is not in the .rfb, so there is none here: the application's own vector
        table stands at 0x08000000 and starts again. With the boot record asking for an update, A0.12 then enumerates
        but never reaches its main loop (its vendor OUT endpoint stays NAK). With stand_in_bootloader set, the machine
        halts there instead (halted = "updater"), so a model of the updater can take over."""
        self.usb.disconnect()
        if self.stand_in_bootloader and self.update_requested():
            self.halted = "updater"
            log("== boot record asks for an update: halting for the updater model")
            return
        self.reset()

    RECORD = 0x08030800   # A0.12's journaled boot record page; byte 2 = 1 after E0 (update requested)

    def update_requested(self):
        return self.uc.mem_read(self.RECORD + 2, 1)[0] == 1


def load_app(rfb):
    """The application from an .rfb, with no Topre bootloader: its own vector table stands in at 0x08000000."""
    app = rfb[4:0x20004]
    flash = bytearray(b"\xff" * FLASH_SIZE)
    flash[0:0x200] = app[0:0x200]
    flash[0x10000:0x30000] = app
    return bytes(flash)


def load_flash(dump):
    """A full 256 KB flash dump (Topre's bootloader at 0x08000000 included), if one is ever read off a real RC1."""
    if len(dump) != FLASH_SIZE:
        raise ValueError(f"flash dump is {len(dump)} B, expected {FLASH_SIZE}")
    return bytes(dump)


class RC1(Machine):
    """The board plus a host-side view: boot, talk to the vendor interface (2), watch HID reports."""

    def __init__(self, flash, **kw):
        super().__init__(flash, **kw)
        self.reports = collections.defaultdict(collections.deque)
        self.usb.host.on_enumerated = self._enumerated

    def _enumerated(self, h):
        for itf in h.config["interfaces"]:
            for ep in itf["eps"]:
                if ep["addr"] & 0x80:
                    h.interrupt_in[ep["addr"]] = (lambda a: lambda d: self.reports[a].append((self.now, bytes(d))))(ep["addr"])
            if itf["num"] == 2:
                self.vendor_in = next(e["addr"] for e in itf["eps"] if e["addr"] & 0x80)
                self.vendor_out = next((e["addr"] for e in itf["eps"] if not e["addr"] & 0x80), None)

    def boot(self, timeout_ms=3000):
        self.reset()
        self.run(timeout_ms * 1000, until=lambda: self.usb.host.state == "configured")
        if self.usb.host.state != "configured":
            raise RuntimeError(f"did not enumerate (usb={self.usb.host.state})")
        return self

    def send(self, data, timeout_ms=2000):
        done = []
        data = bytes(data).ljust(64, bytes(1))
        h = self.usb.host
        if self.vendor_out is not None:
            gen = h.interrupt_out(self.vendor_out, data)
        else:  # no OUT endpoint: SET_REPORT (output) on EP0
            gen = h.control(0x21, 0x09, 0x0200, 2, 0, data)
        h.submit(gen, lambda r: done.append(r))
        self.run(timeout_ms * 1000, until=lambda: done)
        if not done:
            raise TimeoutError("vendor OUT not accepted")
        if isinstance(done[0], Exception):
            raise done[0]

    def request(self, cmd, param=0, payload=b"", replies=1, timeout_ms=1000):
        q = self.reports[self.vendor_in]
        q.clear()
        self.send(bytes([0xAA, 0xAA, cmd, param, len(payload)]) + bytes(payload))
        self.run(timeout_ms * 1000, until=lambda: len(q) >= replies)
        return [d for _, d in q]

    def wait(self, ms):
        self.run(ms * 1000)
