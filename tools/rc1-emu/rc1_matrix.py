"""The RC1's key matrix and analog front end, for any firmware that scans it the way A0.12 does.

    kb = Keyboard(load_app(open("C1HJ_verA012.rfb", "rb").read())).boot()
    kb.wait(500)                       # rest levels settle (A0.12 starts every key at 1500)
    kb.press("A")                      # a typing stroke shaped like our captures
    kb.press("Space", depth_mm=2.0, hold_ms=300)     # a steady half press
    kb.press("E", profile="slow")      # the slowest full press we recorded
    kb.type("Hello, world")            # JIS legends, Shift added where needed
    kb.wait(300); print(kb.key_events())
    print(kb.c3("A"))                  # A0.12's own view: state, raw, rest, span

Pins (ikarosu-rc1 docs/spec/ec-scan.md): drive lines D0-D5 on PA1, PA3-PA7 (active low, exactly one low per
conversion), multiplexer A selected by PC2 high, B by PC13 high, the shared address on PC14 (a0), PC0 (a1), PC1 (a2),
the front end enabled by PA0 and PC4 low, the sense line on ADC1 channel 4 (PC3). Every conversion is decoded from the
GPIO output registers at the moment of ADSTART; one made outside a valid cell selection is recorded in `anomalies`
(and reads `floor`), so a new firmware's scan can be checked against the documented sequence.

The analog model (rc1_analog.json, built by make_analog.py from read-only C3 reads of our unit): each key reads its
idle level plus Gaussian noise (per-key sigma, one draw per conversion) plus the stroke's travel times the key's
full-travel delta. Strokes follow time shapes measured on our keyboard (rise, fall, hold; slow and half presses). See
README.md for what is measured and what is guessed.
"""
import bisect, collections, json, os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc1_emu import RC1, load_app, log   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# Key # (A0.12, 1-128), physical row.position, legend, sense channel, drive line (matrix-map.md, checked against
# A0.12's cell table by validate.py).
KEY_TABLE = """
110 R0.1 Esc A5 0|112 R0.2 F1 A7 0|113 R0.3 F2 A6 0|114 R0.4 F3 A2 0|115 R0.5 F4 A3 0|116 R0.6 F5 A0 0
117 R0.7 F6 B7 0|118 R0.8 F7 B5 0|119 R0.9 F8 B6 0|120 R0.10 F9 B4 0|121 R0.11 F10 B2 0|122 R0.12 F11 B3 0
123 R0.13 F12 B1 0|76 R0.14 Delete B0 0|1 R1.1 半角/全角 A5 1|2 R1.2 1 A7 1|3 R1.3 2 A6 1|4 R1.4 3 A2 1
5 R1.5 4 A3 1|6 R1.6 5 A0 1|7 R1.7 6 B7 1|8 R1.8 7 B5 1|9 R1.9 8 B6 1|10 R1.10 9 B4 1|11 R1.11 0 B2 1
12 R1.12 - B3 1|13 R1.13 ^ B1 1|14 R1.14 ¥ B0 1|15 R1.15 Backspace B0 2|16 R2.1 Tab A5 2|17 R2.2 Q A7 2
18 R2.3 W A6 2|19 R2.4 E A2 2|20 R2.5 R A3 2|21 R2.6 T A0 2|22 R2.7 Y B7 2|23 R2.8 U B5 2|24 R2.9 I B6 2
25 R2.10 O B4 2|26 R2.11 P B2 2|27 R2.12 @ B3 2|28 R2.13 [ B1 2|43 R2.14 Enter B0 3|30 R3.1 Caps A5 3
31 R3.2 A A7 3|32 R3.3 S A6 3|33 R3.4 D A2 3|34 R3.5 F A3 3|35 R3.6 G A0 3|36 R3.7 H B7 3|37 R3.8 J B5 3
38 R3.9 K B6 3|39 R3.10 L B4 3|40 R3.11 ; B2 3|41 R3.12 : B3 3|42 R3.13 ] B1 3|44 R4.1 LShift A5 4
46 R4.2 Z A7 4|47 R4.3 X A6 4|48 R4.4 C A2 4|49 R4.5 V A3 4|50 R4.6 B A0 4|51 R4.7 N B7 4|52 R4.8 M B5 4
53 R4.9 , B6 4|54 R4.10 . B4 4|55 R4.11 / B2 4|56 R4.12 ろ B3 4|83 R4.13 ↑ B1 4|57 R4.14 RShift B0 5
58 R5.1 LCtrl A5 5|70 R5.2 Fn A7 5|68 R5.3 Windows A6 5|60 R5.4 Alt A2 5|65 R5.5 無変換 A0 5|61 R5.6 Space B7 5
66 R5.7 変換 B5 5|67 R5.8 かな B6 5|64 R5.9 RCtrl B4 5|79 R5.10 ← B2 5|84 R5.11 ↓ B3 5|89 R5.12 → B1 5
"""
DRIVE_PINS = (1, 3, 4, 5, 6, 7)          # PA pins of D0..D5
ALIASES = {"esc": "Esc", "escape": "Esc", "del": "Delete", "hankaku": "半角/全角", "zenkaku": "半角/全角",
           "yen": "¥", "bs": "Backspace", "return": "Enter", "capslock": "Caps", "eisu": "Caps", "英数": "Caps",
           "shift": "LShift", "lshift": "LShift", "rshift": "RShift", "ctrl": "LCtrl", "lctrl": "LCtrl",
           "rctrl": "RCtrl", "win": "Windows", "gui": "Windows", "muhenkan": "無変換", "henkan": "変換",
           "kana": "かな", "ro": "ろ", "up": "↑", "down": "↓", "left": "←", "right": "→", " ": "Space"}


