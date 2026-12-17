import argparse
import re
import sys

from pipeline_mcp.core.environment import add_env_to_gitignore, save_keys_to_env

SAVED = 0
CANCELLED = 1
ERROR = 2

_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def validate_variable(name: str) -> str | None:
    if name == "ANTHROPIC_API_KEY":
        return "ANTHROPIC_API_KEY is not used: for Anthropic use PIPELINE_ANTHROPIC_KEY."
    if not _NAME_RE.match(name):
        return f"Invalid variable name: {name}"
    return None


def save(repo: str, variable: str, value: str) -> None:
    add_env_to_gitignore(repo)
    written = save_keys_to_env(repo, {variable: value})
    if not written:
        raise ValueError("The key is empty.")


def ask_value(variable: str, repo: str) -> str | None:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Key for the pipeline")
    root.attributes("-topmost", True)

    result: dict[str, str | None] = {"value": None}

    def on_save(event=None):
        v = entry.get().strip()
        if not v:
            warning.config(text="Type the key or press Cancel.")
            return
        result["value"] = v
        root.destroy()

    label = ttk.Label(
        root,
        text=(
            f"Type the value of {variable}.\n"
            f"It will be saved in the .env file of:\n{repo}"
        ),
    )
    label.pack(padx=10, pady=(10, 5))

    entry = ttk.Entry(root, show="•", width=50)
    entry.pack(padx=10, pady=5)
    entry.focus_set()

    warning = ttk.Label(root, text="")
    warning.pack(padx=10, pady=5)

    buttons = ttk.Frame(root)
    buttons.pack(padx=10, pady=(0, 10))

    save_button = ttk.Button(buttons, text="Save", command=on_save)
    save_button.pack(side="left", padx=5)

    cancel_button = ttk.Button(buttons, text="Cancel", command=root.destroy)
    cancel_button.pack(side="left", padx=5)

    root.bind("<Return>", on_save)
    root.bind("<Escape>", lambda _event: root.destroy())
    root.protocol("WM_DELETE_WINDOW", root.destroy)

    root.mainloop()
    return result["value"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--variable", required=True)
    args = parser.parse_args(argv)

    error = validate_variable(args.variable)
    if error is not None:
        print(error, file=sys.stderr)
        return ERROR

    try:
        value = ask_value(args.variable, args.repo)
    except Exception as e:
        print(
            f"Could not open the window: {type(e).__name__}",
            file=sys.stderr,
        )
        return ERROR

    if value is None:
        return CANCELLED

    try:
        save(args.repo, args.variable, value)
    except (ValueError, OSError) as e:
        print(f"The key was not saved: {e}", file=sys.stderr)
        return ERROR

    return SAVED


if __name__ == "__main__":
    sys.exit(main())
