import unittest
from unittest.mock import patch

from simulation import SCENARIOS, run_simulation


class SimulationTests(unittest.TestCase):
    def test_scenarios_generate_distinct_labeled_results_and_progress(self):
        expected_dns_success = {
            "healthy": True,
            "congested": True,
            "unstable": True,
            "dns": False,
        }
        for scenario, details in SCENARIOS.items():
            with self.subTest(scenario=scenario), patch("simulation.time.sleep"):
                progress = []
                result = run_simulation(
                    100,
                    lambda step_id, state, details=None: progress.append(
                        (step_id, state)
                    ),
                    scenario,
                )

                self.assertEqual(result["mode"], "simulation")
                self.assertEqual(result["scenario"], scenario)
                self.assertEqual(result["scenario_label"], details["label"])
                self.assertEqual(result["planned_speed_mbps"], 100)
                self.assertEqual(
                    result["dns"]["success"], expected_dns_success[scenario]
                )
                self.assertEqual(progress[-1], ("diagnosis", "completed"))
                self.assertTrue(result["diagnostics"])
                if scenario == "healthy":
                    self.assertEqual(result["diagnostics"][0]["severity"], "success")

    def test_unknown_scenario_is_rejected(self):
        with self.assertRaises(ValueError):
            run_simulation(100, lambda *_: None, "unknown")


if __name__ == "__main__":
    unittest.main()
