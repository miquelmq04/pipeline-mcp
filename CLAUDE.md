# Prueba appDevIA: asistente de escritorio del pipeline

## Qué hace
Aplicación de escritorio (asistente paso a paso) para configurar el pipeline
director + ejecutor (orquestador.py de la skill pipeline-setup) en cualquier
repositorio, sin tocar la terminal. Recorre los mismos pasos que la skill:
1. Elegir la carpeta del repositorio y comprobar Python, git y que sea un repo git.
2. Elegir cómo accede cada IA (suscripción de Claude Code, API u otra orden) y el modelo.
3. Detectar o elegir la orden de tests, el presupuesto y los precios por millón de tokens.
4. Generar pipeline.json (nunca con claves) y, si no existe, un CLAUDE.md de partida.
5. Comprobar que .env está en .gitignore y explicar cómo poner las claves.
6. Ejecutar `orquestrador.py doctor` y enseñar el resultado.
Más adelante: lanzar `run --plan-only` / `execute <id>` y ver el informe.

## Estructura (prevista)
- `wizard/`: código de la aplicación.
  - `app.py`: punto de entrada (`py -m wizard`).
  - `pasos/`: un módulo por paso del asistente (vistas tkinter).
  - `logica/`: lógica sin interfaz (detección de tests, generación de
    pipeline.json, llamadas a git y a orquestrador.py). Aquí va lo que se testea.
- `tests/`: tests con unittest (`test_*.py`, cada carpeta con `__init__.py`).
- `pipeline.json`: configuración del pipeline de este propio repositorio.

## Convenciones
- Python 3.13, solo la biblioteca estándar (tkinter/ttk). No se añaden dependencias sin acordarlo.
- La lógica no importa nada de tkinter: así se puede testear sin abrir ventanas.
- Los procesos externos (git, orquestrador.py) con `subprocess` y lista de argumentos, nunca `shell=True` con texto del usuario.
- Claves de API: la única excepción a no tocarlas es el paso 5, que puede pedirlas en un campo
  enmascarado y escribirlas en el `.env` de la raíz del repositorio, y solo si git ignora `.env`.
  Nunca se muestran (ni las ya guardadas), ni se registran, ni se guardan en el estado, en
  pipeline.json, en ~/.pipeline-wizard.json ni en ningún otro sitio. En el resto de la app solo
  se usa el nombre de la variable.
- Nunca se sugiere la variable ANTHROPIC_API_KEY (para Anthropic se usa PIPELINE_ANTHROPIC_KEY).
- Interfaz, código y comentarios en español.
- Cada funcionalidad nueva lleva sus tests en `tests/`.

## Tests
py -m unittest -q
(En esta máquina `python` apunta a la Microsoft Store: usa siempre `py`.)
