"""Blind, paired headline evaluation. Keep all review exports private."""
import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from statistics import mean

from esg_lens.config import get_scoring_config
from esg_lens.nlp.registry import model_registry

CLASSES = {"topic": list("ESGN"), "tone": ["positive", "negative", "neutral"]}
SKIP = {"topic": "M", "tone": "unclear"}


def sample():
    html = Path("docs/validation/review.html").read_text(encoding="utf8")
    return json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])


def reconcile(rows, first, second, decisions):
    if not first["reviewer"].strip() or not second["reviewer"].strip() or (
        first["reviewer"].strip().casefold() == second["reviewer"].strip().casefold()
    ):
        raise ValueError("Two independent reviewer codes required")
    ids = {r["id"] for r in rows}
    if any(set(r["labels"]) != ids for r in (first, second)):
        raise ValueError("Both exports must cover the full sample")
    missing, gold = [], {}
    for i in sorted(ids):
        a, b = first["labels"][i], second["labels"][i]
        for review in (a, b):
            for field, classes in CLASSES.items():
                if review[field] not in classes + [SKIP[field]]:
                    raise ValueError(i)
        if any(a[k] != b[k] for k in ("topic", "tone", "group")) and i not in decisions:
            missing.append(i)
            continue
        label = decisions.get(i, a)
        if i in decisions and not label.get("reason", "").strip():
            raise ValueError("Missing adjudication reason for " + i)
        for field, classes in CLASSES.items():
            if label[field] not in classes + [SKIP[field]]:
                raise ValueError(i)
        group = " ".join(label["group"].casefold().split()) or i
        gold[i] = dict(label, event=group, held=int(hashlib.sha256(group.encode()).hexdigest(), 16) % 5 == 0)
    if missing:
        raise ValueError("Adjudicate these IDs: " + ", ".join(missing))
    return gold


def metrics(truth, pred, labels):
    if len(truth) != len(pred) or not truth:
        raise ValueError("Empty or mismatched sample")
    matrix = {a: {b: 0 for b in labels} for a in labels}
    for a, b in zip(truth, pred):
        matrix[a][b] += 1
    report = {}
    for a in labels:
        tp = matrix[a][a]
        support = sum(matrix[a].values())
        called = sum(row[a] for row in matrix.values())
        report[a] = {"support": support, "precision": tp / max(1, called),
                         "recall": tp / max(1, support), "f1": 2*tp / max(1, support+called)}
    return {"n": len(truth), "confusion": matrix, "classes": report,
                "accuracy": sum(matrix[a][a] for a in labels) / len(truth),
                "macro_f1": mean(row["f1"] for row in report.values())}


def predict(texts):
    cfg = get_scoring_config()
    pillars = {k.casefold(): v for k, v in cfg.category_to_pillar.items()}
    topics = model_registry.classifier(texts, batch_size=16, truncation=True, top_k=None)
    tones = model_registry.sentiment(texts, batch_size=16, truncation=True, top_k=None)
    for dist, tone in zip(topics, tones, strict=True):
        top = max(dist, key=lambda x: x["score"])
        category = pillars.get(top["label"].casefold(), "N") if top["score"] >= cfg.tau else "N"
        probability = sum(x["score"] for x in dist if pillars.get(x["label"].casefold(), "N") == category)
        best = max(tone, key=lambda x: x["score"])
        yield {"topic": (category, probability), "tone": (best["label"].casefold(), best["score"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("first", "second", "decisions"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    rows = sample()
    gold = reconcile(rows, *(json.loads(p.read_text()) for p in vars(args).values()))
    texts = [r["text"] for r in rows]
    list(predict(texts[:2]))
    start = time.perf_counter()
    outputs = list(predict(texts[:50]))
    report = {"warmed_50_seconds": time.perf_counter() - start}
    outputs.extend(predict(texts[50:]))
    for field, labels in CLASSES.items():
        dev = [g[field] for g in gold.values() if not g["held"] and g[field] in labels]
        majority = Counter(dev).most_common(1)[0][0]
        ids, truth, pred, bins = [], [], [], [[] for _ in range(10)]
        for row, output in zip(rows, outputs, strict=True):
            i = row["id"]
            if gold[i]["held"] and gold[i][field] in labels:
                guess, prob = output[field]
                truth.append(gold[i][field])
                pred.append(guess)
                if guess != truth[-1]:
                    ids.append(i)
                bins[min(9, int(prob*10))].append(int(guess == truth[-1]) - prob)
        report[field] = {"model": metrics(truth, pred, labels),
                             "majority": metrics(truth, [majority]*len(truth), labels),
                             "ece": sum(abs(sum(b)) for b in bins) / len(truth),
                             "excluded_held": sum(g["held"] for g in gold.values()) - len(truth),
                             "error_ids": ids}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