class Key:
    def __init__(self, no, pos, legend, chan, drive):
        self.no, self.slot, self.pos, self.legend = no, no - 1, pos, legend
        self.mux, self.addr, self.drive = "AB".index(chan[0]), int(chan[1]), drive
        self.cell = self.mux * 64 + self.addr * 8 + drive      # index into A0.12's 128-byte cell table

    def __repr__(self):
        return f"<{self.legend} #{self.no} {'AB'[self.mux]}{self.addr} D{self.drive}>"


KEYS = []
for _item in KEY_TABLE.replace("\n", "|").split("|"):
    if _item.strip():
        _no, _pos, _legend, _chan, _drive = _item.split()
        KEYS.append(Key(int(_no), _pos, _legend, _chan, int(_drive)))
BY_NO = {k.no: k for k in KEYS}
BY_CELL = {k.cell: k for k in KEYS}
BY_NAME = {k.legend.lower(): k for k in KEYS}
BY_NAME.update({a: BY_NAME[t.lower()] for a, t in ALIASES.items()})
BY_NAME.update({f"f{i}": BY_NAME[f"f{i}"] for i in range(1, 13)})


def key(k):
    """A Key from a legend ("A", "Space", "半角/全角", "↑"), an alias ("yen", "ctrl", "kana") or a key #."""
    if isinstance(k, Key):
        return k
    if isinstance(k, int):
        return BY_NO[k]
    return BY_NAME[k if k == " " else k.lower()]


# JIS characters for type(): unshifted legend, or (Shift, legend).
JIS_SHIFTED = {"!": "1", '"': "2", "#": "3", "$": "4", "%": "5", "&": "6", "'": "7", "(": "8", ")": "9",
               "=": "-", "~": "^", "|": "¥", "`": "@", "{": "[", "+": ";", "*": ":", "}": "]", "<": ",",
               ">": ".", "?": "/", "_": "ろ"}
JIS_PLAIN = {"\n": "Enter", "\t": "Tab", " ": "Space", "\\": "ろ"}


