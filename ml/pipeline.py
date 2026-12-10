"""Train and evaluate the six tabular ML tasks on source-separated benchmarks.

The seventh task, time-series prediction, is implemented in learned_audio.py.
This module does not invent measurements: every target comes from a real codec run.
"""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import accuracy_score, f1_score, mean_absolute_error, mean_squared_error
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler

from datasets.manifest import Source
from features import extract_features
from omnicompress import pack, unpack

CODECS = ("raw", "gzip", "bzip2", "lzma")


@dataclass(frozen=True)
class BenchmarkRow:
    source_id: str
    source_sha256: str
    split: str
    features: tuple[float, ...]
    archive_bytes: tuple[int, ...]
    encode_ms: tuple[float, ...]

    @property
    def best_codec(self) -> str:
        return CODECS[min(range(len(CODECS)), key=lambda i: self.archive_bytes[i])]


def benchmark_sources(sources: list[Source]) -> list[BenchmarkRow]:
    rows = []
    for source in sources:
        if source.split not in ("train", "test"):
            raise ValueError("source has no training split")
        data = Path(source.path).read_bytes()
        if len(data) != source.size:
            raise ValueError("source changed since inventory")
        from hashlib import sha256

        if sha256(data).hexdigest() != source.sha256:
            raise ValueError("source content changed since inventory")
        sizes, times = [], []
        for codec in CODECS:
            start = perf_counter_ns()
            archive = pack(data, filename=Path(source.source_id).name, codec=codec,
                           raw_fallback=False)
            elapsed = (perf_counter_ns() - start) / 1e6
            restored, _ = unpack(archive)
            if restored != data:
                raise RuntimeError("benchmark integrity failure")
            sizes.append(len(archive))
            times.append(elapsed)
        rows.append(BenchmarkRow(source.source_id, source.sha256, source.split,
                                 extract_features(data), tuple(sizes), tuple(times)))
    return rows


def _class_matrix(pcs: np.ndarray, clusters: np.ndarray, cluster_count: int) -> np.ndarray:
    return np.hstack((pcs, np.eye(cluster_count)[clusters]))


def _reg_matrix(base: np.ndarray) -> np.ndarray:
    return np.vstack([np.hstack((base, np.tile(np.eye(len(CODECS))[index],
                                           (len(base), 1)))) for index in range(len(CODECS))])


def _reg_targets(rows: list[BenchmarkRow]) -> np.ndarray:
    return np.asarray([row.archive_bytes[index] for index in range(len(CODECS)) for row in rows],
                      dtype=float)


