#!/usr/bin/env python3
"""The FreeCiv interventional conditionals: figures, appendix table, macros and per-model scores.

As micropolis_intcond.py, on FreeCiv: question A at turn 90 is asked with the turn-60 report, then again after an
intervention X done to the turn-60 save (gold, five technologies, or Monarchy, given to one civilization). The
target is P(A | do X), over 1,000 replays with X, against P(A) over 1,000 without. Reads datasets/freeciv-intcond
(see its README); a key's answer is its first parsed row. Independence is A's base rate in the other games, matched
as the paper's FreeCiv baselines match (make_freeciv_baselines.py), over base_pool.csv.

Writes into the manuscript checkout:

- figures/fig_freeciv_intcond.pdf and fig_freeciv_intcond_eci.pdf: model move against the true shift, and turn-2
  excess Brier against ECI with independence;
- data/appendix_tables/freeciv_intcond_blocks.tex: per model, turn-2 excess Brier and gain by intervention and civ;
- data/freeciv_intcond_macros.tex: \\FCIC* macros for the prose;
- data/freeciv/freeciv_intcond_scores.csv and freeciv_intcond_summary.json: the numbers behind them.

Usage:
    freeciv_intcond.py --intcond DIR --datadir DIR --model-names CSV --paper-root DIR
"""
import argparse
import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).parents[1] / "micropolis/scripts"), str(Path(__file__).parents[1] / "micropolis")]
from micropolis_natcond import (capability, cell_update, core_macros, fmt, forecastbench, below, num, per_model,
                                read_jsonl, report, short_names, summarize, write_figure)
from fbsim_paper.baselines import base_rates
from fbsim_paper.natcond import answers, score
from freeciv_templates import PARAMS, Reports, template

ARMS = ["gold", "tech", "mon"]
WHO = ["treated", "other"]
BLOCKS = [f"{a}:{w}" for a in ARMS for w in WHO]
ARM_NAMES = dict(gold="Gold", tech="Tech", mon="Mon")
WHO_NAMES = dict(treated="Edited", other="Other")
ARM_OF = {"t1ic": "t1", "t2ic": "t2"}


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--intcond", type=Path, required=True, help="the data archive's datasets/freeciv-intcond")
    ap.add_argument("--datadir", type=Path, required=True, help="paper-inputs/micropolis, for model_scores.csv (ECI)")
    ap.add_argument("--model-names", type=Path, required=True, help="paper-inputs/model_names.csv")
    ap.add_argument("--paper-root", type=Path, required=True)
    return ap.parse_args()


def independence(cells, pool, reports):
    """Each cell's base rate of A, as make_freeciv_baselines.py: same template in the other games (a threshold as
    the log-scale bin of its ratio to the civilization's turn-60 value), else the same family. Also the run
    scorer's variant (score_intcond_v1.py), which matches thresholds on the quantile they were set at (sel_q)."""
    norm = lambda d: {p: "" if d.get(p) is None else str(d[p]) for p in PARAMS + ("x", "sel_q")}
    items = [dict(p, **norm(p), q=float(p["q"])) for p in pool]
    by_id = {p["id"]: p for p in items}
    for c in cells:  # an asked question with 0 < q < 1 is in the pool; the rest (q at the bounds) are not drawn
        assert c["qid"] in by_id, c["qid"]
    tmpl = lambda c: template(c, reports)
    tmpl_sel = lambda c: (c["family"], c["sel_q"]) + tuple(c[p] for p in PARAMS)
    fam = lambda c: c["family"]
    paper = dict(zip(by_id, base_rates(items, [tmpl, fam])))
    sel = dict(zip(by_id, base_rates(items, [tmpl_sel, fam])))
    return np.array([paper[c["qid"]] for c in cells]), np.array([sel[c["qid"]] for c in cells])


def as_natcond(c):
    """The cell in natural-conditional form, so that fbsim_paper.natcond scores it: B is the arm."""
    return dict(cell_id=c["cell_id"], block=f"{c['arm']}:{c['who']}", arm=c["arm"], who=c["who"], world=c["world"],
                question_id_a=c["qid"], question_id_b=c["arm"], p_a=c["p_a"], p_a_given_b=c["p_a_do"])