def char_keys(ch):
    if ch in JIS_PLAIN:
        return False, key(JIS_PLAIN[ch])
    if ch in JIS_SHIFTED:
        return True, key(JIS_SHIFTED[ch])
    if ch.isalpha() and ch.isascii():
        return ch.isupper(), key(ch.upper())
    return False, key(ch)


class Analog:
    """Per-key levels and stroke shapes from rc1_analog.json."""

    def __init__(self, path=os.path.join(HERE, "rc1_analog.json")):
        d = json.load(open(path))
        self.data = d
        self.keys = {int(k): v for k, v in d["keys"].items()}
        self.bottom_default = d["bottom_default"]
        self.bottom_jitter = d["bottom_jitter"]
        self.rise = d["rise"]           # [[fraction, ms since onset], ...] increasing
        self.fall = d["fall"]           # [[fraction, ms since release], ...] decreasing
        self.hold = d["hold_ms"]
        self.slow, self.half = d["slow"], d["half"]

    def rest(self, k):
        return self.keys[k.no]["rest"]

    def noise(self, k):
        return self.keys[k.no]["noise"]

    def bottom(self, k):
        return self.keys[k.no].get("bottom", self.bottom_default)

    @staticmethod
    def _t_at(table, f):
        """Time at which a rise/fall table reaches fraction f (linear between points)."""
        fs = [p[0] for p in table]
        inc = fs[0] < fs[-1]
        f = min(max(f, min(fs)), max(fs))
        for (f0, t0), (f1, t1) in zip(table, table[1:]):
            if (f0 <= f <= f1) if inc else (f1 <= f <= f0):
                return t0 if f1 == f0 else t0 + (t1 - t0) * (f - f0) / (f1 - f0)
        return table[-1][1]

    def rise_ms(self, f0=0.0, f1=1.0):
        return self._t_at(self.rise, f1) - self._t_at(self.rise, f0)

    def fall_ms(self, f0=1.0, f1=0.0):
        return self._t_at(self.fall, f1) - self._t_at(self.fall, f0)


class Stroke:
    """One key movement: knots (time us, fraction of full travel) joined linearly, times the stroke's bottom delta."""

    def __init__(self, knots, bottom):
        self.knots = sorted(knots)
        self.t = [k[0] for k in self.knots]
        self.bottom = bottom
        self.start, self.end = self.t[0], self.t[-1]

    def frac(self, t):
        i = bisect.bisect_right(self.t, t)
        if i == 0:
            return self.knots[0][1]
        if i >= len(self.knots):
            return self.knots[-1][1]
        (t0, f0), (t1, f1) = self.knots[i - 1], self.knots[i]
        return f0 + (f1 - f0) * (t - t0) / (t1 - t0) if t1 > t0 else f1


