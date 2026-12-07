import unittest

from picgen.prompt_skills import Skill, compose

SKILL = Skill(
    id="realistic",
    name="Realistic",
    suffix="photorealistic, natural lighting",
    negative="cartoon, painting",
)


class ComposeTests(unittest.TestCase):
    def test_skill_off_returns_exact_prompt(self):
        prompt, negative = compose(
            "a red fox", "blurry", SKILL, apply_skill=False
        )
        self.assertEqual(prompt, "a red fox")
        self.assertEqual(negative, "blurry")

    def test_skill_on_appends_suffix_and_negative(self):
        prompt, negative = compose(
            "a red fox", "blurry", SKILL, apply_skill=True
        )
        self.assertIn("a red fox", prompt)
        self.assertIn("photorealistic", prompt)
        self.assertIn("blurry", negative)
        self.assertIn("cartoon", negative)

    def test_none_skill_is_a_noop(self):
        prompt, negative = compose(
            "a red fox", "blurry", None, apply_skill=True
        )
        self.assertEqual(prompt, "a red fox")
        self.assertEqual(negative, "blurry")

    def test_suffix_is_not_duplicated(self):
        prompt, _ = compose(
            "photorealistic, natural lighting, a fox",
            "",
            SKILL,
            apply_skill=True,
        )
        self.assertEqual(prompt.lower().count("photorealistic"), 1)


if __name__ == "__main__":
    unittest.main()
