import unittest

from wizard.logica.estado import EstadoAsistente
from wizard.logica.navegacion import Navegador


class TestNavegador(unittest.TestCase):
    def test_total_cero_lanza_value_error(self):
        with self.assertRaises(ValueError):
            Navegador(0)

    def test_empieza_en_el_primer_paso(self):
        navegador = Navegador(3)
        self.assertEqual(navegador.indice, 0)
        self.assertTrue(navegador.es_primero)
        self.assertFalse(navegador.es_ultimo)

    def test_avanzar_hasta_el_ultimo_y_no_pasar(self):
        navegador = Navegador(3)
        self.assertEqual(navegador.avanzar(), 1)
        self.assertEqual(navegador.avanzar(), 2)
        self.assertTrue(navegador.es_ultimo)
        self.assertEqual(navegador.avanzar(), 2)

    def test_retroceder_y_no_pasar_del_primero(self):
        navegador = Navegador(3)
        navegador.avanzar()
        navegador.avanzar()
        self.assertEqual(navegador.retroceder(), 1)
        navegador = Navegador(3)
        self.assertEqual(navegador.retroceder(), 0)

    def test_un_solo_paso_es_primero_y_ultimo(self):
        navegador = Navegador(1)
        self.assertTrue(navegador.es_primero)
        self.assertTrue(navegador.es_ultimo)


class TestEstadoAsistente(unittest.TestCase):
    def test_valores_por_defecto(self):
        estado = EstadoAsistente()
        self.assertEqual(estado.ruta_repo, "")
        self.assertFalse(estado.requisitos_ok)
