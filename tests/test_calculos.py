"""Cálculos de las pruebas que no necesitan la valija: fasores de distancia, diferencial y V/f."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import motor  # noqa: E402
from pruebas import diferencial, distancia, vf  # noqa: E402


def c(f: dict, canal: str) -> complex:
    mod, ang, _ = f[canal]
    return motor.rect(mod, ang)


class Distancia(unittest.TestCase):
    A = {"v_nom": 63.5, "i_ensayo": 2.0, "k0_mod": 0.8, "k0_ang": -10.0}

    def aparente(self, lazo: str, f: dict) -> complex:
        k0 = motor.rect(self.A["k0_mod"], self.A["k0_ang"])
        if lazo.endswith("N"):
            n = lazo[1]
            return c(f, f"v{n}") / (c(f, f"i{n}") * (1 + k0))   # 3I0 = I de la fase fallada
        if lazo == "L123":
            return c(f, "v1") / c(f, "i1")
        x, y = lazo[1], lazo[3]
        return (c(f, f"v{x}") - c(f, f"v{y}")) / (c(f, f"i{x}") - c(f, f"i{y}"))

    def test_impedancia_aparente_igual_a_la_de_falla(self):
        for lazo in distancia.LAZOS:
            for z in (motor.rect(3.8, 75), motor.rect(6.3, 60), complex(2.0, 1.0), motor.rect(1.0, -15)):
                with self.subTest(lazo=lazo, z=z):
                    f, _ = distancia.fasores_falla(lazo, z, self.A)
                    za = self.aparente(lazo, f)
                    self.assertAlmostEqual(abs(za - z) / abs(z), 0, delta=2e-3)

    def test_tension_de_falla_no_supera_la_nominal(self):
        for lazo in distancia.LAZOS:
            f, i = distancia.fasores_falla(lazo, motor.rect(60, 80), self.A)
            self.assertLess(i, self.A["i_ensayo"])
            for n in (1, 2, 3):
                self.assertLessEqual(f[f"v{n}"][0], self.A["v_nom"] * 1.0001)

    def test_fases_sanas_quedan_en_nominal_en_falla_monofasica(self):
        f, _ = distancia.fasores_falla("L2N", motor.rect(2, 70), self.A)
        self.assertAlmostEqual(f["v1"][0], 63.5, places=3)
        self.assertAlmostEqual(f["v3"][0], 63.5, places=3)
        self.assertEqual(f["i1"][0], 0)
        self.assertEqual(f["i3"][0], 0)


class Diferencial(unittest.TestCase):
    A = dict(diferencial.DEFECTOS)

    def test_caracteristica_por_tramos(self):
        self.assertAlmostEqual(diferencial.caracteristica(self.A, 0.3), 0.2)
        self.assertAlmostEqual(diferencial.caracteristica(self.A, 1.0), 0.2 + 0.25 * 0.5)
        self.assertAlmostEqual(diferencial.caracteristica(self.A, 3.0), 0.2 + 0.25 * 1.5 + 0.5 * 1.0)

    def test_lados_dan_el_frenado_y_la_diferencial_pedidos(self):
        for freno in diferencial.FRENOS:
            a = dict(self.A, freno=freno)
            i1, i2 = diferencial.lados(freno, 1.5, 0.6)
            self.assertAlmostEqual(abs(i1 - i2), 0.6)
            self.assertAlmostEqual(diferencial._freno(a, i1, i2), 1.5)

    def test_pasante_compensada_suma_cero_para_todo_indice(self):
        for indice in range(12):
            a = dict(self.A, indice=indice, in1_A=1.0, in2_A=2.5)
            f = diferencial.fasores(a, 1.0, 1.0)
            for k in (1, 2, 3):
                with self.subTest(indice=indice, fase=k):
                    lado1 = c(f, f"i{k}") / a["in1_A"]
                    lado2 = c(f, f"i{k + 3}") / a["in2_A"] * motor.rect(1, 30 * indice)   # deshace el desfase del grupo
                    self.assertAlmostEqual(abs(lado1 + lado2), 0, places=3)

    def test_armonico_se_agrega_a_cada_canal(self):
        f = diferencial.fasores(self.A, 1.0, 0.0, arm2=0.2)
        self.assertEqual(f["i1"]["harmonics"], [[2, 0.2, 0]])


class VF(unittest.TestCase):
    TABLA = [{"vf_pu": 1.1, "t_s": 10.0}, {"vf_pu": 1.2, "t_s": 2.0}, {"vf_pu": 1.3, "t_s": 0.5}]

    def test_bajo_arranque_no_dispara(self):
        self.assertIsNone(vf.t_esperado(self.TABLA, "curva", 1.05))

    def test_interpolacion_logaritmica(self):
        self.assertAlmostEqual(vf.t_esperado(self.TABLA, "curva", 1.2), 2.0)
        self.assertAlmostEqual(vf.t_esperado(self.TABLA, "curva", 1.15), (10.0 * 2.0) ** 0.5)
        self.assertAlmostEqual(vf.t_esperado(self.TABLA, "curva", 1.5), 0.5)

    def test_etapas_opera_la_mas_rapida(self):
        self.assertAlmostEqual(vf.t_esperado(self.TABLA, "etapas", 1.15), 10.0)
        self.assertAlmostEqual(vf.t_esperado(self.TABLA, "etapas", 1.25), 2.0)


if __name__ == "__main__":
    unittest.main()