@dataclass
class DecisionBundle:
    scaler: StandardScaler
    pca: PCA
    clusterer: KMeans
    classifier: RandomForestClassifier
    regressor: RandomForestRegressor
    neighbors: NearestNeighbors
    train_labels: tuple[str, ...]
    train_times: np.ndarray
    entropy_cut: float
    size_cut: float
    rules: tuple[dict, ...]

    def _features(self, raw: tuple[float, ...]) -> tuple[np.ndarray, int, np.ndarray]:
        pcs = self.pca.transform(self.scaler.transform(np.asarray([raw], dtype=float)))
        cluster = int(self.clusterer.predict(pcs)[0])
        row = _class_matrix(pcs, np.asarray([cluster]), self.clusterer.n_clusters)
        return pcs, cluster, row

    def predict(self, data: bytes, preference: str = "size", top_k: int = 3) -> dict:
        return self.predict_features(extract_features(data), preference, top_k)

    def predict_features(self, raw: tuple[float, ...], preference: str = "size", top_k: int = 3) -> dict:
        if len(raw) != 12 or not np.isfinite(np.asarray(raw, dtype=float)).all():
            raise ValueError("invalid feature vector")
        if preference not in ("size", "speed", "balanced") or not 1 <= top_k <= len(CODECS):
            raise ValueError("invalid recommendation preference or top_k")
        pcs, cluster, base = self._features(raw)
        regression = _reg_matrix(base)
        predicted = self.regressor.predict(regression)
        distance, indices = self.neighbors.kneighbors(pcs, n_neighbors=min(3, len(self.train_labels)))
        votes = Counter(self.train_labels[int(i)] for i in indices[0])
        nearest_codec = min(votes, key=lambda codec: (-votes[codec], codec))
        estimated_times = np.mean(self.train_times[indices[0]], axis=0)
        classifier_codec = str(self.classifier.predict(base)[0])
        matching = [rule for rule in self.rules if rule["antecedent"] in _tokens(raw, cluster,
                                                                                    self.entropy_cut,
                                                                                    self.size_cut)]
        size_score = np.maximum(predicted, 1) / max(1.0, float(np.min(np.maximum(predicted, 1))))
        time_score = np.maximum(estimated_times, 0.001) / max(0.001, float(np.min(np.maximum(estimated_times, 0.001))))
        if preference == "size":
            scores = size_score.copy()
        elif preference == "speed":
            scores = time_score.copy()
        else:
            scores = 0.5 * size_score + 0.5 * time_score
        for index, codec in enumerate(CODECS):
            strongest = max((rule["confidence"] * rule["support"] for rule in matching
                             if rule["consequent"] == codec), default=0.0)
            scores[index] -= 0.05 * strongest
            scores[index] -= 0.01 * (codec == classifier_codec)
            scores[index] -= 0.01 * votes[codec] / len(indices[0])
        ranking = sorted(range(len(CODECS)), key=lambda i: (scores[i], CODECS[i]))
        return {
            "recommended_codec": CODECS[ranking[0]],
            "top_codecs": [CODECS[i] for i in ranking[:top_k]],
            "preference": preference,
            "predicted_archive_bytes": {codec: max(0, float(predicted[i])) for i, codec in enumerate(CODECS)},
            "estimated_encode_ms_from_neighbors": {codec: float(estimated_times[i]) for i, codec in enumerate(CODECS)},
            "classifier_codec": classifier_codec,
            "similar_file_codec": nearest_codec,
            "neighbor_distances": [float(value) for value in distance[0]],
            "pca_coordinates": [float(value) for value in pcs[0]],
            "cluster": cluster,
            "association_rules": matching,
        }


def _tokens(raw: tuple[float, ...], cluster: int, entropy_cut: float, size_cut: float) -> tuple[str, ...]:
    return ("entropy_high" if raw[1] >= entropy_cut else "entropy_low",
            "size_high" if raw[0] >= size_cut else "size_low", f"cluster_{cluster}")


def _mine_rules(rows: list[BenchmarkRow], clusters: np.ndarray,
                entropy_cut: float, size_cut: float) -> tuple[dict, ...]:
    antecedents = Counter()
    joints = Counter()
    for row, cluster in zip(rows, clusters):
        for token in _tokens(row.features, int(cluster), entropy_cut, size_cut):
            antecedents[token] += 1
            joints[(token, row.best_codec)] += 1
    rules = []
    for (token, codec), count in joints.items():
        support = count / len(rows)
        confidence = count / antecedents[token]
        if support >= 0.1 and confidence >= 0.5:
            rules.append({"antecedent": token, "consequent": codec,
                          "support": support, "confidence": confidence})
    return tuple(sorted(rules, key=lambda item: (-item["confidence"], -item["support"],
                                                item["antecedent"], item["consequent"])))


