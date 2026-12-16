"""E08-E09 fixed recommender baselines using measured eligible codec outcomes."""

import json
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
from statistics import mean, median
from time import perf_counter_ns

import joblib
import numpy as np

from ml.integrated import _rule_tokens
from scripts.run_experiments import _bar_svg, _checked_rows
from scripts.run_model_comparisons import _cases

PREFERENCES = ("size", "speed", "decode_speed", "balanced")
METHODS = ("fixed_zstd", "global_median", "classifier_only", "regression_only",
           "nearest_neighbor", "full_hybrid", "full_without_rules")


def _cost(outcome: tuple, preference: str, minima: tuple) -> float:
    index = {"size": 0, "speed": 1, "decode_speed": 2}.get(preference)
    if index is not None:
        return float(outcome[index])
    return sum(outcome[i] / max(minima[i], 1e-9) for i in range(3)) / 3


def _rank(scores: dict[str, float]) -> list[str]:
    return sorted(scores, key=lambda codec: (scores[codec], codec))


def _baseline_context(bundle, case, global_medians: dict) -> dict:
    pcs, _, base, _ = bundle._base(case.features)
    _, indices = bundle.neighbors.kneighbors(pcs, n_neighbors=min(5, len(bundle.train_cases)))
    neighbors = [bundle.train_cases[int(index)] for index in indices[0]]
    probabilities = dict(zip(bundle.classifier.classes_,
                             bundle.classifier.predict_proba(bundle._classifier_row(
                                 base, case.features))[0]))
    regression, nearby = {}, {}
    for codec in case.outcomes:
        vector = bundle._reg_row(base, codec, case.features[0])
        regression[codec] = tuple(max(1e-3, float(bundle.regressors[target].predict(vector)[0]))
                                  for target in ("size", "encode", "decode"))
        values = [item.outcomes[codec] for item in neighbors if codec in item.outcomes]
        nearby[codec] = tuple(median(value[i] for value in values) for i in range(3)) if values else (
            global_medians[codec])
    return {"probabilities": probabilities, "regression": regression, "nearby": nearby}


def _ranking(bundle, no_rules, case, preference: str, context: dict,
             global_medians: dict) -> tuple[dict[str, list[str]], dict[str, float]]:
    eligible = tuple(case.outcomes)
    def rank_outcomes(outcomes):
        minima = tuple(min(values[i] for values in outcomes.values()) for i in range(3))
        return _rank({codec: _cost(values, preference, minima) for codec, values in outcomes.items()})
    global_values = {codec: global_medians[codec] for codec in eligible}
    global_rank = rank_outcomes(global_values)
    rankings, timings = {}, {}
    def timed(name, action):
        started = perf_counter_ns()
        rankings[name] = action()
        timings[name] = (perf_counter_ns() - started) / 1e6
    timed("fixed_zstd", lambda: (["zstd"] if "zstd" in eligible else [global_rank[0]])
          + [codec for codec in global_rank if codec != (
              "zstd" if "zstd" in eligible else global_rank[0])])
    timed("global_median", lambda: global_rank)
    timed("classifier_only", lambda: sorted(eligible, key=lambda codec: (
        -context["probabilities"].get(codec, 0), codec)))
    timed("regression_only", lambda: rank_outcomes(context["regression"]))
    timed("nearest_neighbor", lambda: rank_outcomes(context["nearby"]))
    timed("full_hybrid", lambda: bundle.predict_features(case.features, preference,
                                                          len(eligible), eligible=eligible)["top_codecs"])
    timed("full_without_rules", lambda: no_rules.predict_features(
        case.features, preference, len(eligible), eligible=eligible)["top_codecs"])
    return rankings, timings


def _metrics(records: list[dict]) -> dict:
    return {"files": len(records),
            "families": len({record["family_id"] for record in records}),
            "ndcg_at_3": mean(record["ndcg_at_3"] for record in records),
            "recall_at_3": mean(record["best_in_top_3"] for record in records),
            "top3_hit_rate": mean(record["best_in_top_3"] for record in records),
            "objective_regret": mean(record["objective_regret"] for record in records),
            "size_regret": mean(record["size_regret"] for record in records),
            "encode_regret": mean(record["encode_regret"] for record in records),
            "decode_regret": mean(record["decode_regret"] for record in records),
            "within_10pct_of_objective_best": mean(record["objective_regret"] <= 0.10
                                                    for record in records),
            "median_ranking_ms": median(record["ranking_ms"] for record in records)}


