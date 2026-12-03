"""The question templates of the FreeCiv base-rate baselines, shared by make_freeciv_baselines.py and freeciv_intcond.py."""
import numpy as np

PARAMS = ("k", "metric", "gov", "tech", "wonder", "kind", "f")
COLUMN = {"cities_count": "Cities", "population": "Population", "scores": "Score", "territory_size": "Territory",
          "treasury": "Treasury", "techs_known": "Techs"}
RATIO_BIN = 0.5   # width of the log(x / turn-60 value) bins of the threshold questions


def turn60(path):
    """{civ id: {report column: value}} from the report's CURRENT STATE table."""
    lines = open(path).read().splitlines()
    i = lines.index("CURRENT STATE (TURN 60)") + 1
    head = [h.strip() for h in lines[i].split("|")]
    return {r[0]: dict(zip(head, r)) for r in ([c.strip() for c in x.split("|")] for x in lines[i + 2:]) if len(r) == len(head)}


class Reports:
    """The turn-60 state of each world, read once from REPORTS/<world>/turn_060_report.txt."""

    def __init__(self, root):
        self.root, self.state = root, {}

    def __getitem__(self, world):
        if world not in self.state:
            self.state[world] = turn60(self.root / world / "turn_060_report.txt")
        return self.state[world]


def threshold(c, reports):
    """A threshold question's x, as the log-scale bin of its ratio to the turn-60 value; x for military units."""
    if not c["x"] or c["metric"] == "military_units_count":
        return c["x"]
    at60 = float(reports[c["world"]][c["subj"].split()[0]][COLUMN[c["metric"]]])
    return round(float(np.log(int(c["x"]) / at60)) / RATIO_BIN)


def template(c, reports):
    """A binary question's template: family, threshold and parameters, not the civilizations."""
    return (c["family"], threshold(c, reports)) + tuple(c[p] for p in PARAMS)
