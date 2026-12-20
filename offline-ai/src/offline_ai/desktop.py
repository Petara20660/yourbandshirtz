from __future__ import annotations

import os
import queue
import sys
import threading
from pathlib import Path
from typing import Any, Callable

from .desktop_controller import DesktopController, DesktopError
from .organizer import CONFIRMATION, LogRecord, format_action
from .paths import expand_path

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
except ImportError:
    tk = None
    filedialog = None
    messagebox = None
    ttk = None


class DesktopApp:
    def __init__(self, root: Any, controller: DesktopController) -> None:
        if tk is None or ttk is None:
            raise DesktopError("Tkinter puuttuu. Asenna Python, jossa on macOS Tk -tuki.")
        self.root = root
        self.controller = controller
        self.events: queue.Queue[tuple[str, Any, Callable[[Any], None] | None]] = queue.Queue()
        self.busy = False
        self.cancel_requested = False
        self.current_plan: Path | None = None
        self.rollback_records: tuple[LogRecord, ...] = ()
        self.status = tk.StringVar(value="Valmis")
        root.title("Offline AI")
        root.geometry("900x700")
        root.minsize(720, 540)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        root.after(100, self._poll_events)

    def _build(self) -> None:
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x", pady=(0, 10))
        ttk.Label(header, text="Offline AI – paikallinen avustaja", font=("TkDefaultFont", 15, "bold")).pack(side="left")
        ttk.Label(header, textvariable=self.status).pack(side="left", padx=15)
        self.cancel_button = ttk.Button(header, text="Peruuta", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="right")
        self.notebook = ttk.Notebook(main)
        self.notebook.pack(fill="both", expand=True)
        self._build_chat()
        self._build_rag()
        self._build_transcribe()
        self._build_image()
        self._build_organizer()

    def _tab(self, title: str) -> Any:
        frame = ttk.Frame(self.notebook, padding=12)
        self.notebook.add(frame, text=title)
        return frame

    def _row(self, parent: Any, label: str, variable: Any, button: str | None = None, command: Callable[[], None] | None = None) -> Any:
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text=label, width=14).pack(side="left")
        ttk.Entry(row, textvariable=variable).pack(side="left", fill="x", expand=True)
        if button and command:
            ttk.Button(row, text=button, command=command).pack(side="left", padx=(6, 0))
        return row

    def _text(self, parent: Any, height: int, *, expand: bool = False, disabled: bool = False) -> Any:
        frame = ttk.Frame(parent)
        frame.pack(fill="both" if expand else "x", expand=expand, pady=5)
        widget = tk.Text(frame, height=height, wrap="word", undo=True)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=scrollbar.set)
        widget.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        if disabled:
            widget.configure(state="disabled")
        return widget

    @staticmethod
    def _set_text(widget: Any, text: str) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _choose_directory(self, variable: Any) -> None:
        selected = filedialog.askdirectory(parent=self.root, initialdir=str(Path.home()))
        if selected:
            variable.set(selected)

    def _choose_file(self, variable: Any, *, save: bool = False) -> None:
        if save:
            selected = filedialog.asksaveasfilename(parent=self.root, initialdir=str(Path.home()))
        else:
            selected = filedialog.askopenfilename(parent=self.root, initialdir=str(Path.home()))
        if selected:
            variable.set(selected)

    def _build_chat(self) -> None:
        frame = self._tab("Teksti ja koodi")
        self.chat_mode = tk.StringVar(value="Teksti")
        row = ttk.Frame(frame)
        row.pack(fill="x", pady=3)
        ttk.Label(row, text="Tila", width=14).pack(side="left")
        ttk.Combobox(row, textvariable=self.chat_mode, values=("Teksti", "Koodi"), state="readonly").pack(side="left")
        ttk.Label(frame, text="Kirjoita pyyntö:").pack(anchor="w")
        self.chat_prompt = self._text(frame, 7)
        ttk.Button(frame, text="Lähetä", command=self.start_chat).pack(anchor="w", pady=5)
        ttk.Label(frame, text="Vastaus:").pack(anchor="w")
        self.chat_output = self._text(frame, 20, expand=True, disabled=True)

    def _build_rag(self) -> None:
        frame = self._tab("Dokumentit / RAG")
        self.rag_source = tk.StringVar()
        self.rag_database = tk.StringVar(value=str(expand_path("~/.offline-ai/rag.db")))
        self.rag_question = tk.StringVar()
        self._row(frame, "Kansio", self.rag_source, "Valitse…", lambda: self._choose_directory(self.rag_source))
        self._row(frame, "Tietokanta", self.rag_database, "Valitse…", lambda: self._choose_file(self.rag_database, save=True))
        self._row(frame, "Kysymys", self.rag_question)
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=5)
        ttk.Button(buttons, text="Indeksoi kansio", command=self.start_rag_index).pack(side="left")
        ttk.Button(buttons, text="Kysy", command=self.start_rag_ask).pack(side="left", padx=6)
        self.rag_output = self._text(frame, 22, expand=True, disabled=True)

    def _build_transcribe(self) -> None:
        frame = self._tab("Litterointi")
        self.transcribe_input = tk.StringVar()
        self.transcribe_output = tk.StringVar()
        self.transcribe_language = tk.StringVar(value="fi")
        self._row(frame, "Äänitiedosto", self.transcribe_input, "Valitse…", lambda: self._choose_file(self.transcribe_input))
        self._row(frame, "Tekstitiedosto", self.transcribe_output, "Valitse…", lambda: self._choose_file(self.transcribe_output, save=True))
        self._row(frame, "Kieli", self.transcribe_language)
        ttk.Button(frame, text="Litteroi", command=self.start_transcribe).pack(anchor="w", pady=6)
        self.transcribe_result = self._text(frame, 20, expand=True, disabled=True)

    def _build_image(self) -> None:
        frame = self._tab("Kuva (kokeellinen)")
        ttk.Label(frame, text="Kuvagenerointi on hidas ja sitä ei ole varmistettu Mid 2012 -Macilla.").pack(anchor="w", pady=(0, 8))
        self.image_output = tk.StringVar()
        self._row(frame, "PNG-tiedosto", self.image_output, "Valitse…", lambda: self._choose_file(self.image_output, save=True))
        ttk.Label(frame, text="Kuvakehote:").pack(anchor="w")
        self.image_prompt = self._text(frame, 7)
        ttk.Button(frame, text="Luo 256×256-kuva", command=self.start_image).pack(anchor="w", pady=6)
        self.image_result = self._text(frame, 16, expand=True, disabled=True)

    def _build_organizer(self) -> None:
        frame = self._tab("Tiedostojen järjestely")
        self.organize_source = tk.StringVar()
        self.organize_destination = tk.StringVar()
        self.organize_recursive = tk.BooleanVar(value=False)
        self.organize_confirmation = tk.StringVar()
        self.operation_id = tk.StringVar()
        self._row(frame, "Lähde", self.organize_source, "Valitse…", lambda: self._choose_directory(self.organize_source))
        self._row(frame, "Kohde", self.organize_destination, "Valitse…", lambda: self._choose_directory(self.organize_destination))
        ttk.Checkbutton(frame, text="Käsittele myös alikansiot", variable=self.organize_recursive).pack(anchor="w", pady=3)
        ttk.Button(frame, text="Laadi siirtosuunnitelma", command=self.start_organize_plan).pack(anchor="w", pady=5)
        self.organize_output = self._text(frame, 13, expand=True, disabled=True)
        confirm = ttk.Frame(frame)
        confirm.pack(fill="x", pady=5)
        ttk.Label(confirm, text="Vahvistus").pack(side="left")
        ttk.Entry(confirm, textvariable=self.organize_confirmation, width=18).pack(side="left", padx=6)
        ttk.Label(confirm, text=f"Kirjoita {CONFIRMATION} ennen toteutusta tai palautusta.").pack(side="left")
        self.apply_button = ttk.Button(confirm, text="Toteuta suunnitelma", command=self.apply_organize_plan, state="disabled")
        self.apply_button.pack(side="right")
        rollback = ttk.Frame(frame)
        rollback.pack(fill="x", pady=5)
        ttk.Label(rollback, text="Operaatiotunniste").pack(side="left")
        ttk.Entry(rollback, textvariable=self.operation_id, width=28).pack(side="left", padx=6)
        ttk.Button(rollback, text="Esikatsele palautus", command=self.preview_rollback).pack(side="left")
        self.rollback_button = ttk.Button(rollback, text="Palauta", command=self.rollback, state="disabled")
        self.rollback_button.pack(side="right")

    def start_chat(self) -> None:
        prompt = self.chat_prompt.get("1.0", "end").strip()
        if not prompt:
            messagebox.showwarning("Offline AI", "Kirjoita ensin pyyntö.", parent=self.root)
            return
        command = "chat" if self.chat_mode.get() == "Teksti" else "code"
        self.run_async(
            lambda: self.controller.run([command, "--prompt", prompt]),
            lambda output: self._set_text(self.chat_output, output),
            "Generoidaan vastausta…",
        )

    def start_rag_index(self) -> None:
        source = self.rag_source.get().strip()
        database = self.rag_database.get().strip()
        if not source or not database:
            messagebox.showwarning("Offline AI", "Valitse lähdekansio ja tietokanta.", parent=self.root)
            return
        self.run_async(
            lambda: self.controller.run(["rag", "index", "--source", source, "--database", database]),
            lambda output: self._set_text(self.rag_output, output),
            "Indeksoidaan dokumentteja…",
        )

    def start_rag_ask(self) -> None:
        database = self.rag_database.get().strip()
        question = self.rag_question.get().strip()
        if not database or not question:
            messagebox.showwarning("Offline AI", "Valitse tietokanta ja kirjoita kysymys.", parent=self.root)
            return
        self.run_async(
            lambda: self.controller.run(["rag", "ask", "--database", database, "--question", question]),
            lambda output: self._set_text(self.rag_output, output),
            "Haetaan lähteitä ja generoidaan vastausta…",
        )

    def start_transcribe(self) -> None:
        source = self.transcribe_input.get().strip()
        destination = self.transcribe_output.get().strip()
        language = self.transcribe_language.get().strip() or "fi"
        if not source or not destination:
            messagebox.showwarning("Offline AI", "Valitse ääni- ja tekstitiedosto.", parent=self.root)
            return
        self.run_async(
            lambda: self.controller.run([
                "transcribe", "--input", source, "--output", destination, "--language", language,
            ]),
            lambda output: self._set_text(self.transcribe_result, output),
            "Litteroidaan ääntä paikallisesti…",
        )

    def start_image(self) -> None:
        prompt = self.image_prompt.get("1.0", "end").strip()
        destination = self.image_output.get().strip()
        if not prompt or not destination:
            messagebox.showwarning("Offline AI", "Kirjoita kuvakehote ja valitse PNG-tiedosto.", parent=self.root)
            return
        self.run_async(
            lambda: self.controller.run(["image", "--prompt", prompt, "--output", destination]),
            lambda output: self._set_text(self.image_result, output),
            "Generoidaan kuvaa CPU:lla. Tämä voi kestää hyvin kauan…",
        )

    def start_organize_plan(self) -> None:
        source = self.organize_source.get().strip()
        destination = self.organize_destination.get().strip()
        if not source or not destination:
            messagebox.showwarning("Offline AI", "Valitse lähde- ja kohdekansio.", parent=self.root)
            return
        plan_path = self.controller.new_plan_path()
        arguments = [
            "organize", "plan", "--source", source, "--destination", destination,
            "--output", str(plan_path),
        ]
        if self.organize_recursive.get():
            arguments.append("--recursive")

        def completed(output: str) -> None:
            self.current_plan = plan_path
            self.rollback_records = ()
            self.rollback_button.configure(state="disabled")
            self._set_text(self.organize_output, output)
            self.apply_button.configure(state="normal")

        self.run_async(lambda: self.controller.run(arguments), completed, "Laaditaan siirtosuunnitelmaa…")

    def apply_organize_plan(self) -> None:
        if self.current_plan is None:
            return
        plan_path = self.current_plan
        confirmation = self.organize_confirmation.get()

        def completed(output: str) -> None:
            self.current_plan = None
            self.apply_button.configure(state="disabled")
            self.organize_confirmation.set("")
            self._set_text(self.organize_output, output)

        self.run_async(
            lambda: self.controller.apply_plan(plan_path, confirmation),
            completed,
            "Toteutetaan vahvistettuja siirtoja…",
        )

    def preview_rollback(self) -> None:
        operation_id = self.operation_id.get().strip()
        if not operation_id:
            messagebox.showwarning("Offline AI", "Anna operaatiotunniste.", parent=self.root)
            return

        def completed(records: tuple[LogRecord, ...]) -> None:
            self.rollback_records = records
            if records:
                lines = [format_action(record.action) for record in records]
                self._set_text(self.organize_output, "Palautettavat siirrot:\n" + "\n".join(lines))
                self.rollback_button.configure(state="normal")
            else:
                self._set_text(self.organize_output, "Operaatiossa ei ole palautettavia siirtoja.")
                self.rollback_button.configure(state="disabled")

        self.run_async(lambda: self.controller.preview_rollback(operation_id), completed, "Luetaan operaatiolokia…")

    def rollback(self) -> None:
        if not self.rollback_records:
            return
        operation_id = self.operation_id.get().strip()
        confirmation = self.organize_confirmation.get()

        def completed(output: str) -> None:
            self.rollback_records = ()
            self.rollback_button.configure(state="disabled")
            self.organize_confirmation.set("")
            self._set_text(self.organize_output, output)

        self.run_async(
            lambda: self.controller.rollback(operation_id, confirmation),
            completed,
            "Palautetaan vahvistettuja siirtoja…",
        )

    def run_async(self, operation: Callable[[], Any], on_success: Callable[[Any], None], description: str) -> None:
        if self.busy:
            messagebox.showinfo("Offline AI", "Odota nykyisen toiminnon valmistumista.", parent=self.root)
            return
        self.busy = True
        self.cancel_requested = False
        self.status.set(description)
        self.cancel_button.configure(state="normal")

        def worker() -> None:
            try:
                result = operation()
            except Exception as error:
                self.events.put(("error", str(error), None))
            else:
                self.events.put(("success", result, on_success))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_events(self) -> None:
        try:
            while True:
                kind, payload, callback = self.events.get_nowait()
                if kind == "success" and callback is not None:
                    try:
                        callback(payload)
                        self.status.set("Valmis")
                    except Exception as error:
                        self.status.set("Virhe")
                        messagebox.showerror("Offline AI", str(error), parent=self.root)
                elif self.cancel_requested:
                    self.status.set("Peruutettu")
                else:
                    self.status.set("Virhe")
                    messagebox.showerror("Offline AI", str(payload), parent=self.root)
                self.busy = False
                self.cancel_requested = False
                self.cancel_button.configure(state="disabled")
        except queue.Empty:
            pass
        try:
            if self.root.winfo_exists():
                self.root.after(100, self._poll_events)
        except tk.TclError:
            pass

    def cancel(self) -> None:
        try:
            cancelled = self.controller.cancel()
        except DesktopError as error:
            messagebox.showerror("Offline AI", str(error), parent=self.root)
            return
        if cancelled:
            self.cancel_requested = True
            self.status.set("Peruutetaan…")

    def close(self) -> None:
        try:
            self.controller.cancel()
        except DesktopError:
            pass
        finally:
            self.root.destroy()


def main() -> int:
    if tk is None:
        print("Virhe: Tkinter puuttuu. Asenna Python, jossa on macOS Tk -tuki.", file=sys.stderr)
        return 1
    try:
        root = tk.Tk()
        DesktopApp(root, DesktopController(os.environ.get("OFFLINE_AI_CONFIG")))
        root.mainloop()
    except Exception as error:
        print(f"Virhe: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
