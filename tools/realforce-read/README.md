# tools/realforce-read/

Read-only queries to a real REALFORCE's vendor interface (interface 2) on Linux, through its `/dev/hidrawN` node.
`rfread.py` sends only `02` (device info), `C1` (ROM block read) and `C3` (RAM block read); an assert refuses any
other command. Every report is logged to a JSONL file.

```
sudo python3 tools/realforce-read/rfread.py /dev/hidrawN OUT.jsonl [info|connect|rom|ram|all]
```

| Mode | Sends |
|---|---|
| `info` (default) | `02` |
| `connect` | The reads REALFORCE CONNECT makes while connecting, in its order |
| `rom` | `C1` blocks 0–191 |
| `ram` | `C3` blocks 0–160 |
| `all` | `02`, then all ROM and RAM blocks |

The block ranges are the ones the RC1's A0.12 application answers. Find the right node first: it is the hidraw
device of the keyboard's interface 2 (usage page `0xFF00`), not its keyboard or mouse interfaces.

Used on 2026-12-11 against a real REALFORCE X1P JP TKL (A1.13):
[`../../analysis/realforce-x1p-jp-tkl/live-reads-20261211.md`](../../analysis/realforce-x1p-jp-tkl/live-reads-20261211.md).

The logs hold the keyboard's own settings (keymaps, profile names, a unit number in ROM block 2). Keep raw logs out of
git; mask the unit number before committing anything derived from them, as was done for the X1P.

## rflive.py (macOS, RC1 A0.12)

Live key-sensor reads through `../passthrough/hidbridge`: only `02` and `C3`, refused otherwise by an assert. One
read takes about 16 ms, so it watches one key closely (`one SLOT SECONDS`) or a few keys at a time
(`all SECONDS 60,18,30`). C3 block n is key number n + 1 (pressed flag, raw ADC count, rest, span). Logs go to
`analysis/<device>/captures/live-*.jsonl`, which is git-ignored. Results: `../../analysis/realforce-rc1-jis/live-reads-20261220.md`.
