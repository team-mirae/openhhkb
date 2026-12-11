"""romdiff.py A B : ROM blocks from two rfread jsonl logs (or sweep.json), print blocks that differ."""
import json, sys
def load(p):
    if p.endswith(".json"):
        return {int(k[3:], 16): v[:64] for k, v in json.load(open(p)).items() if k.startswith("c1:")}
    rows = [json.loads(l) for l in open(p)]; out, last = {}, None
    for r in rows:
        if r.get("dir") == "out" and r["hex"][4:6] == "c1": last = int(r["hex"][10:12], 16)
        elif r.get("dir") == "in" and r["hex"][4:6] == "c1" and last is not None:
            out[last] = r["hex"][12:12 + 64]; last = None
    return out
a, b = load(sys.argv[1]), load(sys.argv[2])
diff = [k for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
print(f"{len(a)} vs {len(b)} blocks, {len(diff)} differ")
for k in diff:
    if k == 2: print("  block 0x02 differs (unit number block, not shown)"); continue
    print(f"  {k:#04x}\n    {a.get(k)}\n    {b.get(k)}")
