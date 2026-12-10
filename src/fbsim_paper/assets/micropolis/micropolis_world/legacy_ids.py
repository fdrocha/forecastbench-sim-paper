"""Binary question ids A17-A25, forecastbench-sim's names since the rename, read back as the paper's B1-B9."""

import re

OLD_ID = {f"A{16 + i}": f"B{i}" for i in range(1, 10)}
_NEW_SUFFIX = re.compile(r"_(A1[7-9]|A2[0-5])$")  # question ids end in _<qid>: <scenario>_T<S>_H<h>_<qid>

QID_FIELDS = ("qid", "qid_a", "qid_b")
QUESTION_ID_FIELDS = ("question_id", "question_id_a", "question_id_b", "item")
QID_KEYED_FIELDS = ("counts", "yes_idx")


def qid(q: str) -> str:
    return OLD_ID.get(q, q)


def question_id(s: str) -> str:
    """A question id, or "|"-joined ones (conditional items), with new qids replaced."""
    return "|".join(_NEW_SUFFIX.sub(lambda m: "_" + OLD_ID[m[1]], part) for part in s.split("|"))


def record(r: dict) -> dict:
    """A copy of a stored row (ground truth line, draw cell, result, dataset question or forecast) in the paper's ids."""
    out = dict(r)
    for k in QID_FIELDS:
        if isinstance(out.get(k), str):
            out[k] = qid(out[k])
    for k in QUESTION_ID_FIELDS:
        if isinstance(out.get(k), str):
            out[k] = question_id(out[k])
    for k in QID_KEYED_FIELDS:
        if isinstance(out.get(k), dict):
            out[k] = {qid(q): v for q, v in out[k].items()}
    return out
