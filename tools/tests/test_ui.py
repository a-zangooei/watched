import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from medialookup.ui import UI, Quit  # noqa: E402


def make(answers):
    answers, out = list(answers), []
    ui = UI(input_fn=lambda p="": answers.pop(0), print_fn=out.append)
    ui.out = out
    return ui


class UiTests(unittest.TestCase):
    def test_no_color_codes_in_tests_or_pipes(self):
        ui = make([])
        ui.heading("T")
        self.assertFalse(any("\033" in line for line in ui.out))

    def test_b_goes_back_and_q_quits(self):
        self.assertEqual(make(["b"]).menu("T", [("1", "x"), ("0", "Back")]), "0")
        with self.assertRaises(Quit):
            make(["q"]).menu("T", [("1", "x"), ("0", "Back")])
        self.assertIsNone(make(["b"]).choose("T", ["a", "b"], skip_label="Cancel"))

    def test_table_is_aligned_and_fits(self):
        ui = make([])
        ui.table(["#", "Title"], [["1", "x" * 200], ["2", "short"]])
        self.assertTrue(all(len(line) <= ui.width for line in ui.out))
        self.assertEqual(ui.out[1].index("x"), ui.out[2].index("s"))


if __name__ == "__main__":
    unittest.main()
