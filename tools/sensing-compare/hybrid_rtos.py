"""hybrid-emu extended so that an RTOS firmware for the Hybrid (ikarosu's clean-room firmware/, FreeRTOS on the
Cortex-M0+) runs on it, without changing hybrid-emu itself or what PFU's A2.49 sees there.

hybrid-emu was written for A2.49, which is bare metal: one stack (MSP), no software-pended exceptions, and timers
that only raise update events. ikarosu needs six more things, ported from rc1-emu's RTOS fixes (openhhkb fcb482e,
96ed6a2) or written here:

1. PSP: tasks run on the process stack. Exception entry from thread mode with CONTROL.SPSEL set stacks the frame on
   PSP, the handler runs on MSP, and EXC_RETURN 0xFFFFFFFD goes back to PSP. Without this the first context switch
   corrupts the kernel's lists (the image spins in vListInsert within 50 ms of reset).
2. Software-pended PendSV is taken at once (ICSR write), and a pending exception is tail-chained when a handler
   returns, instead of waiting for the next run-slice boundary (up to 1 ms later).
3. TIM2 as a free-running counter with a channel-1 compare interrupt (CC1IF / CC1IE): ikarosu's scan clock
   (4 ticks per us, ARR 0xFFFF, CCR1 advanced by the scan period each pass).
4. Busy-waits end: time only moves between run slices, so each read of TIM2->CNT within a slice adds 4 ticks (1 us) of
   virtual time, and each read of SysTick VAL 8 cycles, as rc1-emu does for DWT_CYCCNT. Slices are also capped at
   1 ms (ikarosu's early boot waits on SysTick with an 8 s reload at 2.1 MHz).
5. Unmasking: an interrupt that pended inside a critical section (CPSIE I / MSR PRIMASK) is taken as soon as the
   section ends, not at the next slice boundary. Without it FreeRTOS's xTaskResumeAll never switches tasks and the
   scan task stalls for 100-400 ms at a time (as rc1-emu's _hook_unmask_sites).
6. SysTick for tickless idle (vPortSuppressTicksAndSleep): stopping the counter freezes VAL, writing VAL clears it
   and re-enabling counts on from the frozen value. hybrid-emu reads 0 once stopped, and the RTOS tick then ran
   about 3x fast.

Nothing here talks to a real keyboard.
"""
import struct

import hybrid_emu as H
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_CONTROL, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK,
                               UC_ARM_REG_PSP, UC_ARM_REG_SP, UC_ARM_REG_XPSR)
from unicorn import UcError, UC_HOOK_CODE


class CompareTimer(H.Timer):
    """General-purpose timer with a counter that runs in emulated time, CC1 compare and update events."""

    TICKS_PER_READ = 4   # virtual ticks added per CNT read within one run slice (1 us at ikarosu's 4 MHz)

    def __init__(self, m, base, irq):
        super().__init__(m, base, irq)
        self.cnt0, self.t0 = 0.0, 0.0
        self.cc_next = self.up_next = None
        self.rd = [None, 0, 0]    # [now at the last read, reads since now changed, last value returned]

    def rate(self):
        return self.m.mhz() / ((self.r[0x28] & 0xFFFF) + 1)    # ticks per us

    def top(self):
        return (self.r[0x2C] & 0xFFFF) + 1

    def running(self):
        return bool(self.r[0x00] & 1)

    def count(self):
        if not self.running():
            return self.cnt0
        return (self.cnt0 + (self.m.now - self.t0) * self.rate()) % self.top()

    def rebase(self):
        self.cnt0, self.t0 = self.count(), self.m.now

    def schedule(self):
        self.cc_next = self.up_next = None
        if self.running():
            c, r, top = self.count(), self.rate(), self.top()
            d = ((self.r[0x34] & 0xFFFF) - c) % top
            self.cc_next = self.m.now + (d if d > 1e-9 else top) / r
            self.up_next = self.m.now + (top - c) / r
        ev = [x for x in (self.cc_next, self.up_next) if x is not None]
        self.next = min(ev) if ev else None

    def read(self, off):
        if off == 0x24:   # CNT
            if self.rd[0] != self.m.now:
                self.rd[0], self.rd[1] = self.m.now, 0
            self.rd[1] += 1
            v = int(self.count()) + self.TICKS_PER_READ * self.rd[1]
            return v % self.top() if self.running() else int(self.cnt0)
        return self.r[off]

    def write(self, off, value, old):
        if off == 0x10:   # SR: rc_w0
            self.r[off] = old & value
            return
        if off in (0x00, 0x28, 0x2C):
            self.rebase()
        self.r[off] = value
        if off == 0x24:
            self.cnt0, self.t0 = float(value & 0xFFFF), self.m.now
        if off == 0x14 and value & 1:   # EGR.UG: reload the prescaler, counter to 0
            self.cnt0, self.t0 = 0.0, self.m.now
        if off in (0x00, 0x14, 0x24, 0x28, 0x2C, 0x34):
            self.schedule()

    def tick(self):
        hit = False
        if self.cc_next is not None and self.m.now >= self.cc_next - 1e-6:
            self.r[0x10] |= 2    # CC1IF
            hit = hit or bool(self.r[0x0C] & 2)
        if self.up_next is not None and self.m.now >= self.up_next - 1e-6:
            self.r[0x10] |= 1    # UIF
            hit = hit or bool(self.r[0x0C] & 1)
        if self.next is not None and self.m.now >= self.next - 1e-6:
            self.schedule()
            if self.next is not None and self.next <= self.m.now:
                self.next = self.m.now + 1.0 / self.rate()
        if hit:
            self.m.pend(self.irq)


