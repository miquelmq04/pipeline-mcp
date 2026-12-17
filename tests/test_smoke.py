import unittest


class SmokeTest(unittest.TestCase):
    """Minimal test so the suite is not empty (unittest returns 5 with no tests)."""

    def test_environment(self):
        self.assertTrue(True)


if __name__ == "__main__":
    unittest.main()
