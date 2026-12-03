#!/usr/bin/env python3
"""Export the base-run binary questions of the FreeCiv interventional-conditional games, for their base rates.

    python export_intcond_pool.py --run RUN_DIR --out base_pool.csv

Run once, by hand, on the run folder of forecastbench-sim's p5_t60_ic (intcond_v1/bank and intcond_v1/consol
pickles, not published); freeciv_intcond.py reads its output. One row per question with 0 < q < 1, q being its
frequency over the base run's replays (tags "base:"). The drawn cells' p_a are checked against it.
"""
import argparse, csv, json, pickle
from pathlib import Path
import numpy as np

PARAMS = ("k", "metric", "x", "sel_q", "gov", "tech", "wonder", "kind", "f")

ap = argparse.ArgumentParser()
ap.add_argument("--run", type=Path, required=True)
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()

rows, q_of = [], {}
for f in sorted((a.run / "intcond_v1/bank").glob("*.pkl")):
    bank, consol = pickle.load(open(f, "rb")), pickle.load(open(a.run / "intcond_v1/consol" / f.name, "rb"))
    base = np.array([t.split(":", 1)[0] == "base" for t in consol["tags"]])
    q = bank["Y"][:, base].mean(1)
    for i, c in enumerate(bank["bin"]):
        q_of[f"{f.stem}:b{i}"] = float(q[i])
        if 0 < q[i] < 1:
            rows.append(dict(id=f"{f.stem}:b{i}", world=f.stem, family=c["family"], T=c["T"],
                             **{p: c.get(p, "") for p in PARAMS}, subj=" ".join(c["subj"]), n=int(base.sum()),
                             q=round(float(q[i]), 6), text=c["text"]))
cells = json.load(open(a.run / "sets/intcond_v1/intcond_400.json"))
assert all(abs(q_of[c["qid"]] - c["p_a"]) < 1e-9 for c in cells)
with open(a.out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]))
    w.writeheader(); w.writerows(rows)
print(f"{len(rows)} base-run questions with 0 < q < 1; all {len(cells)} cells' p_a match")
