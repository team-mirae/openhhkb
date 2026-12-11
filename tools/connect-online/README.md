# tools/connect-online

Runs Topre's REALFORCE CONNECT ONLINE (`https://realforce-connect.online`) unmodified in headless Chrome, with
`navigator.hid` replaced so that every report goes to a backend you choose and is logged. No browser policy, uhid
device or root-owned grant is needed for the browser side. Write-up:
[`analysis/realforce-rc1-jis/connect-online-remap-and-flash-20261211.md`](../../analysis/realforce-rc1-jis/connect-online-remap-and-flash-20261211.md).

| File | What it does |
|---|---|
| `shim.js` | Injected before the page loads; provides `navigator.hid` with one device and relays reports through a CDP binding |
| `controller.mjs` | Starts `chrome-headless-shell` with remote debugging, injects the shim, spawns a backend, logs to `logs/*.jsonl` (firmware payloads redacted), and serves a local control API on `127.0.0.1:9400` |
| `vrc1_backend.py` | Virtual RC1 (`C1HJ0000`, A0.12) with ROM writes and a model of the updater. A flashed image that passes `E3` is saved to `fw/`. `VRC1_VERSION=0a000101` makes it report A0.11, so CONNECT offers its own update. |
| `proxy_backend.py` | Proxy to a real keyboard's vendor hidraw node (run as root). `E0`–`E3` are always refused. `C0`/`C2`/`C8` go through only while `ALLOW_WRITES` exists in this folder. |
| `tools/romdiff.py` | Compares the ROM blocks of two `realforce-read` logs |
| `tools/engineer.py` | Builds the test image: stock `C1HJ` A0.12 with the USB product string renamed to `TEAMMIRAE C1H` and both CRCs recomputed |

## Use

```sh
# vrc1 needs vrc1/vrc1-rom-defaults.json (tools/rc1-emu/difftest.py --dump); fw/ and logs/ must exist
mkdir -p fw logs vrc1
node controller.mjs vrc1                  # or: node controller.mjs proxy  (opens /dev/hidraw8 via sudo)
curl -s localhost:9400/dom                # visible controls with coordinates
curl -s "localhost:9400/click?x=600&y=480"   # "Connect to Device"
curl -s localhost:9400/eval -d 'document.body.innerText'
curl -s "localhost:9400/read?b=40,47"     # proxy mode: C1 reads of your own, not shown to the page
curl -s "localhost:9400/file?sel=input%5Btype%3Dfile%5D&path=/abs/path.rfb"   # manual update file
curl -s localhost:9400/quit
```

Paths that are specific to the machine this ran on are at the top of `controller.mjs` (the Chrome binary from
Playwright's cache, `/dev/hidraw8`). `fw/`, `logs/`, `vrc1/`, `profile-*/` and `ALLOW_WRITES` are git-ignored: they
hold firmware, the keyboard's own settings, or a write switch.
