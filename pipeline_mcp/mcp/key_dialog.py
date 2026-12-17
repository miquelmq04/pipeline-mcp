import argparse
import re
import sys

from pipeline_mcp.core.environment import anadir_env_a_gitignore, guardar_claves_env

GUARDADA = 0
CANCELADA = 1
ERROR = 2

_RE_NOMBRE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def validar_variable(nombre: str) -> str | None:
    if nombre == "ANTHROPIC_API_KEY":
        return "No se usa ANTHROPIC_API_KEY: para Anthropic usa PIPELINE_ANTHROPIC_KEY."
    if not _RE_NOMBRE.match(nombre):
        return f"Nombre de variable no válido: {nombre}"
    return None


def guardar(repo: str, variable: str, valor: str) -> None:
    anadir_env_a_gitignore(repo)
    escritas = guardar_claves_env(repo, {variable: valor})
    if not escritas:
        raise ValueError("La clave está vacía.")


def pedir_valor(variable: str, repo: str) -> str | None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Clave para el pipeline")
    root.attributes("-topmost", True)

    resultado: dict[str, str | None] = {"valor": None}

    def al_guardar(event=None):
        v = entrada.get().strip()
        if not v:
            aviso.config(text="Escribe la clave o pulsa Cancelar.")
            return
        resultado["valor"] = v
        root.destroy()

    etiqueta = ttk.Label(
        root,
        text=(
            f"Escribe el valor de {variable}.\n"
            f"Se guardará en el archivo .env de:\n{repo}"
        ),
    )
    etiqueta.pack(padx=10, pady=(10, 5))

    entrada = ttk.Entry(root, show="•", width=50)
    entrada.pack(padx=10, pady=5)
    entrada.focus_set()

    aviso = ttk.Label(root, text="")
    aviso.pack(padx=10, pady=5)

    botones = ttk.Frame(root)
    botones.pack(padx=10, pady=(0, 10))

    boton_guardar = ttk.Button(botones, text="Guardar", command=al_guardar)
    boton_guardar.pack(side="left", padx=5)

    boton_cancelar = ttk.Button(botones, text="Cancelar", command=root.destroy)
    boton_cancelar.pack(side="left", padx=5)

    root.bind("<Return>", al_guardar)
    root.bind("<Escape>", lambda _event: root.destroy())
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    root.mainloop()
    return resultado["valor"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--variable", required=True)
    args = parser.parse_args(argv)

    error = validar_variable(args.variable)
    if error is not None:
        print(error, file=sys.stderr)
        return ERROR

    try:
        valor = pedir_valor(args.variable, args.repo)
    except Exception as e:
        print(
            f"No se ha podido abrir la ventana: {type(e).__name__}",
            file=sys.stderr,
        )
        return ERROR

    if valor is None:
        return CANCELADA

    try:
        guardar(args.repo, args.variable, valor)
    except (ValueError, OSError) as e:
        print(f"No se ha guardado la clave: {e}", file=sys.stderr)
        return ERROR

    return GUARDADA


if __name__ == "__main__":
    sys.exit(main())
