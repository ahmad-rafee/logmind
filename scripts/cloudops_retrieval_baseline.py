"""No-training fine-grained baseline: TF-IDF retrieval from the view text to the root-cause menu.

Works for every type including held-out ones (no training). Reports accuracy@1/@3 over the whole menu
and within the gold category (an oracle-category upper bound for lexical retrieval).
Development splits only; labels are read only for scoring.
"""

import argparse
import collections
import json
import math
import re
from pathlib import Path

from logmind.cloudops_split import DEV_STRATA, Assignment, verify_pin
from logmind.cloudops_view import build_view

STOP = set(
    "a an the of to in on is are was be by for and or not with that this it its as at from has have no new into".split()
)


def terms(text):
    words = [w for w in re.findall(r"[a-z][a-z0-9]+", text.lower()) if w not in STOP]
    return words + [f"{a}_{b}" for a, b in zip(words, words[1:], strict=False)]


def tfidf(corpus):
    """Sublinear-TF, smoothed-IDF, L2-normalised sparse vectors (dicts) fitted on `corpus`."""
    df = collections.Counter(t for doc in corpus for t in set(terms(doc)))
    n = len(corpus)
    idf = {t: math.log((1 + n) / (1 + c)) + 1 for t, c in df.items()}

    def vec(text):
        tf = collections.Counter(terms(text))
        v = {t: (1 + math.log(c)) * idf[t] for t, c in tf.items() if t in idf}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {t: x / norm for t, x in v.items()}

    return vec


def cosine(a, b):
    return sum(x * b.get(t, 0.0) for t, x in a.items())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument(
        "--assignment", type=Path, default=Path("data/cloudops/split_assignment.json")
    )
    parser.add_argument("--menu", type=Path, default=Path("data/cloudops/root_cause_menu.json"))
    parser.add_argument("--strata", nargs="+", default=list(DEV_STRATA), choices=list(DEV_STRATA))
    args = parser.parse_args()
    verify_pin(args.repo)
    assignment = Assignment.load(args.assignment)
    menu = json.loads(args.menu.read_bytes())
    names = sorted(menu)
    docs = [t.replace("_", " ") + ". " + menu[t]["description"] for t in names]
    rows = []
    for meta in sorted((args.repo / "benchmark").glob("*/*/*/metadata.json")):
        rel = meta.parent.relative_to(args.repo / "benchmark")
        if rel.parts[0] not in assignment.systems:
            continue
        res = json.loads(meta.read_bytes())["result"]
        if assignment.stratum(str(rel), res["root_cause"], res["fault_object"]) not in args.strata:
            continue
        view = build_view(meta.parent, str(rel))
        rows.append(
            (res["fault_taxonomy"], res["root_cause"], "\n".join(o.text for o in view.observations))
        )
    vec = tfidf([r[2] for r in rows] + docs)
    doc_vecs = [vec(d) for d in docs]
    sims = [[cosine(vec(r[2]), dv) for dv in doc_vecs] for r in rows]
    cat_of = [menu[t]["category"] for t in names]
    stats = collections.defaultdict(lambda: [0, 0, 0, 0])  # n, @1, @3, within-category @1
    for (cat, gold, _), sim in zip(rows, sims, strict=False):
        order = sorted(range(len(sim)), key=lambda i: -sim[i])
        s = stats[cat]
        s[0] += 1
        s[1] += names[order[0]] == gold
        s[2] += gold in [names[i] for i in order[:3]]
        within = [i for i in order if cat_of[i] == cat]
        s[3] += names[within[0]] == gold
    for cat, (n, a1, a3, w) in sorted(stats.items()):
        print(
            f"{cat:24s} n={n:3d} acc@1={a1 / n:.2f} acc@3={a3 / n:.2f} within-category@1={w / n:.2f}"
        )
    n = sum(v[0] for v in stats.values())
    print(
        f"ALL n={n} acc@1={sum(v[1] for v in stats.values()) / n:.3f} acc@3={sum(v[2] for v in stats.values()) / n:.3f} "
        f"within-category@1={sum(v[3] for v in stats.values()) / n:.3f}"
    )


if __name__ == "__main__":
    main()
