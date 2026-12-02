"""Tiempos de las curvas de sobrecorriente contra valores calculados a mano (TMS/TD = 1, M = 10 salvo indicación).

  python -m unittest discover -s tests      (desde la carpeta cmc_hud)
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import curvas  # noqa: E402

M10 = 10 ** 0.02 - 1       # M^0,02 − 1 con M = 10


class Curvas(unittest.TestCase):
    def igual(self, curva, esperado, m=10.0, tms=1.0):
        self.assertAlmostEqual(curvas.tiempo(curva, m, tms=tms), esperado, places=4, msg=curva)

    def test_iec(self):
        self.igual("IEC_NI", 0.14 / M10)          # 2,971 s
        self.igual("IEC_VI", 13.5 / 9)            # 1,5 s
        self.igual("IEC_EI", 80 / 99)             # 0,808 s
        self.igual("IEC_LTI", 120 / 9)            # 13,33 s
        self.igual("IEC_STI", 0.05 / (10 ** 0.04 - 1))
        self.igual("IEC_NI", 0.1 * 0.14 / (2 ** 0.02 - 1), m=2, tms=0.1)   # 1,003 s, el ejemplo de la interfaz

    def test_ieee_ansi(self):
        self.igual("IEEE_MI", 0.0515 / M10 + 0.114)
        self.igual("IEEE_VI", 19.61 / 99 + 0.491)
        self.igual("IEEE_EI", 28.2 / 99 + 0.1217)
        self.igual("ANSI_NI", 0.0086 / M10 + 0.0185)
        self.igual("ANSI_LTVI", 28.55 / 99 + 0.712)
        self.igual("ANSI_LTEI", 64.07 / 99 + 0.25)
        for c in ("MI", "VI", "EI"):   # ANSI e IEEE coinciden en estas tres
            self.assertEqual(curvas.tiempo(f"ANSI_{c}", 4, tms=2), curvas.tiempo(f"IEEE_{c}", 4, tms=2))

    def test_us_sel(self):
        self.igual("US_U1", 0.0226 + 0.0104 / M10)
        self.igual("US_U2", 0.180 + 5.95 / 99)
        self.igual("US_U3", 0.0963 + 3.88 / 99)
        self.igual("US_U4", 0.02434 + 5.64 / 99)
        self.igual("US_U5", 0.00262 + 0.00342 / M10)

    def test_dt_y_errores(self):
        self.assertEqual(curvas.tiempo("DT", 3, t_def_s=0.25), 0.25)
        with self.assertRaises(ValueError):
            curvas.tiempo("IEC_NI", 1.0)
        with self.assertRaises(ValueError):
            curvas.tiempo("XYZ", 2)

    def test_nombres_y_formulas(self):
        for c in curvas.CURVAS:
            self.assertIn(c, curvas.NOMBRES)
            self.assertIn(curvas.familia(c), curvas.FAMILIAS)
            self.assertTrue(curvas.formula(c).startswith("t ="))
        self.assertEqual(curvas.formula("IEC_VI"), "t = TMS · 13.5 / (M^1 − 1)")

    def test_decrecientes(self):
        """Toda curva inversa da menos tiempo a más corriente."""
        for c in curvas.CURVAS[1:]:
            ts = [curvas.tiempo(c, m) for m in (1.2, 2, 5, 10, 20)]
            self.assertEqual(ts, sorted(ts, reverse=True), c)


if __name__ == "__main__":
    unittest.main()
