# cmc_hud — reglas del proyecto

- **Sin internet.** El proyecto no puede depender de nada en línea: ni CDN, ni fuentes web, ni bibliotecas JS/CSS
  remotas, ni APIs externas, ni `pip install` de paquetes nuevos. La página usa solo archivos de `web/` servidos por
  `interfaz.py` en 127.0.0.1 y fuentes del sistema; el Python usa la biblioteca estándar y `cmc_bridge`. La PC de la
  valija puede estar sin conexión.
- No modificar `..\cmc_bridge` (las actualizaciones la reemplazan).
- Se corre con `..\cmc_bridge\.venv\Scripts\python.exe`; pruebas: `python -m unittest discover -s tests`.
- Desarrollar contra el simulador. Claude no corre nada en la valija real: eso lo hace el usuario (la página pide confirmar con un clic).
