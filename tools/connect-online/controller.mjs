// Runs REALFORCE CONNECT ONLINE in headless Chrome with shim.js in place of WebHID, wired to a backend.
// usage: node controller.mjs vrc1|proxy [port]
// Control: curl localhost:9400/eval -d 'js'  |  /shot  |  /file?sel=CSS&path=FILE  |  /dom
import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
const mode = process.argv[2], CTL = 9400, DBG = 9333;
const dir = new URL(".", import.meta.url).pathname;
const CHROME = process.env.HOME + "/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell";
const DEV = mode === "vrc1" ? { id: "vrc1", vid: 0x0853, pid: 0x031a, name: "REALFORCE C1H" }
                            : { id: "x1p", vid: 0x0853, pid: 0x0322, name: "REALFORCE X1P JP TKL" };
const logf = fs.createWriteStream(`${dir}logs/${mode}-${new Date().toISOString().replace(/[:.]/g, "")}.jsonl`);
const t0 = Date.now();
const log = o => logf.write(JSON.stringify({ t: (Date.now() - t0) / 1000, ...o }) + "\n");
const redact = h => h.startsWith("aaaae2") ? h.slice(0, 14) + "…" : h;   // keep firmware out of the log

const be = mode === "vrc1" ? spawn("python3", [dir + "vrc1_backend.py"]) : spawn("sudo", ["python3", dir + "proxy_backend.py", "/dev/hidraw8"]);
be.stderr.on("data", d => log({ ev: "backend-stderr", text: String(d) }));
const chrome = spawn(CHROME, [`--remote-debugging-port=${DBG}`, `--user-data-dir=${dir}profile-${mode}`, "--window-size=1400,900", "about:blank"]);
chrome.stderr.on("data", () => {});
await new Promise(r => setTimeout(r, 1500));
const targets = await (await fetch(`http://127.0.0.1:${DBG}/json`)).json();
const ws = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let seq = 0; const pend = new Map();
const cdp = (method, params = {}) => new Promise((res, rej) => { const id = ++seq; pend.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });
const ev = async expr => (await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.value;
let current = { ...DEV }, present = false;
ws.onmessage = async m => {
  const msg = JSON.parse(m.data);
  if (msg.id && pend.has(msg.id)) { const p = pend.get(msg.id); pend.delete(msg.id); msg.error ? p.rej(new Error(JSON.stringify(msg.error))) : p.res(msg.result); return; }
  if (msg.method === "Runtime.bindingCalled" && msg.params.name === "__hidOut") {
    const o = JSON.parse(msg.params.payload);
    if (o.hex) { log({ dir: "out", hex: redact(o.hex) }); be.stdin.write(`OUT ${o.hex}\n`); }
    else log({ ev: "shim", ...o });
  } else if (msg.method === "Runtime.consoleAPICalled") {
    log({ ev: "console", text: msg.params.args.map(a => a.value ?? a.description).join(" ").slice(0, 500) });
  } else if (msg.method === "Page.loadEventFired") {
    present = await ev(`__hidAdd(${JSON.stringify(current)})`); log({ ev: "device-added", dev: current });
  }
};
let buf = "", rawWait = null;  // /read: a C1 read of my own, kept away from the page
be.stdout.on("data", async d => {
  buf += d; let i;
  while ((i = buf.indexOf("\n")) >= 0) {
    const line = buf.slice(0, i); buf = buf.slice(i + 1);
    const [k, ...rest] = line.split(" ");
    if (k === "IN" && rawWait && rest[0].slice(4, 6) === "c1") { log({ dir: "in-ctl", hex: rest[0] }); const r = rawWait; rawWait = null; r(rest[0]); continue; }
    if (k === "IN") { log({ dir: "in", hex: rest[0] }); await ev(`__hidIn(${JSON.stringify(current.id)}, ${JSON.stringify(rest[0])})`); }
    else if (k === "LOG") log({ ev: "backend", text: rest.join(" ") });
    else if (k === "RESET") {
      const [before, after, ...name] = rest; log({ ev: "reset", before: +before, after: +after });
      setTimeout(async () => { await ev(`__hidRemove(${JSON.stringify(current.id)})`); log({ ev: "device-removed" });
        setTimeout(async () => { current = { ...current, name: name.join(" ") || current.name }; await ev(`__hidAdd(${JSON.stringify(current)})`); log({ ev: "device-added", dev: current }); }, +after * 1000);
      }, +before * 1000);
    }
  }
});
await cdp("Runtime.enable"); await cdp("Page.enable"); await cdp("DOM.enable");
await cdp("Runtime.addBinding", { name: "__hidOut" });
await cdp("Page.addScriptToEvaluateOnNewDocument", { source: fs.readFileSync(dir + "shim.js", "utf8") });
await cdp("Page.navigate", { url: "https://realforce-connect.online/" });
log({ ev: "start", mode, dev: DEV });

http.createServer(async (req, res) => {
  const u = new URL(req.url, "http://x"); let body = ""; for await (const c of req) body += c;
  try {
    let out;
    if (u.pathname === "/eval") out = await ev(body);
    else if (u.pathname === "/shot") { const r = await cdp("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(dir + "logs/shot.png", Buffer.from(r.data, "base64")); out = "logs/shot.png"; }
    else if (u.pathname === "/file") {
      const doc = await cdp("DOM.getDocument", { depth: -1, pierce: true });
      const q = await cdp("DOM.querySelector", { nodeId: doc.root.nodeId, selector: u.searchParams.get("sel") });
      await cdp("DOM.setFileInputFiles", { nodeId: q.nodeId, files: [u.searchParams.get("path")] }); out = "set";
    }
    else if (u.pathname === "/dom") out = await ev(`(() => { const w = []; document.querySelectorAll("button,input,a,[role=button],[role=tab],select,label,h1,h2,h3,.p-dialog").forEach((e, i) => { const r = e.getBoundingClientRect(); if (r.width) w.push(i + " " + e.tagName + " " + (e.type || "") + " " + JSON.stringify((e.innerText || e.value || e.getAttribute("aria-label") || e.title || "").trim().slice(0, 60)) + " @" + Math.round(r.x) + "," + Math.round(r.y)); }); return w.join("\\n"); })()`);
    else if (u.pathname === "/click") { const [x, y] = [+u.searchParams.get("x"), +u.searchParams.get("y")];
      for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 }); out = "clicked"; }
    else if (u.pathname === "/key") { const k = u.searchParams.get("k"), mod = +(u.searchParams.get("mod") || 0);
      await cdp("Input.dispatchKeyEvent", { type: u.searchParams.get("type") || "rawKeyDown", key: k, modifiers: mod, windowsVirtualKeyCode: +(u.searchParams.get("vk") || 0) }); out = "key"; }
    else if (u.pathname === "/read") {   // read-only: C1 ROM blocks only
      const blks = u.searchParams.get("b").split(",").map(x => parseInt(x, 16)); const res = {};
      for (const blk of blks) {
        const h = "aaaac10001" + blk.toString(16).padStart(2, "0") + "00".repeat(58);
        log({ dir: "out-ctl", hex: h });
        res[blk.toString(16)] = await new Promise(r => { rawWait = r; be.stdin.write(`OUT ${h}\n`); setTimeout(() => r("timeout"), 1000); });
        res[blk.toString(16)] = res[blk.toString(16)].slice(12, 76);
      }
      out = res;
    }
    else if (u.pathname === "/quit") { out = "bye"; setTimeout(() => { be.kill(); chrome.kill(); process.exit(0); }, 200); }
    res.end(typeof out === "string" ? out : JSON.stringify(out));
  } catch (e) { res.statusCode = 500; res.end(String(e)); }
}).listen(CTL, "127.0.0.1");