def effect_sizes(path):
    """Median |P(A | do X) - P(A)| and the share above 0.1, by arm and civ, over every mid-range question the
    intervention leaves well defined (deltas.jsonl.gz: mid and not excluded), not just the drawn ones."""
    out = {}
    rows = [d for d in read_jsonl(path) if d["mid"] and not d["excluded"]]
    for a in ARMS:
        for w in WHO:
            d = np.array([abs(r["p_a_do"] - r["p_a"]) for r in rows if r["arm"] == a and r["who"] == w])
            out[f"{a}:{w}"] = dict(n=len(d), median=float(np.median(d)), above_01=float((d > 0.1).mean()))
    return out


def main():
    args = parse_args()
    raw = json.load(open(args.intcond / "intcond_400.json"))
    cells = [as_natcond(c) for c in raw]
    rows = read_jsonl(args.intcond / "results.jsonl.gz")
    for r in rows:  # the run's arms and items in fbsim_paper.natcond's form: t1 <qid>, t2 <qid>|<arm>
        r["arm"] = ARM_OF[r["arm"]]
    ans = answers(rows)
    eci = {r["slug"]: float(r["ECI"]) for r in csv.DictReader(open(args.datadir / "model_scores.csv"))}
    short = short_names(args.model_names)
    asked = sorted({r["model"] for r in rows})
    models = sorted({m for m, _, _ in ans}, key=lambda m: -eci[m])  # the models with answers
    scored = score(cells, ans, models)
    by_model = defaultdict(list)
    for s in scored:
        by_model[s["model"]].append(s)

    # cells with a turn served by another provider than the model's usual one (the Azure fill-in)
    prov = {}
    for r in rows:
        k = (r["model"], r["arm"], r["item"])
        if r["value"] is not None and k not in prov:
            prov[k] = r.get("provider") or ""
    azure = {m: sum(prov.get((m, "t1", c["question_id_a"])) == "Azure" or
                    prov.get((m, "t2", f"{c['question_id_a']}|{c['arm']}")) == "Azure" for c in cells) for m in models}

    pool = list(csv.DictReader(open(args.intcond / "base_pool.csv")))
    rate, rate_sel = independence(raw, pool, Reports(args.intcond / "reports"))
    qg = np.array([c["p_a_given_b"] for c in cells])
    blk = np.array([c["block"] for c in cells])
    arm = np.array([c["arm"] for c in cells])
    indep, indep_sel = (rate - qg) ** 2, (rate_sel - qg) ** 2
    true_p = (np.array([c["p_a"] for c in cells]) - qg) ** 2
    base = dict(independence=float(indep.mean()), true_p=float(true_p.mean()),
                independence_by_block={b: float(indep[blk == b].mean()) for b in BLOCKS},
                independence_by_arm={a: float(indep[arm == a].mean()) for a in ARMS},
                true_p_by_block={b: float(true_p[blk == b].mean()) for b in BLOCKS},
                independence_sel_q=float(indep_sel.mean()))

    per = {}
    for m in models:
        s = by_model[m]
        per[m] = per_model(s, eci[m], BLOCKS, ("excess_t2", "gain", "move"),
                           excess_t1=float(np.mean([(x["p1"] - x["q"]) ** 2 for x in s])), azure_cells=azure[m])
        per[m]["by_arm"] = {a: dict(n=sum(x["block"].startswith(a + ":") for x in s),
                                    **{k: float(np.mean([x[k] for x in s if x["block"].startswith(a + ":")]))
                                       for k in ("excess_t2", "gain", "move")}) for a in ARMS}
        per[m]["slope"] = float(np.polyfit([x["target"] for x in s], [x["move"] for x in s], 1)[0])
        gold = [x for x in s if x["block"].startswith("gold:")]
        per[m]["gold_abs_move"] = float(np.mean([abs(x["move"]) for x in gold]))
    x, y, rho, rho_p, rho_ci = capability(models, per)
    upd = cell_update(scored, cells)
    summary = summarize(cells, models, scored, per, y, rho, rho_p, rho_ci, base, upd, after_blocks=dict(
        arms=dict(Counter(c["arm"] for c in cells)), questions=len({c["question_id_a"] for c in cells}),
        anchors={a: len({c["world"] for c in cells if c["arm"] == a}) for a in ARMS},
        models_without_answers=[m for m in asked if m not in models]))
    summary["forecastbench"] = forecastbench(models, per, args.datadir)
    summary["effect_sizes"] = effect_sizes(args.intcond / "deltas.jsonl.gz")
    d = np.abs(qg - np.array([c["p_a"] for c in cells]))
    summary["drawn_shift"] = dict(median=float(np.median(d)), above_01=float((d > 0.1).mean()),
                                  above_02=float((d > 0.2).mean()))
    paper = args.paper_root
    write_outputs(paper, cells, models, per, short, summary)

    best = min(models, key=lambda m: per[m]["excess_t2"])
    worst = max(models, key=lambda m: per[m]["excess_t2"])
    t1 = [per[m]["excess_t1"] for m in models]
    ex = [per[m]["excess_t2"] for m in models]
    eff, sh = summary["effect_sizes"], summary["drawn_shift"]
    macros = core_macros(cells, models, scored, summary, rho_ci, after_cells=dict(
        NQuestions=str(summary["questions"]), NAnchorsMon=str(summary["anchors"]["mon"]),
        NAsked=str(len(asked)), NGames=str(len({c["world"] for c in cells})), NPool=f"{len(pool):,}"))
    macros.update(
        BestExcess=num(per[best]["excess_t2"]), BestModel=short.get(best, best),
        WorstExcess=num(per[worst]["excess_t2"]), WorstModel=short.get(worst, worst),
        ExcessTOneLo=num(min(t1)), ExcessTOneHi=num(max(t1)), ExcessTOneMean=num(float(np.mean(t1))),
        TOneShare=f"{100 * np.mean(t1) / np.mean(ex):.0f}",
        GainLo=num(min(per[m]["gain"] for m in models)), GainHi=num(max(per[m]["gain"] for m in models)),
        SlopeLo=num(min(per[m]["slope"] for m in models), 2), SlopeHi=num(max(per[m]["slope"] for m in models), 2),
        IndependenceSelQ=num(base["independence_sel_q"]),
        AzureGPTFive=str(azure.get("openai/gpt-5", 0)), AzureGPTFiveMini=str(azure.get("openai/gpt-5-mini", 0)),
        AzureOther=str(sum(v for m, v in azure.items() if m not in ("openai/gpt-5", "openai/gpt-5-mini"))),
        ShiftMedian=num(sh["median"]), ShiftAboveOne=f"{100 * sh['above_01']:.0f}",
        ShiftAboveTwo=f"{100 * sh['above_02']:.0f}",
        GoldAbsMove=num(float(np.mean([per[m]["gold_abs_move"] for m in models]))),
        GoldAbsShift=num(float(np.mean([abs(upd["target"][c["cell_id"]]) for c in cells if c["arm"] == "gold"]))))
    for a in ARMS:
        ex_a = [per[m]["by_arm"][a]["excess_t2"] for m in models]
        ind = base["independence_by_arm"][a]
        macros[f"N{ARM_NAMES[a]}"] = str(summary["arms"][a])
        macros[f"Gain{ARM_NAMES[a]}"] = num(float(np.mean([per[m]["by_arm"][a]["gain"] for m in models])))  # signed
        macros[f"Excess{ARM_NAMES[a]}"] = num(float(np.mean(ex_a)))
        macros[f"Indep{ARM_NAMES[a]}"] = num(ind)
        macros[f"BelowIndep{ARM_NAMES[a]}"] = str(sum(e < ind for e in ex_a))
        for w in WHO:
            b, name = f"{a}:{w}", ARM_NAMES[a] + WHO_NAMES[w]
            gains = [per[m]["by_block"][b]["gain"] for m in models]
            macros[f"N{name}"] = str(summary["blocks"].get(b, 0))
            macros[f"Gain{name}"] = num(float(np.mean(gains)))  # signed: use in math mode
            macros[f"GainNeg{name}"] = str(sum(g < 0 for g in gains))
            macros[f"Excess{name}"] = num(float(np.mean([per[m]["by_block"][b]["excess_t2"] for m in models])))
            macros[f"Indep{name}"] = num(base["independence_by_block"][b])
            macros[f"TrueP{name}"] = num(base["true_p_by_block"][b])
            macros[f"Move{name}"] = num(float(np.mean([per[m]["by_block"][b]["move"] for m in models])))  # signed
            macros[f"EffMedian{name}"] = num(eff[b]["median"])
            macros[f"EffAbove{name}"] = f"{100 * eff[b]['above_01']:.1f}"
    text = ["% Generated by forecastbench-sim-paper/src/fbsim_paper/assets/freeciv/freeciv_intcond.py; do not edit by hand.",
            f"% Coverage: models answered {summary['cells_per_model'][0]}-{summary['cells_per_model'][1]} of the "
            f"{len(cells)} cells at both turns (see freeciv_intcond_summary.json)."]
    text += [f"\\newcommand{{\\FCIC{k}}}{{{'0.000' if v == '-0.000' else v}}}" for k, v in macros.items()]
    (paper / "data/freeciv_intcond_macros.tex").write_text("\n".join(text) + "\n")

    write_figure(paper, "intcond", scored, upd, "p(Y \\mid \\mathrm{do}\\,X)", models, per, summary,
                 name="freeciv_intcond")
    report("freeciv intcond", models, scored, summary, rho_ci)


