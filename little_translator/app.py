"""Desktop GUI for the offline English <-> Russian translator."""

from __future__ import annotations

import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from translator import ModelNotFoundError, OpusTranslator, detect_direction

DIRECTION_LABELS = {
    "auto": "Авто",
    "en-ru": "Английский → Русский",
    "ru-en": "Русский → Английский",
}


class TranslatorApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Маленький переводчик")
        self.geometry("980x680+80+60")
        self.minsize(760, 520)

        self.translator: OpusTranslator | None = None
        self.busy = False
        self.events: queue.Queue[tuple] = queue.Queue()

        self.direction_var = tk.StringVar(value=DIRECTION_LABELS["auto"])
        self.status_var = tk.StringVar(value="Загрузка моделей...")

        self._build_ui()
        self.after(50, self._load_models)
        self.after(50, self._poll_events)

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        toolbar = ttk.Frame(self, padding=(12, 12, 12, 6))
        toolbar.grid(row=0, column=0, sticky="ew")
        toolbar.columnconfigure(6, weight=1)

        ttk.Label(toolbar, text="Направление:").grid(row=0, column=0, padx=(0, 8))
        self.direction_box = ttk.Combobox(
            toolbar,
            textvariable=self.direction_var,
            values=list(DIRECTION_LABELS.values()),
            state="readonly",
            width=28,
        )
        self.direction_box.grid(row=0, column=1, padx=(0, 8))
        self.direction_box.current(0)
        self.direction_box.bind("<<ComboboxSelected>>", self._on_direction_selected)

        ttk.Button(toolbar, text="Поменять", command=self._swap_direction).grid(row=0, column=2, padx=4)
        self.translate_button = ttk.Button(toolbar, text="Перевести", command=self._start_translation)
        self.translate_button.grid(row=0, column=3, padx=4)
        ttk.Button(toolbar, text="Копировать", command=self._copy_result).grid(row=0, column=4, padx=4)
        ttk.Button(toolbar, text="Очистить", command=self._clear).grid(row=0, column=5, padx=4)

        panes = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        panes.grid(row=1, column=0, sticky="nsew", padx=12, pady=6)

        left = ttk.Frame(panes)
        right = ttk.Frame(panes)
        panes.add(left, weight=1)
        panes.add(right, weight=1)

        left.rowconfigure(1, weight=1)
        left.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        ttk.Label(left, text="Исходный текст").grid(row=0, column=0, sticky="w", pady=(0, 4))
        ttk.Label(right, text="Перевод").grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.source_text = tk.Text(left, wrap="word", undo=True, font=("Segoe UI", 11))
        self.target_text = tk.Text(right, wrap="word", font=("Segoe UI", 11))
        self.source_text.grid(row=1, column=0, sticky="nsew")
        self.target_text.grid(row=1, column=0, sticky="nsew")

        source_scroll = ttk.Scrollbar(left, command=self.source_text.yview)
        target_scroll = ttk.Scrollbar(right, command=self.target_text.yview)
        source_scroll.grid(row=1, column=1, sticky="ns")
        target_scroll.grid(row=1, column=1, sticky="ns")
        self.source_text.configure(yscrollcommand=source_scroll.set)
        self.target_text.configure(yscrollcommand=target_scroll.set)

        status = ttk.Frame(self, padding=(12, 6, 12, 12))
        status.grid(row=2, column=0, sticky="ew")
        ttk.Label(status, textvariable=self.status_var).pack(side="left")
        ttk.Label(status, text="Ctrl+Enter — перевести").pack(side="right")

        self.bind("<Control-Return>", lambda _event: self._start_translation())
        self.source_text.focus_set()

    def _selected_direction_code(self) -> str:
        label = self.direction_var.get()
        for code, text in DIRECTION_LABELS.items():
            if text == label:
                return code
        return "auto"

    def _on_direction_selected(self, _event=None) -> None:
        code = self._selected_direction_code()
        self.direction_var.set(DIRECTION_LABELS[code])

    def _load_models(self) -> None:
        try:
            self.translator = OpusTranslator()
        except ModelNotFoundError as exc:
            self.status_var.set("Модели не найдены")
            messagebox.showerror("Модели не найдены", str(exc))
            self.translate_button.state(["disabled"])
            return
        self.status_var.set("Готово. Текст переводится локально, без интернета.")

    def _start_translation(self) -> None:
        if self.busy or self.translator is None:
            return

        source = self.source_text.get("1.0", "end-1c")
        if not source.strip():
            self.status_var.set("Введите текст для перевода.")
            return

        direction = self._selected_direction_code()
        self.busy = True
        self.translate_button.state(["disabled"])
        self.status_var.set("Перевод...")

        thread = threading.Thread(
            target=self._translate_worker,
            args=(source, direction),
            daemon=True,
        )
        thread.start()

    def _translate_worker(self, source: str, direction: str) -> None:
        assert self.translator is not None

        def on_progress(done: int, total: int) -> None:
            self.events.put(("progress", done, total))

        try:
            translated, resolved = self.translator.translate(
                source,
                direction=direction,
                progress_callback=on_progress,
            )
        except Exception as exc:  # noqa: BLE001 - GUI must show any translation failure
            self.events.put(("error", str(exc)))
            return

        self.events.put(("success", translated, resolved, direction))

    def _poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "progress":
                    _, done, total = event
                    self.status_var.set(f"Перевод: {done} из {total}")
                elif kind == "success":
                    _, translated, resolved, requested = event
                    self._finish_success(translated, resolved, requested)
                elif kind == "error":
                    _, message = event
                    self._finish_with_error(message)
        except queue.Empty:
            pass
        self.after(50, self._poll_events)

    def _finish_success(self, translated: str, resolved: str, requested: str) -> None:
        self.target_text.delete("1.0", "end")
        self.target_text.insert("1.0", translated)
        label = DIRECTION_LABELS[resolved]
        if requested == "auto":
            self.status_var.set(f"Готово. Автоопределение: {label}.")
        else:
            self.status_var.set(f"Готово. {label}.")
        self._set_idle()

    def _finish_with_error(self, message: str) -> None:
        self.status_var.set("Ошибка перевода")
        messagebox.showerror("Ошибка перевода", message)
        self._set_idle()

    def _set_idle(self) -> None:
        self.busy = False
        self.translate_button.state(["!disabled"])

    def _copy_result(self) -> None:
        text = self.target_text.get("1.0", "end-1c")
        if not text.strip():
            self.status_var.set("Нечего копировать.")
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set("Перевод скопирован.")

    def _clear(self) -> None:
        self.source_text.delete("1.0", "end")
        self.target_text.delete("1.0", "end")
        self.status_var.set("Поля очищены.")

    def _swap_direction(self) -> None:
        source = self.source_text.get("1.0", "end-1c")
        target = self.target_text.get("1.0", "end-1c")
        current = self._selected_direction_code()
        if current == "auto":
            current = detect_direction(source or target)

        swapped = "ru-en" if current == "en-ru" else "en-ru"
        self.direction_box.set(DIRECTION_LABELS[swapped])
        self.source_text.delete("1.0", "end")
        self.target_text.delete("1.0", "end")
        self.source_text.insert("1.0", target)
        self.target_text.insert("1.0", source)
        self.status_var.set(f"Направление: {DIRECTION_LABELS[swapped]}.")


def main() -> None:
    app = TranslatorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
