"""The three firmwares in openhhkb's emulators, fed from model.py's physical model.

- RC1Board: tools/rc1-emu (rc1_matrix.Keyboard) running Topre's A0.12 or an ikarosu-rc1 image. The sense line reads
  rest + signal(travel) x full-travel delta + noise per key, with rest, noise and full-travel delta measured on our
  RC1 (rc1_analog.json, live-reads-20261220.md).
- HybridBoard: tools/hybrid-emu running PFU's A2.49 (.hfb) on a Hybrid's data EEPROM dump (for its factory
  thresholds). The sense line reads rest + signal x (bottom - rest) + noise, with rest and bottom-out readings of the
  same keyboard (ikarosu docs/data/2026-11-27-dmk-readings-bottom-out.txt).

Both expose the same calls: boot(), scene(paths, noise), run(ms), events(), samples(key).
Times are ms from the start of the current scene. Nothing here talks to a real keyboard.
"""
import json
import os
import re
import struct
import sys

import model

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
# OPENHHKB_RC1_EMU / OPENHHKB_HYBRID_EMU: run against a snapshot of an emulator (runall.py copies tools/rc1-emu,
# which another agent may be changing, and records its state).
RC1_EMU = os.environ.get("OPENHHKB_RC1_EMU", os.path.join(TOOLS, "rc1-emu"))
HYBRID_EMU = os.environ.get("OPENHHKB_HYBRID_EMU", os.path.join(TOOLS, "hybrid-emu"))
sys.path.insert(0, RC1_EMU)
sys.path.insert(0, HYBRID_EMU)

HID = {"A": 4, "B": 5, "C": 6, "D": 7, "E": 8, "F": 9, "G": 10, "H": 11, "I": 12, "J": 13, "K": 14, "L": 15, "M": 16,
       "N": 17, "O": 18, "P": 19, "Q": 20, "R": 21, "S": 22, "T": 23, "U": 24, "V": 25, "W": 26, "X": 27, "Y": 28,
       "Z": 29, "Space": 44}


class Board:
    name = "?"
    travel = 4.0
    period_ms = None
    record = False       # keep every ADC sample in slog (samples()); off by default: long scenes would fill memory

    def scene(self, paths, noise):
        """Start a scene now: paths {legend: model.Path} in ms from now, noise a model.Noise."""
        self.paths, self.noise = paths, noise
        self.t0 = self.now_ms()
        self.events()            # drop anything before the scene
        self.slog.clear()

    def level(self, legend, t_ms):
        rest, sigma, delta = self.analog(legend)
        p = self.paths.get(legend) if self.paths else None
        x = p.x(t_ms - self.t0) if p else 0.0
        s = model.signal_of_mm(x, self.travel, self.curve)
        v = rest + s * delta + (self.noise.sample(legend, sigma, t_ms - self.t0) if self.noise else 0.0)
        return max(0, min(4095, int(round(v))))

    def samples(self, legend):
        return [(t - self.t0, v) for t, k, v in self.slog if k == legend]


# ---- RC1 ---------------------------------------------------------------------------------------------------------
class RC1Board(Board):
    travel = model.TRAVEL_RC1
    period_ms = 2.0

    def __init__(self, rfb_path, name, curve="linear", settings=None, analog_path=None, legacy_timer=False):
        import rc1_matrix as R
        self.R = R
        self.name, self.curve = name, curve
        flash = bytearray(R.load_app(open(rfb_path, "rb").read()))
        if settings:                       # Topre's settings pages (identity + both banks), 0x08030000-0x0803FFFF
            flash[0x30000:0x40000] = settings
        self.analog_data = json.load(open(analog_path or os.path.join(RC1_EMU, "rc1_analog.json")))
        board = self

        class KB(R.Keyboard):
            if legacy_timer:
                def timer_mhz(self, apb2):
                    """Before 3ff9d84 the timers counted at SYSCLK: A0.12's TIM7 ticked twice as fast and its
                    key scan ran every 2 ms instead of 4 ms (the 'legacy' timing of the first comparison)."""
                    return self.mhz()

            def level(self, k, t_us):
                return board.level(k.legend, t_us / 1e3)

            def adc_convert(self, channel):
                v = super().adc_convert(channel)
                k, _ = self.decode()
                if k is not None and channel == 4 and board.record:
                    board.slog.append((self.now / 1e3, k.legend, v))
                return v

        self.kb = KB(bytes(flash))
        self.slog, self.paths, self.noise, self.t0 = [], {}, None, 0.0
        self.usage_offset = 0

    def analog(self, legend):
        k = self.R.key(legend)
        d = self.analog_data["keys"].get(str(k.no), {})
        return d.get("rest", 870.0), d.get("noise", 10.0), d.get("bottom", self.analog_data["bottom_default"])

    def now_ms(self):
        return self.kb.now / 1e3

    def boot(self, settle_ms=1500):
        self.kb.boot()
        self.kb.wait(settle_ms)          # rest levels settle (both firmwares start every key at 1500)
        return self

    def learn_usage_offset(self, legend="Q"):
        """Tap one key and compare its usage with HID's (rc1_matrix decodes ikarosu's NKRO bitmap 8 usages high)."""
        p = model.Path()
        model.stroke(p, 5, 80, self.travel)
        self.scene({legend: p}, None)
        self.run(200)
        downs = [u for t, e, u in self.raw_events() if e == "down"]
        self.usage_offset = downs[0] - HID[legend] if downs else 0
        self.run(100)
        self.events()

    def run(self, ms):
        self.kb.wait(ms)

    def raw_events(self):
        return [(t - self.t0, e, u) for t, e, u in self.kb.key_events()]

    def events(self):
        inv = {u: k for k, u in HID.items()}
        return [(t, e, inv.get(u - self.usage_offset, u)) for t, e, u in self.raw_events()]

    def key_state(self, legend):
        """The firmware's own C3 view: rest, span, state."""
        return self.kb.c3(legend)


