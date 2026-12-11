// Stands in for navigator.hid so CONNECT ONLINE's own code talks to a backend through the controller.
// Every report CONNECT sends goes out through the __hidOut binding; replies come back through __hidIn.
(() => {
  const devices = new Map();
  const hex = u8 => Array.from(u8, b => b.toString(16).padStart(2, "0")).join("");
  class ShimHIDDevice extends EventTarget {
    constructor(i) {
      super();
      Object.assign(this, { vendorId: i.vid, productId: i.pid, productName: i.name, opened: false, oninputreport: null, __id: i.id });
      this.collections = [{ usagePage: 0xff00, usage: 1, type: 1, children: [], inputReports: [{ reportId: 0 }], outputReports: [{ reportId: 0 }], featureReports: [] }];
    }
    async open() { this.opened = true; window.__hidOut(JSON.stringify({ id: this.__id, ev: "open" })); }
    async close() { this.opened = false; window.__hidOut(JSON.stringify({ id: this.__id, ev: "close" })); }
    async forget() {}
    async sendReport(reportId, data) {
      if (!this.opened) throw new DOMException("not opened", "InvalidStateError");
      const u8 = data instanceof ArrayBuffer ? new Uint8Array(data) : new Uint8Array(data.buffer, data.byteOffset, data.byteLength);
      window.__hidOut(JSON.stringify({ id: this.__id, reportId, hex: hex(u8) }));
    }
    async sendFeatureReport() { throw new DOMException("not supported", "NotSupportedError"); }
    async receiveFeatureReport() { throw new DOMException("not supported", "NotSupportedError"); }
  }
  const hid = new EventTarget();
  hid.getDevices = async () => [...devices.values()];
  hid.requestDevice = async ({ filters }) => {
    const ok = [...devices.values()].filter(d => (filters || []).some(f =>
      (f.vendorId === undefined || f.vendorId === d.vendorId) && (f.productId === undefined || f.productId === d.productId) &&
      (f.usagePage === undefined || d.collections.some(c => c.usagePage === f.usagePage))));
    window.__hidOut(JSON.stringify({ ev: "requestDevice", filters, picked: ok.map(d => d.__id) }));
    return ok;
  };
  Object.defineProperty(Navigator.prototype, "hid", { get() { return hid; }, configurable: true });
  window.__hidAdd = i => { const d = new ShimHIDDevice(i); devices.set(i.id, d); const e = new Event("connect"); e.device = d; hid.dispatchEvent(e); return true; };
  window.__hidRemove = id => { const d = devices.get(id); if (!d) return false; devices.delete(id); const e = new Event("disconnect"); e.device = d; hid.dispatchEvent(e); d.opened = false; return true; };
  window.__hidIn = (id, h) => {
    const d = devices.get(id); if (!d || !d.opened) return false;
    const u8 = new Uint8Array(h.match(/../g).map(x => parseInt(x, 16)));
    const e = new Event("inputreport"); e.device = d; e.reportId = 0; e.data = new DataView(u8.buffer);
    d.dispatchEvent(e); if (d.oninputreport) d.oninputreport(e); return true;
  };
})();