def run(registry: Path, data_root: Path, output_root: Path) -> Path:
    metadata, rows = _checked_rows(registry, data_root)
    bundle = joblib.load(registry / metadata["artifact"])  # Hash checked above.
    no_rules = replace(bundle, rules=())
    cases = _cases(rows, data_root)
    train = [case for case in cases if case.split == "optimizer_train"]
    global_medians = {codec: tuple(median(case.outcomes[codec][i] for case in train
                                          if codec in case.outcomes) for i in range(3))
                      for codec in bundle.codecs}
    grouped = defaultdict(list)
    raw_rows = []
    rule_coverage = Counter()
    rule_hits = Counter()
    covered_files = set()
    for case in cases:
        if case.split not in ("validation", "test"):
            continue
        _, cluster, _, _ = bundle._base(case.features)
        tokens = _rule_tokens(case.features, cluster, bundle.entropy_cut)
        for index, rule in enumerate(bundle.rules):
            if rule["antecedent"] in tokens:
                covered_files.add(case.source_id)
                rule_coverage[index] += 1
                if rule["consequent"] == case.best_codec:
                    rule_hits[index] += 1
        context = _baseline_context(bundle, case, global_medians)
        actual_minima = tuple(min(outcome[i] for outcome in case.outcomes.values())
                              for i in range(3))
        for preference in PREFERENCES:
            rankings, timings = _ranking(bundle, no_rules, case, preference, context,
                                         global_medians)
            true_cost = {codec: _cost(outcome, preference, actual_minima)
                         for codec, outcome in case.outcomes.items()}
            best = min(true_cost, key=lambda codec: (true_cost[codec], codec))
            gains = {codec: min(true_cost.values()) / max(value, 1e-9)
                     for codec, value in true_cost.items()}
            ideal = sorted(true_cost, key=lambda codec: (true_cost[codec], codec))
            def dcg(ranking, gains):
                return sum(gains[codec] / np.log2(rank + 2)
                           for rank, codec in enumerate(ranking[:3]))
            for method, ranking in rankings.items():
                if set(ranking) != set(case.outcomes) or len(ranking) != len(case.outcomes):
                    raise AssertionError("recommender emitted an ineligible or duplicate codec")
                choice = ranking[0]
                item = {"split": case.split, "source_id": case.source_id,
                        "family_id": case.family_id, "preference": preference, "method": method,
                        "chosen": choice, "best": best,
                        "ndcg_at_3": float(dcg(ranking, gains) / dcg(ideal, gains)),
                        "best_in_top_3": best in ranking[:3],
                        "objective_regret": true_cost[choice] / true_cost[best] - 1,
                        "size_regret": case.outcomes[choice][0] / actual_minima[0] - 1,
                        "encode_regret": case.outcomes[choice][1] / max(actual_minima[1], 1e-9) - 1,
                        "decode_regret": case.outcomes[choice][2] / max(actual_minima[2], 1e-9) - 1,
                        "ranking_ms": timings[method]}
                grouped[(case.split, preference, method)].append(item)
                raw_rows.append(item)
    summary = {split: {preference: {method: _metrics(grouped[(split, preference, method)])
                                    for method in METHODS} for preference in PREFERENCES}
               for split in ("validation", "test")}
    rule_rows = [{**rule, "validation_test_coverage": rule_coverage[index],
                  "held_out_precision": (rule_hits[index] / rule_coverage[index]
                                         if rule_coverage[index] else None)}
                 for index, rule in enumerate(bundle.rules)]
    changed = sum(1 for row in raw_rows if row["method"] == "full_hybrid"
                  and any(other["source_id"] == row["source_id"]
                          and other["preference"] == row["preference"]
                          and other["method"] == "full_without_rules"
                          and other["chosen"] != row["chosen"] for other in raw_rows))
    result = {"model_sha256": metadata["sha256"], "E08": summary,
              "E09": {"rules": rule_rows, "rule_coverage_files": len(covered_files),
                      "full_vs_no_rules_changed_top_choice": changed,
                      "size_validation_full": summary["validation"]["size"]["full_hybrid"],
                      "size_validation_without_rules": summary["validation"]["size"][
                          "full_without_rules"]},
              "definitions": {"ground_truth": "Measured eligible complete-archive outcomes",
                              "objective": "size bytes, encode ms, decode ms or mean ratio to per-file minima",
                              "ndcg_gain": "best objective cost / codec objective cost",
                              "recall_at_3": "single best eligible codec in first 3, equal to top3 hit rate",
                              "tie_break": "codec name ascending",
                              "constraint": "chosen objective cost <= 1.10 times best eligible",
                              "overhead": "local per-method wall time; full hybrid includes its own feature, neighbor and model work while simple baselines use shared precomputed context"},
              "limitations": ["Final test was observed during model development.",
                              "Ranking overhead is not a controlled or directly comparable latency benchmark.",
                              "Rule coverage counts may include more than one rule per file."]}
    output = output_root / metadata["sha256"][:16]
    output.mkdir(parents=True, exist_ok=True)
    path = output / "e08-e09-results.json"
    path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    labels = list(METHODS)
    _bar_svg("E08 validation size objective regret", labels,
             [summary["validation"]["size"][method]["objective_regret"] for method in labels],
             output / "e08-size-regret.svg")
    _bar_svg("E09 validation size regret: rules ablation",
             ["full_hybrid", "full_without_rules"],
             [summary["validation"]["size"][name]["objective_regret"]
              for name in ("full_hybrid", "full_without_rules")],
             output / "e09-rule-ablation.svg")
    return path


if __name__ == "__main__":
    print(run(Path("artifacts/registry"), Path("data/raw"), Path("artifacts/experiments/report")))