class Keyboard(RC1):
    """An RC1 with its key matrix: rc1_emu's machine, the analog model on ADC1, and a host that types."""

    def __init__(self, flash, analog=None, seed=1, floor=0, **kw):
        super().__init__(flash, **kw)
        self.analog = analog or Analog()
        self.rng = random.Random(seed)
        self.floor = floor
        self.strokes = collections.defaultdict(list)    # key # -> [Stroke], sorted by start
        self.level_override = {}                         # key # -> raw count, for tests
        self.anomalies = []                              # conversions outside a valid cell selection
        self.cells = collections.Counter()               # conversions per key #
        self.last = {}                                   # key # -> (time us, raw) of its latest conversion
        self.sample_log = None                           # list to record (time us, key #, raw)
        self._held = {}

    # ---- matrix -----------------------------------------------------------------------------------------------
    def decode(self):
        """Cell selected by the GPIO outputs right now: (Key or None, [problems])."""
        pa, pc = self.gpio[0].r[0x14], self.gpio[2].r[0x14]
        problems = []
        sel_a, sel_b = pc >> 2 & 1, pc >> 13 & 1
        if sel_a == sel_b:
            problems.append("no multiplexer selected" if not sel_a else "both multiplexers selected")
        addr = (pc >> 14 & 1) | (pc & 1) << 1 | (pc >> 1 & 1) << 2
        low = [i for i, p in enumerate(DRIVE_PINS) if not pa >> p & 1]
        if len(low) != 1:
            problems.append(f"{len(low)} drive lines low")
        if pa & 1 or pc >> 4 & 1:
            problems.append("front end off (PA0/PC4 high)")
        if self.gpio[1].r[0x14] & (1 << 2 | 1 << 11):
            problems.append("status LED lit during the conversion (PB2/PB11 high)")
        k = None
        if sel_a != sel_b and len(low) == 1:
            k = BY_CELL.get(sel_b * 64 + addr * 8 + low[0])
            if k is None:
                problems.append(f"empty cell {'AB'[sel_b]}{addr} D{low[0]}")
        return k, problems

    def adc_convert(self, channel):
        k, problems = self.decode()
        if channel != 4:
            problems.append(f"ADC channel {channel}, not 4 (PC3)")
        hard = [p for p in problems if not p.startswith("status LED")]
        if problems:
            self.anomalies.append((self.now, self.pc(), problems))
        if k is None or hard:
            v = self.floor
        else:
            v = self.level(k, self.now)
            self.cells[k.no] += 1
            self.last[k.no] = (self.now, v)
            if self.sample_log is not None:
                self.sample_log.append((self.now, k.no, v))
        if self.adc_log is not None:
            self.adc_log.append((self.now, channel, v, self.pc()))
        return v

    # ---- analog ----------------------------------------------------------------------------------------------
    def frac(self, k, t):
        """Fraction of full travel of key k at time t (us), and the bottom delta that scales it."""
        best, bottom = 0.0, self.analog.bottom(k)
        lst = self.strokes.get(k.no)
        if lst:
            i = bisect.bisect_right([s.start for s in lst], t)
            for s in lst[max(0, i - 3):i]:
                if s.start <= t <= s.end:
                    f = s.frac(t)
                    if f > best:
                        best, bottom = f, s.bottom
        return best, bottom

    def level(self, k, t):
        if k.no in self.level_override:
            return int(self.level_override[k.no])
        f, bottom = self.frac(k, t)
        v = self.analog.rest(k) + f * bottom + self.rng.gauss(0.0, self.analog.noise(k))
        return max(0, min(4095, int(round(v))))

    def add_stroke(self, k, knots, bottom=None):
        k = key(k)
        if bottom is None:
            bottom = self.analog.bottom(k) + self.rng.gauss(0.0, self.analog.bottom_jitter)
        s = Stroke(knots, bottom)
        lst = self.strokes[k.no]
        lst.append(s)
        lst.sort(key=lambda x: x.start)
        return s

    def stroke_knots(self, at_us, depth=1.0, hold_ms=None, profile="tap"):
        """Knots of a stroke starting at at_us. profile "tap": measured rise, hold, measured fall, to `depth` (fraction
        of full travel; the shapes are scaled down for partial presses). "slow"/"half": the recorded presses of A,
        scaled in depth only. A steady press (hold_ms given with depth < 1) holds the depth between the two edges."""
        a = self.analog
        if profile in ("slow", "half"):
            prof = getattr(a, profile)
            peak = max(f for _, f in prof)
            scale = depth / peak if profile == "half" and depth < 1.0 else 1.0
            return [(at_us + ms * 1e3, min(1.0, f * scale)) for ms, f in prof]
        if hold_ms is None:
            hold_ms = max(10.0, self.rng.gauss(a.hold["mean"], a.hold["sd"]))
        knots = [(at_us + a._t_at(a.rise, f) * 1e3, f * depth) for f, _ in a.rise]
        t_top = knots[-1][0] + hold_ms * 1e3
        knots += [(t_top + a._t_at(a.fall, f) * 1e3, f * depth) for f, _ in a.fall]
        return knots

    # ---- host-side API ---------------------------------------------------------------------------------------
    def press(self, k, depth_mm=4.0, hold_ms=None, profile="tap", at_ms=None, wait=True):
        """Press key k: depth in mm of Topre's 4.0 mm stroke (taken as linear in the sensor delta, which is A0.12's own
        model), held hold_ms at that depth (a measured random hold for taps when None). Starts now (or at at_ms of
        emulated time) and, with wait, runs the machine until the key is back at rest."""
        k = key(k)
        t0 = self.now if at_ms is None else at_ms * 1e3
        s = self.add_stroke(k, self.stroke_knots(t0, min(depth_mm / 4.0, 1.0), hold_ms, profile))
        if wait:
            self.run(max(0.0, s.end - self.now) + 1000)
        return s

    def type(self, text, interval_ms=150.0, shift_lead_ms=40.0, shift_lag_ms=30.0, wait=True):
        """Type text with JIS legends: one tap per character, onsets interval_ms apart, Shift held around shifted
        characters."""
        t = self.now
        end = t
        for ch in text:
            shifted, k = char_keys(ch)
            s = self.add_stroke(k, self.stroke_knots(t + shift_lead_ms * 1e3 if shifted else t))
            if shifted:
                self.add_stroke("LShift", self.stroke_knots(t, 1.0, (s.end - t) / 1e3 + shift_lag_ms - 70))
            end = max(end, s.end)
            t += interval_ms * 1e3
        if wait:
            self.run(max(0.0, end - self.now) + 1000)

    def c3(self, k):
        """A0.12's C3 block of key k (big-endian words): state, rapid-trigger state, raw, rest, span."""
        k = key(k)
        r = self.request(0xC3, 0, bytes([k.slot]))[0]
        w = [int.from_bytes(r[6 + 2 * i:8 + 2 * i], "big") for i in range(r[5] // 2)]
        return {"st": w[0] >> 8, "rt": w[0] & 0xFF, "raw": w[1], "rest": w[2], "span": w[3], "k": w[4:12],
                "t": self.now}

    def key_events(self, clear=True):
        """Key down/up events from the keyboard interfaces' IN reports: (time ms, "down"/"up", usage). Each report is
        decoded with the keyboard fields of its interface's own HID report descriptor (any layout: boot, bitmap,
        with or without a modifier byte); without a descriptor, boot and plain bitmap reports are guessed."""
        ev = []
        layouts = self._report_layouts()
        for ep, q in self.reports.items():
            if ep == getattr(self, "vendor_in", None):
                continue
            for t, d in list(q):
                now = decode_report(d, layouts.get(ep))
                if now is None:
                    continue
                rid, usages = now
                held = self._held.setdefault((ep, rid), set())
                for u in sorted(usages - held):
                    ev.append((t / 1e3, "down", u))
                for u in sorted(held - usages):
                    ev.append((t / 1e3, "up", u))
                held.clear()
                held.update(usages)
            if clear:
                q.clear()
        return sorted(ev)

    def _report_layouts(self):
        """{IN endpoint: keyboard fields per report id} from the report descriptors read at enumeration."""
        host = self.usb.host
        cfg, descs = getattr(host, "config", None), getattr(host, "descriptors", {}).get("reports", {})
        if not cfg:
            return {}
        out = {}
        for itf in cfg["interfaces"]:
            rd = descs.get(itf["num"])
            if rd is None:
                continue
            fields = parse_report_descriptor(bytes(rd))
            for e in itf["eps"]:
                if e["addr"] & 0x80:
                    out[e["addr"]] = fields
        return out


def parse_report_descriptor(rd):
    """Keyboard-page (0x07) input fields of a HID report descriptor: {"ids": bool, "fields": {report id or None:
    [(bit offset, size, count, variable, usages)]}}. Usages is a list (one per element for variable fields; the
    usage range, indexed by the element's value minus logical minimum, for array fields)."""
    g = {"page": 0, "lmin": 0, "size": 0, "count": 0, "id": None}
    stack, local, bits, fields, ids = [], [], collections.Counter(), collections.defaultdict(list), False
    umin = umax = None
    i = 0
    while i < len(rd):
        b = rd[i]
        if b == 0xFE:                          # long item
            i += 3 + (rd[i + 1] if i + 1 < len(rd) else 0)
            continue
        n = (0, 1, 2, 4)[b & 3]
        raw = int.from_bytes(rd[i + 1:i + 1 + n], "little")
        sval = raw - (1 << (8 * n)) if n and raw >> (8 * n - 1) else raw
        typ, tag = (b >> 2) & 3, b >> 4
        i += 1 + n
        if typ == 1:                           # global
            if tag == 0:
                g["page"] = raw
            elif tag == 1:
                g["lmin"] = sval
            elif tag == 7:
                g["size"] = raw
            elif tag == 8:
                g["id"], ids = raw, True
            elif tag == 9:
                g["count"] = raw
            elif tag == 10:
                stack.append(dict(g))
            elif tag == 11 and stack:
                g = stack.pop()
        elif typ == 2:                         # local
            page = raw >> 16 if n == 4 else g["page"]
            u = raw & 0xFFFF if n == 4 else raw
            if tag == 0:
                local.append((page, u))
            elif tag == 1:
                umin = (page, u)
            elif tag == 2:
                umax = (page, u)
        elif typ == 0:                         # main
            if tag == 8:                       # Input
                rid = g["id"]
                width = g["size"] * g["count"]
                if umin is not None and umax is not None:
                    us = [(umin[0], u) for u in range(umin[1], umax[1] + 1)]
                else:
                    us = list(local)
                # A0.12's NKRO report (id 1) declares its 232-usage bitmap as an Array of 1-bit elements (Input
                # 0x00); it is sent as a bitmap, so 1-bit fields are read as one bit per usage either way.
                variable = bool(raw & 2) or g["size"] == 1
                if not raw & 1 and us and all(p == 7 for p, _ in us):
                    fields[rid].append((bits[rid], g["size"], g["count"], variable, [u for _, u in us], g["lmin"]))
                bits[rid] += width
            elif tag == 9 or tag == 11:        # Output / Feature: no input bits
                pass
            local, umin, umax = [], None, None
    return {"ids": ids, "fields": dict(fields)}


def decode_report(d, layout=None):
    """(report id or None, set of keyboard usages) from a keyboard IN report, or None if it is not one. With the
    interface's parsed report descriptor (parse_report_descriptor) any layout decodes; without, boot (8 bytes) and
    report id + bitmap are guessed."""
    if layout is not None:
        rid, body = (d[0], d[1:]) if layout["ids"] else (None, d)
        fl = layout["fields"].get(rid)
        if not fl:
            return None
        val = int.from_bytes(bytes(body), "little")
        out = set()
        for off, size, count, variable, us, lmin in fl:
            for e in range(count):
                v = (val >> (off + e * size)) & ((1 << size) - 1)
                if variable:
                    if v and e < len(us):
                        out.add(us[e])
                else:
                    j = v - lmin
                    if 0 <= j < len(us) and us[j] > 3:   # 0-3: no event / error codes
                        out.add(us[j])
        return rid, out
    if len(d) == 8:   # boot keyboard: modifiers, reserved, six usages
        mods = {0xE0 + i for i in range(8) if d[0] >> i & 1}
        return None, mods | {u for u in d[2:8] if u > 1}
    if len(d) >= 16 and d[0] not in (0,):   # report id + bitmap (NKRO): bit n = usage n, after the id byte
        rid = d[0]
        bits = d[1:]
        return rid, {8 * i + b for i, byte in enumerate(bits) for b in range(8) if byte >> b & 1}
    return None


def thr(span, depth=300):
    """A0.12's depth-to-delta (calibration.md): delta at `depth` (0.01 mm) for a key's span."""
    return min(span, ((depth * 65536 // 400) * span) >> 16)
