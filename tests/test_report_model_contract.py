"""Experiment consumers must accept the approved bundle's feature contract."""

import json
import unittest
from hashlib import sha256
from pathlib import Path

import joblib

from features import extract_features
from ml.integrated import Case
from scripts.run_model_comparisons import _classification, _regression_rows
from scripts.run_recommendation_experiments import _baseline_context


class ReportModelContractTests(unittest.TestCase):
    def test_release_model_supports_classification_regression_and_recommendation_reports(self):
        registry = Path(__file__).resolve().parents[1] / "release" / "registry"
        pointer = json.loads((registry / "current.json").read_text(encoding="utf-8"))
        manifest = json.loads((registry / pointer["manifest"]).read_text(encoding="utf-8"))
        bundle = joblib.load(registry / manifest["artifact"])
        data = b"The exact approved model must support report generation.\n" * 20
        outcomes = {codec: (float(100 + index), float(10 + index), float(20 + index))
                    for index, codec in enumerate(bundle.codecs)}
        case = Case("report-contract.txt", "report-contract", sha256(data).hexdigest(),
                    "validation", extract_features(data), outcomes)

        classification = _classification(bundle.classifier, [case], bundle)
        matrix, targets, codecs, _ = _regression_rows([case], bundle)
        context = _baseline_context(bundle, case, outcomes)

        self.assertEqual(classification["sources"], 1)
        self.assertEqual(len(matrix), len(bundle.codecs))
        self.assertEqual(len(targets["size"]), len(codecs))
        self.assertEqual(set(context["regression"]), set(bundle.codecs))


if __name__ == "__main__":
    unittest.main()
