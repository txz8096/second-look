import importlib.util
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look"
spec = importlib.util.spec_from_file_location("check_chart_palette", SKILL / "scripts/check_chart_palette.py")
check_chart_palette = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_chart_palette)
TEMPLATE = (SKILL / "report-template.html").read_text()


class ChartPaletteTests(unittest.TestCase):
    def test_template_passes(self):
        self.assertEqual(check_chart_palette.problems(TEMPLATE), [])

    def test_each_kind_of_work_has_its_own_color(self):
        mapping = check_chart_palette.re.search(r"const CHART_CATEGORIES = \{(.*?)\};", TEMPLATE, check_chart_palette.re.S)
        colors = check_chart_palette.re.findall(r':\s*"([\w-]+)"', mapping.group(1))
        self.assertEqual(len(colors), 7)
        self.assertEqual(len(set(colors)), 7)
        self.assertNotIn("pink", colors)  # pink stays the single-series color

    def test_light_theme_gray_is_checked_with_its_own_pairing(self):
        weak = TEMPLATE.replace("--chart-gray: #525252;", "--chart-gray: #a3a3a3;", 1)
        self.assertNotEqual(weak, TEMPLATE)
        self.assertTrue(any("gray (light theme)" in issue for issue in check_chart_palette.problems(weak)))

    def test_undefined_category_color_is_reported(self):
        broken = TEMPLATE.replace('advice: "rose"', 'advice: "teal"', 1)
        self.assertIn("Undefined chart color: teal", check_chart_palette.problems(broken))


if __name__ == "__main__":
    unittest.main()
