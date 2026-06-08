import json
import tempfile
import unittest
from pathlib import Path

from repo_risk_heatmap.config import Config, DEFAULT_WEIGHTS, config_from_mapping, load_config


class ConfigTests(unittest.TestCase):
    def test_default_weights_include_all_dimensions(self):
        config = Config()
        self.assertEqual(set(config.weights), set(DEFAULT_WEIGHTS))

    def test_normalized_weights_sum_to_100(self):
        config = Config()
        self.assertAlmostEqual(sum(config.normalized_weights().values()), 100.0)

    def test_normalized_weights_respect_override(self):
        config = config_from_mapping({"weights": {"hygiene": 50}})
        weights = config.normalized_weights()
        self.assertGreater(weights["hygiene"], weights["coverage"])

    def test_load_config_from_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"stale_days": 30}), encoding="utf-8")
            config = load_config(str(path))
        self.assertEqual(config.stale_days, 30)

    def test_load_config_merges_nested_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"weights": {"ci": 1}}), encoding="utf-8")
            config = load_config(str(path), overrides={"weights": {"ci": 30}})
        self.assertEqual(config.weights["ci"], 30)

    def test_unknown_weight_is_rejected(self):
        with self.assertRaises(ValueError):
            config_from_mapping({"weights": {"unknown": 1}})

    def test_negative_weight_is_rejected(self):
        with self.assertRaises(ValueError):
            config_from_mapping({"weights": {"ci": -1}})

    def test_invalid_ignore_is_rejected(self):
        with self.assertRaises(ValueError):
            config_from_mapping({"ignore": "node_modules/**"})

    def test_fail_above_must_be_score(self):
        with self.assertRaises(ValueError):
            config_from_mapping({"fail_above": 101})

    def test_to_dict_contains_runtime_options(self):
        data = Config().to_dict()
        self.assertIn("max_files", data)
        self.assertIn("weights", data)


if __name__ == "__main__":
    unittest.main()