class RtosHybrid(H.Hybrid):
    MAX_SLICE_US = 1000.0

    def __init__(self, flash, eeprom, **kw):
        super().__init__(flash, eeprom, **kw)
        old = self.timers[0]
        tim2 = CompareTimer(self, old.base, old.irq)
        self.timers[0] = tim2
        self.periph[self.periph.index(old)] = tim2
        for a in range(tim2.base, tim2.base + tim2.size, 0x400):
            self.by_page[a] = tim2
        self.repoll = False
        self._val = [None, 0]
        self.unmask_at = None
        self._hook_unmask_sites()

    # ---- unmasking: interrupts that pended inside a critical section are taken when it ends ------------------
    # hybrid-emu delivers only between run slices. FreeRTOS's xTaskResumeAll pends PendSV inside its critical
    # section; if the task re-enters one before the slice ends, the switch never happens and a polling task
    # starves the others (the scan task stalled 100-400 ms at a time). As rc1-emu's _hook_unmask_sites.
    def _hook_unmask_sites(self):
        code = bytes(self.uc.mem_read(H.FLASH, 0x20000))
        hw = struct.unpack(f"<{len(code) // 2}H", code)
        for i, w in enumerate(hw):
            if w == 0xB662 or ((w & 0xFFF0) == 0xF380 and i + 1 < len(hw) and hw[i + 1] == 0x8810):
                a = H.FLASH + 2 * i
                self.uc.hook_add(UC_HOOK_CODE, self._unmask_site, begin=a, end=a)

    def _unmask_site(self, uc, addr, size, ud):
        if not self.active and self._deliverable():
            self.unmask_at = addr
            uc.emu_stop()

    def _step_unmask(self):
        uc, a = self.uc, self.unmask_at
        w = struct.unpack("<H", uc.mem_read(a, 2))[0]
        if w == 0xB662:
            uc.reg_write(UC_ARM_REG_PRIMASK, 0)
            uc.reg_write(UC_ARM_REG_PC, (a + 2) | 1)
        else:
            v = uc.reg_read(UC_ARM_REG_R0 + (w & 0xF)) if (w & 0xF) <= 12 else 0
            uc.reg_write(UC_ARM_REG_PRIMASK, v & 1)
            uc.reg_write(UC_ARM_REG_PC, (a + 4) | 1)
        self.unmask_at = None

    def reset(self):
        super().reset()
        self.uc.reg_write(UC_ARM_REG_CONTROL, 0)
        for t in self.timers:
            if isinstance(t, CompareTimer):
                t.cnt0, t.t0, t.cc_next, t.up_next = 0.0, 0.0, None, None

    # ---- exceptions: PSP, immediate PendSV, tail-chaining ----------------------------------------------------
    def _enter(self, exc):
        uc = self.uc
        use_psp = not self.active and uc.reg_read(UC_ARM_REG_CONTROL) & 2
        if use_psp:
            uc.reg_write(UC_ARM_REG_CONTROL, uc.reg_read(UC_ARM_REG_CONTROL) & ~2)
            sp = uc.reg_read(UC_ARM_REG_PSP)
        else:
            sp = uc.reg_read(UC_ARM_REG_SP)
        xpsr = uc.reg_read(UC_ARM_REG_XPSR)
        align = 0
        if sp & 4:
            sp -= 4
            align = 1
        frame = [uc.reg_read(r) for r in H.FRAME_REGS] + [self.pc(), xpsr | align << 9]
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
        to_psp = (exc_return & 0xF) == 0xD
        sp = uc.reg_read(UC_ARM_REG_PSP) if to_psp else uc.reg_read(UC_ARM_REG_SP)
        vals = struct.unpack("<8I", uc.mem_read(sp, 32))
        sp += 32 + (4 if vals[7] & (1 << 9) else 0)
        for reg, v in zip(H.FRAME_REGS, vals):
            uc.reg_write(reg, v)
        if to_psp:
            uc.reg_write(UC_ARM_REG_PSP, sp)
            uc.reg_write(UC_ARM_REG_CONTROL, uc.reg_read(UC_ARM_REG_CONTROL) | 2)
        else:
            uc.reg_write(UC_ARM_REG_SP, sp)
        uc.reg_write(UC_ARM_REG_XPSR, vals[7] & ~(1 << 9))
        uc.reg_write(UC_ARM_REG_PC, vals[6] | 1)
        if self.active:
            self.active.pop()
        if not self.active and self._deliverable():   # tail-chain: take it now, not at the slice boundary
            self.repoll = True
            uc.emu_stop()

    def _deliverable(self):
        return any(e < 0 or e in self.enabled for e in self.pending)

    # SysTick as FreeRTOS tickless idle (vPortSuppressTicksAndSleep) uses it: stopping the counter freezes VAL
    # (hybrid-emu reads 0 once stopped, so every early wake stepped the whole expected idle time and the tick
    # count ran ~3x fast), writing VAL clears it, and re-enabling counts on from the frozen value.
    def _st_val(self):
        st = self.systick
        if st["next"] is None:
            return st.get("frozen", 0)
        per = (st["load"] + 1) / self.mhz()
        return int(max(0, st["next"] - self.now) / per * (st["load"] + 1)) & 0xFFFFFF

    def _st_write(self, base, value):
        st = self.systick
        if base == 0xE000E010:
            was = st["next"] is not None
            cur = self._st_val()
            st["ctrl"] = value & 7
            if not value & 1:
                st["frozen"], st["next"] = cur, None
            elif not was:
                v = st.get("frozen", 0)
                st["next"] = self.now + ((v if v else st["load"] + 1) / self.mhz())
        elif base == 0xE000E014:
            st["load"] = value & 0xFFFFFF
        else:                                       # VAL: any write clears it and COUNTFLAG
            st.pop("countflag", None)
            st["frozen"] = 0
            if st["next"] is not None:
                st["next"] = self.now + (st["load"] + 1) / self.mhz()

    def _ppb_read(self, uc, access, addr, size, value, ud):
        super()._ppb_read(uc, access, addr, size, value, ud)
        if (addr & ~3) == 0xE000E018 and self.systick["next"] is None:
            uc.mem_write(0xE000E018, struct.pack("<I", self._st_val()))
        if (addr & ~3) == 0xE000E018 and self.systick["next"] is not None:   # VAL counts down within a slice too
            if self._val[0] != self.now:
                self._val = [self.now, 0]
            self._val[1] += 1
            v = struct.unpack("<I", uc.mem_read(0xE000E018, 4))[0]
            uc.mem_write(0xE000E018, struct.pack("<I", max(v - 8 * self._val[1], 0)))

    def _ppb_write(self, uc, access, addr, size, value, ud):
        if (addr & ~3) in (0xE000E010, 0xE000E014, 0xE000E018):
            self._st_write(addr & ~3, value)
            return
        super()._ppb_write(uc, access, addr, size, value, ud)
        if (addr & ~3) == 0xE000ED04 and value & (5 << 26) and not self.active:
            self.repoll = self.pc()     # emu_stop leaves the PC on the store: step over it below
            uc.emu_stop()

    def run(self, us, until=None):
        end = self.now + us
        while self.now < end:
            if until is not None and until():
                return True
            nxt = min(self._next_event(), end, self.now + self.MAX_SLICE_US)
            span = max(nxt - self.now, 1.0)
            self.stop_reason = None
            try:
                self.uc.emu_start(self.pc() | 1, 0xFFFFFFFF, count=max(int(span * self.mhz() / H.CPI), 1))
            except UcError as e:
                H.log(f"!! {e} at pc={self.pc():#x}")
                return False
            if self.stop_reason == "reset":
                H.log(f"== system reset requested at {self.now / 1e3:.1f} ms (pc {self.pc():#x})")
                self.on_reset()
                continue
            if self.stop_reason:
                H.log(f"!! {self.stop_reason}")
                return False
            if self.unmask_at is not None:
                self._step_unmask()           # no time charged: a critical section is a few us at most
                self.deliver()
                continue
            if self.repoll:
                if self.repoll is not True and self.pc() == self.repoll:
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

    def deliver(self):
        if self.uc.reg_read(UC_ARM_REG_PRIMASK) & 1 or self.active:
            return
        cands = [e for e in self.pending if e < 0 or e in self.enabled]
        if not cands:
            return
        # SysTick before PendSV (a tick handler may pend a switch); then IRQs by number
        e = min(cands, key=lambda x: (0, -x) if x < 0 else (1, x))
        self.pending.discard(e)
        self._enter(e)
