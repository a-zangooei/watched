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


class SelectorTests(unittest.TestCase):
    def test_multi_select_keys(self):
        from medialookup.ui import Selector
        s = Selector(["a", "b", "c", "d"], multi=True)
        for k in ("toggle", "down", "down", "toggle"):
            self.assertIsNone(s.key(k))
        self.assertEqual(s.key("enter"), "done")
        self.assertEqual(s.result(), [0, 2])
        s.key("all")
        self.assertEqual(s.result(), [0, 1, 2, 3])
        s.key("none")
        self.assertEqual(s.result(), [2])  # nothing ticked: Enter picks the highlighted item
        self.assertEqual(Selector(["a"], True, allow_empty=True).result(), [])

    def test_single_and_scroll(self):
        from medialookup.ui import Selector
        s = Selector(list("abcdefghij"))
        for _ in range(7):
            s.key("down")
        self.assertEqual((s.cursor, s.scroll(4)), (7, 4))
        self.assertEqual(s.key("toggle"), "done")
        self.assertEqual(s.result(), [7])
        self.assertEqual(s.key("quit"), "quit")

    def test_parse_selection(self):
        from medialookup.ui import parse_selection
        self.assertEqual(parse_selection("1,3", 5), [0, 2])
        self.assertEqual(parse_selection("2-4", 5), [1, 2, 3])
        self.assertEqual(parse_selection("all", 3), [0, 1, 2])
        self.assertEqual(parse_selection("3 1 1", 5), [0, 2])
        self.assertIsNone(parse_selection("9", 5))
        self.assertIsNone(parse_selection("x", 5))

    def test_choose_many_prompt(self):
        ui = make(["x", "1,3"])
        self.assertEqual(ui.choose_many("T", ["a", "b", "c"]), [0, 2])
        self.assertTrue(any("Invalid" in line for line in ui.out))
        self.assertIsNone(make(["0"]).choose_many("T", ["a", "b"]))
        self.assertEqual(make(["none"]).choose_many("T", ["a", "b"], allow_empty=True), [])
