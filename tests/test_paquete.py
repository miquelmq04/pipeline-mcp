import unittest


class PaqueteTest(unittest.TestCase):
    def test_importa_paquetes(self):
        import wizard
        import wizard.logica

        self.assertIsNotNone(wizard.logica)


if __name__ == "__main__":
    unittest.main()
