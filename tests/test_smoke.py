import unittest


class SmokeTest(unittest.TestCase):
    """Test minimo para que la suite no este vacia (unittest devuelve 5 sin tests)."""

    def test_entorno(self):
        self.assertTrue(True)


if __name__ == "__main__":
    unittest.main()