def write_outputs(paper, cells, models, per, short, summary):
    """The summary JSON, the per-model scores CSV and the appendix table of excess and gain by arm and civ."""
    (paper / "data/freeciv").mkdir(parents=True, exist_ok=True)
    (paper / "data/freeciv/freeciv_intcond_summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    keys = ("excess_t2", "gain", "move")
    with open(paper / "data/freeciv/freeciv_intcond_scores.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["model", "eci", "n_cells", "excess_t1", "excess_t2", "stay", "gain", "slope", "direction_correct",
                    "azure_cells"] + [f"{b.replace(':', '_')}_{k}" for b in BLOCKS for k in ("n", *keys)])
        for m in models:
            p = per[m]
            w.writerow([m, p["eci"], p["n_cells"], p["excess_t1"], p["excess_t2"], p["stay"], p["gain"], p["slope"],
                        p["direction_correct"], p["azure_cells"]]
                       + [p["by_block"][b][k] for b in BLOCKS for k in ("n", *keys)])

    base, n = summary["baselines"], len(BLOCKS)
    head = " & ".join(f"\\multicolumn{{2}}{{c}}{{{l}}}" for l in ("Gold", "Techs", "Monarchy"))
    rules = "".join(f"\\cmidrule(lr){{{s}-{s + 1}}}" for s in (4, 6, 8, 10, 12, 14))
    lines = ["% Generated by forecastbench-sim-paper/src/fbsim_paper/assets/freeciv/freeciv_intcond.py from "
             "datasets/freeciv-intcond; do not edit by hand.",
             f"% Coverage: models answered {summary['cells_per_model'][0]}-{summary['cells_per_model'][1]} of the "
             f"{len(cells)} cells at both turns.",
             "\\setlength{\\tabcolsep}{2.5pt}", f"\\begin{{tabular}}{{lrr{'r' * n}@{{\\hskip 8pt}}{'r' * n}}}", "\\toprule",
             f"Model & ECI & Cells & \\multicolumn{{{n}}}{{c}}{{Turn-2 excess Brier}} & "
             f"\\multicolumn{{{n}}}{{c}}{{Gain over not updating}} \\\\",
             f"\\cmidrule(lr){{4-{3 + n}}}\\cmidrule(lr){{{4 + n}-{3 + 2 * n}}}",
             f" & & & {head} & {head} \\\\", rules,
             " & & & " + " & ".join(["Ed.", "Oth."] * (2 * len(ARMS))) + " \\\\", "\\midrule"]
    for m in models:
        p = per[m]
        lines.append(" & ".join([short.get(m, m), f"{p['eci']:.1f}", str(p["n_cells"])]
                                + [below(p["by_block"][b]["excess_t2"], base["independence_by_block"][b]) for b in BLOCKS]
                                + [fmt(p["by_block"][b]["gain"]) for b in BLOCKS]) + " \\\\")
    lines.append("\\midrule Independence & & " + str(len(cells)) + " & "
                 + " & ".join(fmt(base["independence_by_block"][b]) for b in BLOCKS) + " &" * n + " \\\\")
    lines.append("Cells & & & " + " & ".join(str(summary["blocks"][b]) for b in BLOCKS) + " &" * n + " \\\\")
    lines += ["\\bottomrule", "\\end{tabular}"]
    (paper / "data/appendix_tables").mkdir(parents=True, exist_ok=True)
    (paper / "data/appendix_tables/freeciv_intcond_blocks.tex").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