def rc1_settings_with_apc(rfb_path, apc_map):
    """Topre's settings pages as A0.12 leaves them after `C2 48` (active APC map = apc_map) and `C0 01` (commit), run
    in the emulator only. Lets every RC1 image boot with the same stored APC map (ours: 3 = APC4, 3.0 mm)."""
    import rc1_emu as E
    import rc1_matrix as R
    m = R.Keyboard(R.load_app(open(rfb_path, "rb").read())).boot()
    m.wait(1500)
    blk = bytearray(m.request(0xC1, 0, bytes([48]))[0][6:38])
    blk[0] = apc_map
    m.request(0xC2, 0, bytes([48]) + bytes(blk))
    m.request(0xC0, 0, b"\x01")
    m.wait(500)
    got = m.request(0xC1, 0, bytes([48]))[0][6]
    assert got == apc_map, f"APC map not stored ({got})"
    return bytes(m.uc.mem_read(E.FLASH + 0x30000, 0x10000))


# ---- HHKB Hybrid -------------------------------------------------------------------------------------------------
# Matrix index (col*8+row) of the keys we drive (ikarosu docs/data/2026-11-27-factory-tables.txt; A2.49's table).
def read_hhkb_tables(readings_path, factory_path=None):
    """{legend: (idx, rest, bottom)} from dmk's readings of the Hybrid (last = rest, max = bottom-out)."""
    out = {}
    for line in open(readings_path, encoding="utf-8"):
        m = re.match(r"\s*(\S+)\s+\[\s*(\d+)\]\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", line)
        if m:
            leg, idx, last, mn, mx = m.group(1), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5))
            out[leg] = (idx, last, mx)
    return out


class HybridBoard(Board):
    travel = model.TRAVEL_HHKB
    period_ms = 20.0

    def __init__(self, hfb_path, eeprom_path, readings_path, name="HHKB A2.49", curve="linear", sigma=4.0,
                 rtos=False):
        """rtos=True: an RTOS image (ikarosu's firmware/) on hybrid_rtos.RtosHybrid; its key reports also come as
        NKRO bitmaps (report ID 2 on 0x82) once the host stays in report protocol."""
        import hybrid_emu as H
        base = H.Hybrid
        if rtos:
            import hybrid_rtos
            base = hybrid_rtos.RtosHybrid
        self.name, self.curve, self.sigma = name, curve, sigma
        hfb = open(hfb_path, "rb").read()
        app = hfb[4:0x10004]
        flash = bytearray(0x20000)
        flash[0:0xC0] = app[0:0xC0]          # as hybrid_emu --app: the application's vectors stand in for Bank 1
        flash[0x10000:0x20000] = app
        self.ee = open(eeprom_path, "rb").read()
        self.tables = read_hhkb_tables(readings_path)
        self.by_idx = {v[0]: k for k, v in self.tables.items()}
        board = self

        class HH(base):
            def adc_sample(self, chselr):
                idx = self.selected_cell()
                if idx is None or chselr != 0x2:
                    return 0
                leg = board.by_idx.get(idx)
                if leg is None:
                    return 0
                v = board.level(leg, self.now / 1e3)
                if board.record:
                    board.slog.append((self.now / 1e3, leg, v))
                return v

        self.m = HH(bytes(flash), self.ee)
        self.slog, self.paths, self.noise, self.t0 = [], {}, None, 0.0
        self._held = set()

    def t1(self, legend):
        idx = self.tables[legend][0]
        return struct.unpack_from("<h", self.ee, 0x1100 + 2 * idx)[0]

    def analog(self, legend):
        idx, rest, bottom = self.tables[legend]
        return rest, self.sigma, bottom - rest

    def now_ms(self):
        return self.m.now / 1e3

    def boot(self, settle_ms=3000):
        self.m.boot()
        self.m.wait(settle_ms)            # the scan starts about 1.5 s after reset
        return self

    def run(self, ms):
        self.m.wait(ms)

    def events(self):
        inv = {u: k for k, u in HID.items()}
        ev = []
        q = sorted(list(self.m.reports[0x81]) + [x for x in self.m.reports[0x82] if len(x[1]) == 31 and x[1][0] == 2])
        for t, d in q:
            if len(d) == 31:     # NKRO: report ID 2, a constant byte, then a bitmap of usages 0x00-0xE7
                now = {8 * i + b for i, byte in enumerate(d[2:30]) for b in range(8) if byte >> b & 1 and 8 * i + b > 1}
            elif len(d) == 8:
                now = {u for u in d[2:8] if u > 1}
            else:
                continue
            for u in sorted(now - self._held):
                ev.append((t / 1e3 - self.t0, "down", inv.get(u, u)))
            for u in sorted(self._held - now):
                ev.append((t / 1e3 - self.t0, "up", inv.get(u, u)))
            self._held = now
        self.m.reports[0x81].clear()
        self.m.reports[0x82].clear()
        return ev
