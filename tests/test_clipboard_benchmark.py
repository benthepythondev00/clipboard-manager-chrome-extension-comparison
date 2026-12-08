import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import clipboard_benchmark as cb


class ClipboardBenchmarkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = cb.load_dataset()
        self.products = self.data["products"]

    def test_dataset_contains_all_six_entries(self) -> None:
        ids = {p["id"] for p in self.products}
        expected = {
            "clipboard-history-pro",
            "permanent-clipboard",
            "copy-history-plus",
            "typefire",
            "quicksave",
            "chromeos-builtin",
        }
        self.assertEqual(ids, expected)

    def test_tco_calculations_match_verified_plans(self) -> None:
        rows = {r["id"]: r for r in cb.compute_tco_rows(self.products)}
        self.assertEqual(rows["quicksave"]["y5_usd"], 24.0)
        self.assertEqual(rows["typefire"]["y5_usd"], 18.0)
        self.assertEqual(rows["clipboard-history-pro"]["y5_usd"], 89.0)
        self.assertEqual(rows["copy-history-plus"]["y5_usd"], 89.4)
        self.assertEqual(rows["chromeos-builtin"]["y5_usd"], 0.0)
        self.assertIsNone(rows["permanent-clipboard"]["y5_usd"])

    def test_scenario_winners_are_honest_and_differentiated(self) -> None:
        scenarios = cb.score_scenarios(self.products)
        self.assertEqual(scenarios["minimal_permissions_local_only"][0][0], "QuickSave")
        self.assertEqual(scenarios["unlimited_free_local_history"][0][0], "Permanent Clipboard")
        self.assertEqual(scenarios["cross_device_sync_and_mobile"][0][0], "Copy History +")
        self.assertEqual(scenarios["canned_response_snippet_library"][0][0], "Permanent Clipboard")
        self.assertEqual(scenarios["mac_plus_chrome_all_in_one"][0][0], "TypeFire")
        self.assertEqual(scenarios["chromebook_zero_install"][0][0], "ChromeOS Built-in Clipboard")

    def test_readme_has_disclosure_and_no_em_dashes(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Disclosure: I built and run QuickSave", readme)
        self.assertNotIn("\u2014", readme)
        self.assertNotIn("\u2013", readme)
        for banned in ("delve", "seamless", "leverage", "game-changer", "unlock"):
            self.assertNotIn(banned, readme.lower())


if __name__ == "__main__":
    unittest.main()
