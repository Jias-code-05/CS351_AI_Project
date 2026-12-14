"""Source-separated optimizer with learned codecs as measured candidates."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.ensemble import GradientBoostingRegressor, RandomForestClassifier
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, mean_squared_error
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from datasets.manifest import Source
from features import FEATURE_NAMES, extract_features
from omnicompress import pack, unpack
from omnicompress.decoder_store import publish_candidate
from omnicompress.exceptions import CodecError
from omnicompress.learned_audio import AudioModel, _wav_data_region
from omnicompress.learned_text import TextModel
from omnicompress.registry import codec_names

TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".xml"}
STANDARD = ("raw", "gzip", "bzip2", "lzma", "zstd")


@dataclass(frozen=True)
class Case:
    source_id: str
    family_id: str
    sha256: str
    split: str
    features: tuple[float, ...]
    outcomes: dict[str, tuple[int, float, float]]  # archive bytes, encode ms, decode ms

    @property
    def best_codec(self) -> str:
        return min(self.outcomes, key=lambda name: (self.outcomes[name][0], name))


def train_decoders(sources: list[Source], decoder_dir: Path) -> dict[str, dict]:
    train = [source for source in sources if source.split == "codec_train"]
    texts = [Path(item.path).read_bytes() for item in train
             if Path(item.path).suffix.lower() in TEXT_SUFFIXES]
    audio = [Path(item.path).read_bytes() for item in train
             if Path(item.path).suffix.lower() == ".wav"]
    if not texts or not audio:
        raise ValueError("codec training partition needs independent text and WAV sources")
    models = {
        "text_zero": ("text", TextModel.train(texts, "zero")),
        "text_bigram": ("text", TextModel.train(texts, "bigram")),
        "audio_persistence": ("audio", AudioModel.persistence()),
        "audio_trained": ("audio", AudioModel.train(audio, order=4)),
    }
    result = {}
    for label, (kind, model) in models.items():
        codec, path = publish_candidate(decoder_dir, kind, model.serialize())
        result[label] = {"codec": codec, "path": str(path), "sha256": model.sha256,
                         "model_version": "1", "kind": kind}
    return result


def _eligible(data: bytes, learned: dict[str, dict]) -> tuple[str, ...]:
    names = [name for name in STANDARD if name in codec_names()]
    try:
        _wav_data_region(data)
        is_wav = True
    except CodecError:
        is_wav = False
    is_text = False
    try:
        data.decode("utf-8")
        is_text = True
    except UnicodeError:
        pass
    for item in learned.values():
        if item["kind"] == "audio" and is_wav or item["kind"] == "text" and is_text:
            names.append(item["codec"])
    return tuple(names)


def benchmark(sources: list[Source], learned: dict[str, dict], repetitions: int = 2,
              cached: dict[tuple[str, str, str, str], tuple[int, float, float]] | None = None) -> list[Case]:
    if not 1 <= repetitions <= 5:
        raise ValueError("invalid benchmark repetitions")
    cases = []
    cached = cached or {}
    model_hashes = {item["codec"]: item["sha256"] for item in learned.values()}
    for source in sources:
        if source.split == "codec_train":
            continue
        data = Path(source.path).read_bytes()
        if len(data) != source.size or sha256(data).hexdigest() != source.sha256:
            raise ValueError(f"source changed after inventory: {source.source_id}")
        results = {}
        for codec in _eligible(data, learned):
            cache_key = (source.source_id, source.sha256, codec, model_hashes.get(codec, ""))
            if cache_key in cached:
                results[codec] = cached[cache_key]
                continue
            runs = []
            for _ in range(repetitions):
                start = perf_counter_ns()
                archive = pack(data, filename=Path(source.source_id).name,
                               codec=codec, raw_fallback=False)
                encoded = perf_counter_ns()
                restored, info = unpack(archive)
                decoded = perf_counter_ns()
                if restored != data or info.codec != codec:
                    raise RuntimeError("measured codec failed byte-exact archive reconstruction")
                runs.append((len(archive), (encoded - start) / 1e6, (decoded - encoded) / 1e6))
            results[codec] = (runs[0][0], median(x[1] for x in runs),
                              median(x[2] for x in runs))
        cases.append(Case(source.source_id, source.family_id, source.sha256, source.split,
                          extract_features(data), results))
    return cases


def _rule_tokens(features: tuple[float, ...], cluster: int, entropy_cut: float) -> tuple[str, ...]:
    return ("entropy_high" if features[1] >= entropy_cut else "entropy_low", f"cluster_{cluster}")


@dataclass
class IntegratedBundle:
    schema_version: int
    codecs: tuple[str, ...]
    learned: dict[str, dict]
    scaler: StandardScaler
    pca: PCA
    clusters: KMeans
    classifier: RandomForestClassifier
    regressors: dict[str, GradientBoostingRegressor]
    neighbors: NearestNeighbors
    train_cases: list[Case]
    train_pcs: np.ndarray
    entropy_cut: float
    rules: tuple[dict, ...]
    regressor_schema_version: int = 1
    classifier_schema_version: int = 1

    def _base(self, raw: tuple[float, ...], trace: Callable[[str, float, dict], None] | None = None
              ) -> tuple[np.ndarray, int, np.ndarray, np.ndarray]:
        if len(raw) != len(FEATURE_NAMES) or not np.isfinite(raw).all():
            raise ValueError("invalid feature vector")
        start = perf_counter_ns()
        pcs = self.pca.transform(self.scaler.transform(np.asarray([raw], dtype=float)))
        if trace:
            trace("pca_transform", (perf_counter_ns() - start) / 1e6,
                  {"coordinates": [float(value) for value in pcs[0]]})
        start = perf_counter_ns()
        cluster = int(self.clusters.predict(pcs)[0])
        distances = self.clusters.transform(pcs)[0]
        if trace:
            trace("cluster_assignment", (perf_counter_ns() - start) / 1e6,
                  {"cluster": cluster, "distances": [float(value) for value in distances]})
        base = np.hstack((pcs[0], np.eye(self.clusters.n_clusters)[cluster]))
        return pcs, cluster, base, distances

    def _reg_row(self, base: np.ndarray, codec: str, log_size: float) -> np.ndarray:
        onehot = np.zeros(len(self.codecs))
        onehot[self.codecs.index(codec)] = 1
        version = self.__dict__.get("regressor_schema_version")
        if version is None:
            # Bundles saved before this field existed may use either layout.
            width = self.regressors["size"].n_features_in_
            version = 2 if width == len(base) + len(self.codecs) + 1 else 1
        if version >= 2:
            return np.hstack((base, log_size, onehot)).reshape(1, -1)
        return np.hstack((base, onehot)).reshape(1, -1)

    def _classifier_row(self, base: np.ndarray, raw: tuple[float, ...]) -> np.ndarray:
        version = self.__dict__.get("classifier_schema_version")
        if version is None:
            version = 2 if self.classifier.n_features_in_ == len(base) + len(FEATURE_NAMES) else 1
        if version >= 2:
            scaled = self.scaler.transform(np.asarray([raw], dtype=float))[0]
            return np.hstack((base, scaled)).reshape(1, -1)
        return base.reshape(1, -1)

    def predict(self, data: bytes, preference: str = "size", top_k: int = 3,
                *, trace: Callable[[str, float, dict], None] | None = None) -> dict:
        return self.predict_features(extract_features(data), preference, top_k,
                                     eligible=_eligible(data, self.learned), trace=trace)

    def predict_features(self, raw: tuple[float, ...], preference: str = "size", top_k: int = 3,
                         *, eligible: tuple[str, ...] | None = None,
                         trace: Callable[[str, float, dict], None] | None = None) -> dict:
        if preference not in ("size", "speed", "decode_speed", "balanced") or top_k < 1:
            raise ValueError("invalid preference or top_k")
        pcs, cluster, base, distances = self._base(raw, trace)
        eligible = eligible or tuple(name for name in self.codecs if name in STANDARD)
        eligible = tuple(name for name in eligible if name in self.codecs)
        if not eligible:
            raise ValueError("no eligible codecs")
        start = perf_counter_ns()
        _, indices = self.neighbors.kneighbors(pcs, n_neighbors=min(5, len(self.train_cases)))
        nearby = [self.train_cases[int(i)] for i in indices[0]]
        if trace:
            trace("neighbor_lookup", (perf_counter_ns() - start) / 1e6, {"neighbors": len(nearby)})
        start = perf_counter_ns()
        probabilities = dict(zip(self.classifier.classes_,
                                 self.classifier.predict_proba(self._classifier_row(base, raw))[0]))
        if trace:
            trace("classification", (perf_counter_ns() - start) / 1e6,
                  {"probabilities": {str(k): float(v) for k, v in probabilities.items()}})
        predictions = {}
        scores = {}
        start = perf_counter_ns()
        for codec in eligible:
            vector = self._reg_row(base, codec, raw[0])
            size = max(1.0, float(self.regressors["size"].predict(vector)[0]))
            encode = max(0.001, float(self.regressors["encode"].predict(vector)[0]))
            decode = max(0.001, float(self.regressors["decode"].predict(vector)[0]))
            historical = [case.outcomes[codec] for case in nearby if codec in case.outcomes]
            if historical:
                size = 0.7 * size + 0.3 * median(item[0] for item in historical)
                encode = 0.7 * encode + 0.3 * median(item[1] for item in historical)
                decode = 0.7 * decode + 0.3 * median(item[2] for item in historical)
            predictions[codec] = (size, encode, decode)
        if trace:
            trace("regression", (perf_counter_ns() - start) / 1e6,
                  {"predicted_archive_bytes": {k: v[0] for k, v in predictions.items()},
                   "predicted_encode_ms": {k: v[1] for k, v in predictions.items()},
                   "predicted_decode_ms": {k: v[2] for k, v in predictions.items()}})
        minimum = [min(values[i] for values in predictions.values()) for i in range(3)]
        start = perf_counter_ns()
        no_rule_scores = {}
        for codec, (size, encode, decode) in predictions.items():
            ratios = (size / minimum[0], encode / minimum[1], decode / minimum[2])
            objective = {"size": ratios[0], "speed": ratios[1], "decode_speed": ratios[2],
                         "balanced": sum(ratios) / 3}[preference]
            evidence = max((rule["confidence"] * max(1.0, rule["lift"]) for rule in self.rules
                            if rule["consequent"] == codec and rule["antecedent"] in
                            _rule_tokens(raw, cluster, self.entropy_cut)), default=0.0)
            no_rule_scores[codec] = objective - 0.03 * probabilities.get(codec, 0)
            scores[codec] = no_rule_scores[codec] - 0.01 * evidence
        no_rule_winner = min(eligible, key=lambda name: (no_rule_scores[name], name))
        rule_winner = min(eligible, key=lambda name: (scores[name], name))
        rule_affected = no_rule_winner != rule_winner
        if trace:
            matched = [rule for rule in self.rules if rule["antecedent"] in
                       _rule_tokens(raw, cluster, self.entropy_cut)]
            trace("association_rules", (perf_counter_ns() - start) / 1e6,
                  {"matched_rules": matched, "count": len(matched),
                   "affected_top_choice": rule_affected})
        start = perf_counter_ns()
        ranking = sorted(eligible, key=lambda name: (scores[name], name))
        if trace:
            trace("recommendation_ranking", (perf_counter_ns() - start) / 1e6,
                  {"ranked_codecs": ranking[:top_k], "objective": preference,
                   "scores": {name: float(scores[name]) for name in ranking}})
        return {"recommended_codec": ranking[0], "top_codecs": ranking[:top_k],
                "preference": preference, "predicted_archive_bytes": {k: v[0] for k, v in predictions.items()},
                "predicted_encode_ms": {k: v[1] for k, v in predictions.items()},
                "predicted_decode_ms": {k: v[2] for k, v in predictions.items()},
                "classifier_probabilities": {str(k): float(v) for k, v in probabilities.items()},
                "cluster": cluster, "cluster_distances": [float(value) for value in distances],
                "pca_coordinates": [float(x) for x in pcs[0]],
                "ranking_scores": {name: float(scores[name]) for name in ranking},
                "association_rule_effect_on_top_choice": rule_affected,
                "association_rules": [rule for rule in self.rules if rule["antecedent"] in
                                      _rule_tokens(raw, cluster, self.entropy_cut)]}


def fit(cases: list[Case], learned: dict[str, dict]) -> IntegratedBundle:
    train = [case for case in cases if case.split == "optimizer_train"]
    if len(train) < 8:
        raise ValueError("insufficient independent optimizer training sources")
    codecs = tuple(sorted({codec for case in train for codec in case.outcomes}))
    x = np.asarray([case.features for case in train], dtype=float)
    scaler = StandardScaler().fit(x)
    pca = PCA(n_components=min(3, len(train) - 1), random_state=42).fit(scaler.transform(x))
    pcs = pca.transform(scaler.transform(x))
    clusters = KMeans(n_clusters=min(3, len(train)), random_state=42, n_init=10).fit(pcs)
    labels = clusters.labels_
    base = np.hstack((pcs, np.eye(clusters.n_clusters)[labels]))
    classifier = RandomForestClassifier(n_estimators=80, random_state=42,
                                        class_weight="balanced_subsample").fit(
                                            np.hstack((base, scaler.transform(x))),
                                            [case.best_codec for case in train])
    matrix, targets = [], {"size": [], "encode": [], "decode": []}
    for case, vector in zip(train, base):
        for codec, outcome in case.outcomes.items():
            onehot = np.zeros(len(codecs))
            onehot[codecs.index(codec)] = 1
            matrix.append(np.hstack((vector, case.features[0], onehot)))
            for key, value in zip(targets, outcome):
                targets[key].append(value)
    regressors = {key: GradientBoostingRegressor(n_estimators=100, max_depth=2,
                                                 random_state=42).fit(matrix, values)
                  for key, values in targets.items()}
    entropy_cut = float(np.median(x[:, 1]))
    counts = Counter(case.best_codec for case in train)
    antecedents, joints = Counter(), Counter()
    for case, cluster in zip(train, labels):
        for token in _rule_tokens(case.features, int(cluster), entropy_cut):
            antecedents[token] += 1
            joints[token, case.best_codec] += 1
    rules = []
    for (token, codec), count in joints.items():
        support, confidence = count / len(train), count / antecedents[token]
        if support >= 0.1 and confidence >= 0.5:
            rules.append({"antecedent": token, "consequent": codec, "support": support,
                          "confidence": confidence, "lift": confidence / (counts[codec] / len(train))})
    return IntegratedBundle(1, codecs, learned, scaler, pca, clusters, classifier, regressors,
                            NearestNeighbors(n_neighbors=min(5, len(train))).fit(pcs), train, pcs,
                            entropy_cut, tuple(rules), 2, 2)


def evaluate(bundle: IntegratedBundle, cases: list[Case], split: str) -> dict:
    subset = [case for case in cases if case.split == split]
    if not subset:
        raise ValueError(f"no {split} cases")
    truth, classification, regrets = [], [], []
    actual, predicted = {k: [] for k in bundle.regressors}, {k: [] for k in bundle.regressors}
    baseline_values = {k: [] for k in bundle.regressors}
    codec_medians = {codec: tuple(median(case.outcomes[codec][index]
                                   for case in bundle.train_cases if codec in case.outcomes)
                                  for index in range(3)) for codec in bundle.codecs}
    for case in subset:
        decision = bundle.predict_features(case.features, eligible=tuple(case.outcomes))
        choice = decision["recommended_codec"]
        truth.append(case.best_codec)
        classification.append(max(decision["classifier_probabilities"],
                                  key=decision["classifier_probabilities"].get))
        regrets.append(case.outcomes[choice][0] / case.outcomes[case.best_codec][0] - 1)
        for codec, outcome in case.outcomes.items():
            for index, (key, value, field) in enumerate(zip(
                bundle.regressors, outcome,
                ("predicted_archive_bytes", "predicted_encode_ms", "predicted_decode_ms"),
            )):
                actual[key].append(value)
                predicted[key].append(decision[field][codec])
                baseline_values[key].append(codec_medians[codec][index])
    majority = Counter(item.best_codec for item in bundle.train_cases).most_common(1)[0][0]
    metrics = {"sources": len(subset), "classification_accuracy": accuracy_score(truth, classification),
               "classification_macro_f1": f1_score(truth, classification, average="macro", zero_division=0),
               "majority_accuracy": accuracy_score(truth, [majority] * len(truth)),
               "recommendation_mean_size_regret": float(np.mean(regrets)),
               "recommendation_median_size_regret": float(np.median(regrets))}
    for key in bundle.regressors:
        metrics[f"{key}_mae"] = mean_absolute_error(actual[key], predicted[key])
        metrics[f"{key}_rmse"] = mean_squared_error(actual[key], predicted[key]) ** 0.5
        metrics[f"{key}_baseline_mae"] = mean_absolute_error(actual[key], baseline_values[key])
    return {key: float(value) if isinstance(value, (np.floating, float)) else value
            for key, value in metrics.items()}
