"""STM32L0 USB full-speed device peripheral (RM0367 §31) and a minimal virtual host that drives it.

The host is transaction-level: every 125 µs it tries the next token of the current transfer. A token gets
the answer the real peripheral would give from the endpoint's STAT bits (VALID / NAK / STALL), so the firmware's
own USB stack (ST's PCD driver + USB device library) runs unmodified.
"""
import collections
import struct

PMA = 0x40006000
PMA_SIZE = 0x400

EP_CTR_RX, EP_DTOG_RX, EP_STAT_RX, EP_SETUP = 1 << 15, 1 << 14, 3 << 12, 1 << 11
EP_CTR_TX, EP_DTOG_TX, EP_STAT_TX = 1 << 7, 1 << 6, 3 << 4
STAT_DISABLED, STAT_STALL, STAT_NAK, STAT_VALID = 0, 1, 2, 3

ISTR_CTR, ISTR_RESET, ISTR_SOF, ISTR_ESOF, ISTR_SUSP, ISTR_WKUP = 1 << 15, 1 << 10, 1 << 9, 1 << 8, 1 << 11, 1 << 12


class Stall(Exception):
    pass


class USB:
    def __init__(self, m, base):
        self.m, self.base, self.size = m, base, 0x400
        self.r = collections.defaultdict(int)
        self.pma = bytearray(PMA_SIZE)
        self.host = Host(self)
        self.connected = False
        self.next = None

    # ---- PMA ------------------------------------------------------------------------------------------------
    def map_pma(self, by_page):
        by_page[PMA] = PMAView(self)

    def pma_rd16(self, a):
        return struct.unpack_from("<H", self.pma, a & 0x3FE)[0]

    def pma_wr16(self, a, v):
        struct.pack_into("<H", self.pma, a & 0x3FE, v & 0xFFFF)

    def bd(self, ep):
        b = self.r[0x50] & 0xFFF8
        return b + ep * 8

    def tx_buf(self, ep):
        d = self.bd(ep)
        addr, cnt = self.pma_rd16(d), self.pma_rd16(d + 2) & 0x3FF
        return bytes(self.pma[addr:addr + cnt])

    def rx_put(self, ep, data):
        d = self.bd(ep)
        addr = self.pma_rd16(d + 4)
        cr = self.pma_rd16(d + 6)
        blsize, nb = cr >> 15, (cr >> 10) & 0x1F
        cap = (nb + 1) * 32 if blsize else nb * 2
        if len(data) > cap:
            raise ValueError(f"EP{ep} OUT buffer {cap} B < {len(data)} B")
        self.pma[addr:addr + len(data)] = data
        self.pma_wr16(d + 6, (cr & 0xFC00) | len(data))

    # ---- registers ------------------------------------------------------------------------------------------
    def read(self, off):
        if off == 0x44:
            return self.istr()
        return self.r[off]

    def istr(self):
        v = self.r[0x44] & ~(ISTR_CTR | 0x1F)
        for ep in range(8):
            epr = self.r[ep * 4]
            if epr & (EP_CTR_RX | EP_CTR_TX):
                v |= ISTR_CTR | ep | (0x10 if epr & EP_CTR_RX else 0)
                break
        return v

    def write(self, off, value, old):
        if off < 0x20:  # EPnR
            value &= 0xFFFF
            new = old
            # rc_w0 bits: writing 0 clears, 1 leaves
            for b in (EP_CTR_RX, EP_CTR_TX):
                if not value & b:
                    new &= ~b
            # toggle bits: writing 1 flips
            new ^= value & (EP_DTOG_RX | EP_STAT_RX | EP_DTOG_TX | EP_STAT_TX)
            # read/write: EP_TYPE, EP_KIND, EA
            new = (new & ~0x070F) | (value & 0x070F)
            self.r[off] = new
            return
        if off == 0x44:  # ISTR: rc_w0 for the event bits
            self.r[off] = old & (value | ISTR_CTR | 0x1F)
            self.update_irq()
            return
        self.r[off] = value
        if off == 0x40:
            self.update_irq()
        if off == 0x58:  # BCDR: DPPU is the D+ pull-up, i.e. "attach"
            if value & (1 << 15) and not old & (1 << 15):
                self.host.attach()
            elif not value & (1 << 15) and old & (1 << 15):
                self.host.detach()

    def ep_stat_tx(self, ep):
        return (self.r[ep * 4] >> 4) & 3

    def ep_stat_rx(self, ep):
        return (self.r[ep * 4] >> 12) & 3

    def _set_stat(self, ep, tx=None, rx=None):
        v = self.r[ep * 4]
        if tx is not None:
            v = (v & ~EP_STAT_TX) | tx << 4
        if rx is not None:
            v = (v & ~EP_STAT_RX) | rx << 12
        self.r[ep * 4] = v

    def find_ep(self, addr):
        for ep in range(8):
            if self.r[ep * 4] & 0xF == addr and (ep == 0 or self.r[ep * 4] & 0x0600 or self.r[ep * 4] & 0x3030):
                return ep
        return None

    def update_irq(self):
        cntr = self.r[0x40]
        istr = self.istr()
        if istr & cntr & 0xFF80:  # CTRM..L1REQM map to the same ISTR bits
            self.m.pend(31)

    def raise_istr(self, bits):
        self.r[0x44] |= bits
        self.update_irq()

    # ---- bus-level operations used by the host ---------------------------------------------------------------
    def bus_reset(self):
        for ep in range(8):
            self.r[ep * 4] = 0
        self.r[0x4C] = 0
        self.raise_istr(ISTR_RESET)

    def token_setup(self, addr, ep_addr, data):
        ep = self.find_ep(ep_addr) if self.r[0x4C] & 0x80 else None
        if ep is None or self.r[0x4C] & 0x7F != addr:
            return "timeout"
        self.rx_put(ep, data)
        v = self.r[ep * 4]
        v |= EP_CTR_RX | EP_SETUP
        v = (v & ~EP_STAT_RX) | STAT_NAK << 12
        v = (v & ~EP_STAT_TX) | STAT_NAK << 4  # SETUP also NAKs the TX side until the stack prepares it
        v |= EP_DTOG_TX  # data stage starts with DATA1
        v &= ~EP_DTOG_RX
        v |= EP_DTOG_RX
        self.r[ep * 4] = v
        self.update_irq()
        return "ack"

    def token_in(self, addr, ep_addr):
        ep = self.find_ep(ep_addr) if self.r[0x4C] & 0x80 else None
        if ep is None or self.r[0x4C] & 0x7F != addr:
            return "timeout", None
        if self.r[ep * 4] & EP_CTR_TX:
            return "nak", None  # the previous IN is not serviced yet
        st = self.ep_stat_tx(ep)
        if st == STAT_STALL:
            return "stall", None
        if st != STAT_VALID:
            return "nak", None
        data = self.tx_buf(ep)
        v = self.r[ep * 4]
        v = (v & ~EP_STAT_TX) | STAT_NAK << 4
        v ^= EP_DTOG_TX
        v |= EP_CTR_TX
        self.r[ep * 4] = v
        self.update_irq()
        return "ack", data

    def token_out(self, addr, ep_addr, data):
        ep = self.find_ep(ep_addr) if self.r[0x4C] & 0x80 else None
        if ep is None or self.r[0x4C] & 0x7F != addr:
            return "timeout"
        if self.r[ep * 4] & EP_CTR_RX:
            return "nak"
        st = self.ep_stat_rx(ep)
        if st == STAT_STALL:
            return "stall"
        if st != STAT_VALID:
            return "nak"
        self.rx_put(ep, data)
        v = self.r[ep * 4]
        v = (v & ~EP_STAT_RX) | STAT_NAK << 12
        v ^= EP_DTOG_RX
        v |= EP_CTR_RX
        v &= ~EP_SETUP
        self.r[ep * 4] = v
        self.update_irq()
        return "ack"

    # ---- time -----------------------------------------------------------------------------------------------
    def next_event(self):
        return self.next

    def tick(self):
        if self.next is not None and self.m.now >= self.next:
            self.next = None
            self.host.step()

    def schedule(self, us):
        t = self.m.now + us
        self.next = t if self.next is None else min(self.next, t)

    def reset_hw(self):
        self.r.clear()
        self.next = None
        self.host.detach()

    def disconnect(self):
        self.host.detach()