def train_and_evaluate(rows: list[BenchmarkRow]) -> tuple[DecisionBundle, dict]:
    train = [row for row in rows if row.split == "train"]
    test = [row for row in rows if row.split == "test"]
    if len(train) < 4 or len(test) < 1:
        raise ValueError("need at least four training and one test source")
    if {row.source_sha256 for row in train} & {row.source_sha256 for row in test}:
        raise ValueError("content leakage across splits")
    x_train = np.asarray([row.features for row in train], dtype=float)
    x_test = np.asarray([row.features for row in test], dtype=float)
    if not np.isfinite(x_train).all() or not np.isfinite(x_test).all():
        raise ValueError("nonfinite features")
    scaler = StandardScaler().fit(x_train)
    scaled_train = scaler.transform(x_train)
    pca = PCA(n_components=min(3, len(train) - 1, x_train.shape[1]), random_state=42).fit(scaled_train)
    pc_train = pca.transform(scaled_train)
    pc_test = pca.transform(scaler.transform(x_test))
    clusterer = KMeans(n_clusters=min(3, len(train)), random_state=42, n_init=10).fit(pc_train)
    train_clusters = clusterer.predict(pc_train)
    test_clusters = clusterer.predict(pc_test)
    base_train = _class_matrix(pc_train, train_clusters, clusterer.n_clusters)
    base_test = _class_matrix(pc_test, test_clusters, clusterer.n_clusters)
    labels = [row.best_codec for row in train]
    truth = [row.best_codec for row in test]
    classifier = RandomForestClassifier(n_estimators=40, max_depth=5, random_state=42).fit(base_train, labels)
    classification_baseline = DummyClassifier(strategy="most_frequent").fit(base_train, labels)
    reg_train = _reg_matrix(base_train)
    reg_test = _reg_matrix(base_test)
    target_train = _reg_targets(train)
    target_test = _reg_targets(test)
    regressor = RandomForestRegressor(n_estimators=40, max_depth=6, random_state=42).fit(reg_train, target_train)
    regression_baseline = DummyRegressor(strategy="mean").fit(reg_train, target_train)
    neighbors = NearestNeighbors(n_neighbors=min(3, len(train))).fit(pc_train)
    entropy_cut = float(np.median(x_train[:, 1]))
    size_cut = float(np.median(x_train[:, 0]))
    rules = _mine_rules(train, train_clusters, entropy_cut, size_cut)
    bundle = DecisionBundle(scaler, pca, clusterer, classifier, regressor, neighbors,
                            tuple(labels), np.asarray([row.encode_ms for row in train]),
                            entropy_cut, size_cut, rules)
    class_predictions = classifier.predict(base_test)
    reg_predictions = regressor.predict(reg_test)
    neighbor_indices = neighbors.kneighbors(pc_test, n_neighbors=1, return_distance=False)[:, 0]
    neighbor_recommendations = [labels[int(index)] for index in neighbor_indices]
    regret = []
    online_regret = []
    for row, codec in zip(test, neighbor_recommendations):
        choice = row.archive_bytes[CODECS.index(codec)]
        regret.append(choice / min(row.archive_bytes) - 1)
        served_codec = bundle.predict_features(row.features)["recommended_codec"]
        served_choice = row.archive_bytes[CODECS.index(served_codec)]
        online_regret.append(served_choice / min(row.archive_bytes) - 1)
    metrics = {
        "train_sources": len(train), "test_sources": len(test),
        "classification_accuracy": float(accuracy_score(truth, class_predictions)),
        "classification_macro_f1": float(f1_score(truth, class_predictions, average="macro", zero_division=0)),
        "classification_baseline_accuracy": float(accuracy_score(truth, classification_baseline.predict(base_test))),
        "regression_mae_bytes": float(mean_absolute_error(target_test, reg_predictions)),
        "regression_rmse_bytes": float(mean_squared_error(target_test, reg_predictions) ** 0.5),
        "regression_baseline_mae_bytes": float(mean_absolute_error(target_test, regression_baseline.predict(reg_test))),
        "pca_explained_variance_ratio": [float(x) for x in pca.explained_variance_ratio_],
        "cluster_counts_train": {str(i): int(sum(train_clusters == i)) for i in range(clusterer.n_clusters)},
        "nearest_neighbor_mean_regret": float(np.mean(regret)),
        "online_recommendation_mean_regret": float(np.mean(online_regret)),
        "association_rule_count": len(rules),
    }
    return bundle, metrics
