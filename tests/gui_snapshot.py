"""Lists every clickable label in the live GUI. Run directly to refresh the baseline."""
import json, pathlib, tkinter as tk

import customtkinter as ctk
BASELINE = pathlib.Path(__file__).with_name("gui_button_baseline.json")

def live_labels(app):
    app.update_idletasks()
    out, stack = [], [app]
    while stack:
        w = stack.pop()
        stack.extend(w.winfo_children())
        if isinstance(w, (tk.Button, tk.Checkbutton, ctk.CTkButton, ctk.CTkCheckBox)):
            out.append(w.cget("text"))
    return sorted(out)

if __name__ == "__main__":
    import main
    BASELINE.write_text(json.dumps(live_labels(main.App()), ensure_ascii=False, indent=0), encoding="utf-8")