class PMAView:
    """Packet memory, 16-bit wide, mapped at 0x40006000."""

    def __init__(self, usb):
        self.usb = usb
        self.base, self.size = PMA, 0x400
        self.r = collections.defaultdict(int)

    def read(self, off):
        return struct.unpack_from("<I", self.usb.pma, off)[0]

    raw = read

    def write(self, off, value, old):
        struct.pack_into("<I", self.usb.pma, off, value & 0xFFFFFFFF)


class Host:
    """A USB host with one device on its port. Transfers are generators that yield after each token so the
    firmware runs in between; step() advances the current one."""

    FRAME_US = 125

    def __init__(self, usb):
        self.usb = usb
        self.state = "detached"
        self.queue = collections.deque()   # (generator, callback)
        self.cur = None
        self.addr = 0
        self.log = []
        self.config = None
        self.interrupt_in = {}             # ep address -> callback(data)
        self.poll = []                     # interrupt IN endpoints to poll
        self.poll_idx = 0
        self.on_enumerated = None
        self.descriptors = {}

    # ---- port events ----------------------------------------------------------------------------------------
    def attach(self):
        if self.state != "detached":
            return
        self.state = "attached"
        self.log.append((self.usb.m.now, "attach"))
        self.queue.clear()
        self.cur = None
        self.addr = 0
        self.poll = []
        self.queue.append((self._enumerate(), None))
        self.usb.schedule(100_000)  # host debounce before reset

    def detach(self):
        if self.state != "detached":
            self.log.append((self.usb.m.now, "detach"))
        self.state = "detached"
        self.queue.clear()
        self.cur = None
        self.poll = []

    # ---- scheduling -----------------------------------------------------------------------------------------
    def submit(self, gen, cb=None):
        self.queue.append((gen, cb))
        self.usb.schedule(self.FRAME_US)

    def step(self):
        if self.state == "detached":
            return
        if self.cur is None and self.queue:
            self.cur = self.queue.popleft()
        if self.cur is not None:
            gen, cb = self.cur
            try:
                wait = next(gen)
            except StopIteration as done:
                self.cur = None
                if cb:
                    cb(done.value)
                wait = 0
            except Stall as e:
                self.cur = None
                if cb:
                    cb(e)
                wait = 0
            self.usb.schedule(max(wait or self.FRAME_US, 1))
            return
        if self.poll:  # idle: poll interrupt IN endpoints
            ep = self.poll[self.poll_idx % len(self.poll)]
            self.poll_idx += 1
            res, data = self.usb.token_in(self.addr, ep & 0x7F)
            if res == "ack" and ep in self.interrupt_in:
                self.interrupt_in[ep](data)
            self.usb.schedule(1000 // max(len(self.poll), 1))

    # ---- transfers ------------------------------------------------------------------------------------------
    def control(self, bmrt, breq, wval, widx, wlen, data=b""):
        setup = struct.pack("<BBHHH", bmrt, breq, wval, widx, wlen if bmrt & 0x80 else len(data))
        for _ in range(50):
            res = self.usb.token_setup(self.addr, 0, setup)
            if res == "ack":
                yield self.FRAME_US
                break
            yield self.FRAME_US
        else:
            raise Stall("setup timeout")
        got = b""
        mps = getattr(self, "mps0", 64)  # EP0 max packet size: 64 on the Hybrid, 8 on the REALFORCE RC1
        if bmrt & 0x80:
            while len(got) < wlen:
                res, d = yield from self._in(0)
                got += d
                if len(d) < mps:
                    break
            yield from self._out(0, b"")  # status
            return got
        off = 0
        while off < len(data):
            yield from self._out(0, data[off:off + mps])
            off += mps
        yield from self._in(0)  # status
        return b""

    def _in(self, ep, tries=20000):
        for _ in range(tries):
            res, d = self.usb.token_in(self.addr, ep)
            if res == "ack":
                yield self.FRAME_US  # the next token goes out in a later (micro)frame
                return res, d
            if res == "stall":
                raise Stall(f"IN ep{ep} stalled")
            yield self.FRAME_US
        raise Stall(f"IN ep{ep} timeout")

    def _out(self, ep, data, tries=20000):
        for _ in range(tries):
            res = self.usb.token_out(self.addr, ep, data)
            if res == "ack":
                yield self.FRAME_US
                return
            if res == "stall":
                raise Stall(f"OUT ep{ep} stalled")
            yield self.FRAME_US
        raise Stall(f"OUT ep{ep} timeout")

    def interrupt_out(self, ep, data):
        yield from self._out(ep, data)

    # ---- enumeration ----------------------------------------------------------------------------------------
    def _enumerate(self):
        self.usb.bus_reset()
        yield 20_000
        dev = yield from self.control(0x80, 6, 0x0100, 0, 64)
        self.mps0 = dev[7] if len(dev) >= 8 else 64
        self.usb.bus_reset()
        yield 20_000
        yield from self.control(0x00, 5, 1, 0, 0)   # SET_ADDRESS 1
        self.addr = 1
        yield 2_000
        dev = yield from self.control(0x80, 6, 0x0100, 0, 18)
        cfg = yield from self.control(0x80, 6, 0x0200, 0, 9)
        total = struct.unpack_from("<H", cfg, 2)[0]
        cfg = yield from self.control(0x80, 6, 0x0200, 0, total)
        self.descriptors["device"] = dev
        self.descriptors["config"] = cfg
        strings = {}
        lang = yield from self.control(0x80, 6, 0x0300, 0, 255)
        for idx in (dev[14], dev[15], dev[16]):
            if idx:
                s = yield from self.control(0x80, 6, 0x0300 | idx, 0x0409, 255)
                strings[idx] = s[2:].decode("utf-16-le", "replace")
        self.descriptors["strings"] = strings
        yield from self.control(0x00, 9, 1, 0, 0)  # SET_CONFIGURATION 1
        self.config = parse_config(cfg)
        reports = {}
        for itf in self.config["interfaces"]:
            if itf["class"] == 3:
                try:
                    yield from self.control(0x21, 0x0A, 0, itf["num"], 0)  # SET_IDLE
                except Stall:
                    pass
                rd = yield from self.control(0x81, 6, 0x2200, itf["num"], itf["report_len"] or 255)
                reports[itf["num"]] = rd
        self.descriptors["reports"] = reports
        self.poll = [ep["addr"] for itf in self.config["interfaces"] for ep in itf["eps"]
                     if ep["addr"] & 0x80 and ep["type"] == 3]
        self.state = "configured"
        if self.on_enumerated:
            self.on_enumerated(self)
        return True


def parse_config(cfg):
    out = {"interfaces": []}
    i = 0
    itf = None
    while i + 2 <= len(cfg):
        ln, typ = cfg[i], cfg[i + 1]
        if ln == 0:
            break
        d = cfg[i:i + ln]
        if typ == 4:
            itf = {"num": d[2], "class": d[5], "sub": d[6], "proto": d[7], "eps": [], "report_len": 0}
            out["interfaces"].append(itf)
        elif typ == 0x21 and itf is not None:
            itf["country"] = d[4]
            itf["report_len"] = struct.unpack_from("<H", d, 7)[0]
        elif typ == 5 and itf is not None:
            itf["eps"].append({"addr": d[2], "type": d[3] & 3, "size": struct.unpack_from("<H", d, 4)[0],
                               "interval": d[6]})
        i += ln
    return out
