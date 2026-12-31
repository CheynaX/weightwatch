"""Stdlib unittest — run: python -m unittest discover -s tests -v"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from weightwatch import core, synthetic, yuma  # noqa: E402


class TestVectors(unittest.TestCase):
    def test_cosine_identical_and_orthogonal(self):
        a = {1: 0.5, 2: 0.5}
        self.assertAlmostEqual(core.cosine(a, dict(a)), 1.0)
        self.assertEqual(core.cosine(a, {3: 1.0}), 0.0)
        self.assertEqual(core.cosine({}, a), 0.0)

    def test_jaccard_topk(self):
        a = {1: 9, 2: 8, 3: 1}
        b = {1: 9, 2: 1, 4: 8}
        self.assertAlmostEqual(core.jaccard_topk(a, b, k=2), 1 / 3)

    def test_entropy(self):
        h, eff = core.entropy({1: 1.0})
        self.assertEqual((h, eff), (0.0, 1.0))
        h, eff = core.entropy({i: 1.0 for i in range(8)})
        self.assertAlmostEqual(h, 3.0)
        self.assertAlmostEqual(eff, 8.0)


class TestConsensus(unittest.TestCase):
    def test_stake_weighted_median(self):
        vecs = {1: {10: 0.2}, 2: {10: 0.8}, 3: {10: 0.9}}
        stakes = {1: 10.0, 2: 1.0, 3: 1.0}  # big validator dominates median
        med = core.stake_weighted_median(vecs, stakes)
        self.assertEqual(med[10], 0.2)

    def test_replication_copier_scores_highest(self):
        vecs = {1: {10: 1.0, 11: 0.1}, 2: {10: 0.9, 11: 0.2},
                3: {10: 0.1, 11: 1.0}}
        stakes = {1: 1.0, 2: 1.0, 3: 1.0}
        med = core.stake_weighted_median(vecs, stakes)
        vecs[4] = dict(med)
        stakes[4] = 1.0
        repl = core.replication_scores(vecs, stakes)
        self.assertGreater(repl[4], 0.99)


class TestClusters(unittest.TestCase):
    def test_exact_duplicates_and_clusters(self):
        vals = [{"uid": 1, "permit": True, "weights": [[5, 100], [6, 50]]},
                {"uid": 2, "permit": True, "weights": [[6, 50], [5, 100]]},
                {"uid": 3, "permit": True, "weights": [[7, 100]]},
                {"uid": 4, "permit": False, "weights": [[5, 100], [6, 50]]}]
        self.assertEqual(core.exact_duplicate_groups(vals), [[1, 2]])
        vecs = {1: {5: 1.0}, 2: {5: 0.9999}, 3: {7: 1.0}}
        self.assertEqual(core.similarity_clusters(vecs), [[1, 2]])

    def test_analyse_subnet_shape(self):
        subnet = {"validators": [
            {"uid": 1, "permit": True, "weights": [[5, 65535]], "hotkey": "a",
             "validator_trust": 65535, "last_update": 90, "alpha_stake": 100},
            {"uid": 2, "permit": True, "weights": [[5, 65535]], "hotkey": "b",
             "validator_trust": 65535, "last_update": 95, "alpha_stake": 50},
            {"uid": 3, "permit": True, "weights": [[6, 65535]], "hotkey": "c",
             "validator_trust": 60000, "last_update": 99, "alpha_stake": 10}]}
        out = core.analyse_subnet(subnet, block=100)
        self.assertEqual(out["permit_effective"], 3)
        self.assertEqual(out["unique_vectors"], 2)
        self.assertTrue(out["stake_weighted"])
        top = out["validators"][0]
        self.assertIn(top["uid"], (1, 2))
        self.assertEqual(top["exact_dup_group_size"], 2)
        self.assertEqual(top["last_update_age_blocks"], 10 if top["uid"] == 1 else 5)


class TestLag(unittest.TestCase):
    def _snap(self, block, rows):
        return {"block": block, "subnets": {"64": {"validators": [
            {"uid": u, "permit": True, "weights": w, "alpha_stake": 100}
            for u, w in rows]}}}

    def test_lag_copier_detected(self):
        # consensus moves miner5 -> miner6; uid3 keeps yesterday's vector
        s1 = self._snap(100, [(1, [[5, 65535]]), (2, [[5, 65535]]), (3, [[5, 65535]])])
        s2 = self._snap(200, [(1, [[6, 65535]]), (2, [[6, 65535]]), (3, [[5, 65535]])])
        lag = core.lag_analysis([s1, s2], 64)
        by_uid = {r["uid"]: r for r in lag["validators"]}
        self.assertGreater(by_uid[3]["mean_lag_advantage"],
                           by_uid[1]["mean_lag_advantage"])


class TestYuma(unittest.TestCase):
    def test_copier_advantage_and_kappa(self):
        vecs = {1: {10: 1.0, 11: 0.2}, 2: {10: 0.8, 11: 0.4},
                3: {10: 0.2, 11: 1.0}, 4: {10: 0.9, 11: 0.1}}
        stakes = {u: 1.0 for u in vecs}
        fresh = yuma.copying_advantage(vecs, stakes, kappa=0.5)
        self.assertGreater(fresh["advantage_ratio"], 1.0)
        stale = yuma.copying_advantage(vecs, stakes, kappa=0.5,
                                       lag_consensus={10: 0.1, 11: 1.0})
        self.assertLess(stale["advantage_ratio"], fresh["advantage_ratio"])


class TestSynthetic(unittest.TestCase):
    def test_detector_separates_copiers(self):
        result = synthetic.evaluate(seeds=range(10))
        best = max(result["thresholds"], key=lambda r: r["f1"])
        self.assertGreaterEqual(best["f1"], 0.7)
        self.assertGreater(result["per_type"]["median_copier"]["mean_evidence_score"],
                           result["per_type"]["honest"]["mean_evidence_score"])


if __name__ == "__main__":
    unittest.main()
