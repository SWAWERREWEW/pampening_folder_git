#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Десктопное приложение для базового видеомонтажа и сжатия на базе FFmpeg."""

from __future__ import annotations

import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Callable, Iterable, Optional

import customtkinter as ctk
from PIL import Image

# ---------------------------------------------------------------------------
# Константы
# ---------------------------------------------------------------------------

APP_TITLE = "Видеомонтаж и сжатие (FFmpeg)"
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
OVERLAY_EXTENSIONS = IMAGE_EXTENSIONS | {".mp4"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".wma"}
SUBTITLE_EXTENSIONS = {".srt"}

VIDEO_FILETYPES = [
    ("Видеофайлы", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v"),
    ("Все файлы", "*.*"),
]
OVERLAY_FILETYPES = [
    ("Наложение", "*.png *.jpg *.jpeg *.mp4"),
    ("Все файлы", "*.*"),
]
AUDIO_FILETYPES = [
    ("Аудиофайлы", "*.mp3 *.wav *.aac *.m4a *.flac *.ogg *.wma"),
    ("Все файлы", "*.*"),
]
SUBTITLE_FILETYPES = [
    ("Субтитры SRT", "*.srt"),
    ("Все файлы", "*.*"),
]

CRF_LEVELS = {
    "Лёгкое (CRF 20)": 20,
    "Среднее (CRF 24)": 24,
    "Сильное (CRF 28)": 28,
    "Максимальное (CRF 32)": 32,
}
RESOLUTIONS = {
    "Исходное": None,
    "1080p": 1080,
    "720p": 720,
    "480p": 480,
}
SPEED_VALUES = ["0.25x", "0.5x", "0.75x", "1.25x", "1.5x", "2.0x", "4.0x"]
OVERLAY_POSITIONS = [
    "Верхний левый",
    "Верхний правый",
    "Нижний левый",
    "Нижний правый",
    "Центр",
]
TEXT_COLORS = {
    "Белый": "white",
    "Жёлтый": "yellow",
    "Чёрный": "black",
}
TEXT_POSITIONS = ["Сверху", "По центру", "Снизу"]

TIME_RE = re.compile(r"^(\d{1,2}):([0-5]\d):([0-5]\d)(?:\.(\d{1,3}))?$")
PROGRESS_TIME_RE = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


# ---------------------------------------------------------------------------
# Вспомогательные функции
# ---------------------------------------------------------------------------

def which_tool(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    local = Path(__file__).resolve().parent / "ffmpeg" / "bin" / f"{name}.exe"
    if local.is_file():
        return str(local)
    return None


def find_windows_font() -> Optional[str]:
    candidates = [
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\segoeui.ttf"),
        Path(r"C:\Windows\Fonts\tahoma.ttf"),
        Path(r"C:\Windows\Fonts\calibri.ttf"),
    ]
    for path in candidates:
        if path.is_file():
            return str(path)
    return None


def to_posix_path(path: str) -> str:
    return str(Path(path).resolve()).replace("\\", "/")


def escape_filter_path(path: str) -> str:
    """Экранирование пути для фильтров FFmpeg (drawtext, subtitles) на Windows."""
    value = to_posix_path(path)
    value = value.replace("\\", "\\\\")
    value = value.replace(":", r"\:")
    value = value.replace("'", r"\'")
    value = value.replace("%", r"\%")
    return value


def escape_drawtext(text: str) -> str:
    value = text.replace("\\", "\\\\")
    value = value.replace(":", r"\:")
    value = value.replace("'", r"\'")
    value = value.replace("%", r"\%")
    return value


def parse_timecode(value: str) -> float:
    text = (value or "").strip()
    match = TIME_RE.match(text)
    if not match:
        raise ValueError(
            f"Некорректный таймкод «{value}». Ожидается формат HH:MM:SS или HH:MM:SS.mmm."
        )
    hours = int(match.group(1))
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    millis = match.group(4) or "0"
    fraction = int(millis.ljust(3, "0")) / 1000.0
    return hours * 3600 + minutes * 60 + seconds + fraction


def format_seconds(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours:02d}:{minutes:02d}:{secs:06.3f}"


def default_output_dir(source_path: str) -> str:
    path = Path(source_path)
    return str(path.parent / f"{path.stem}_out")


def unique_output_path(folder: str, stem: str, suffix: str = ".mp4") -> str:
    folder_path = Path(folder)
    folder_path.mkdir(parents=True, exist_ok=True)
    candidate = folder_path / f"{stem}{suffix}"
    index = 1
    while candidate.exists():
        candidate = folder_path / f"{stem}_{index}{suffix}"
        index += 1
    return str(candidate)


def is_readable_file(path: str) -> bool:
    try:
        return Path(path).is_file() and os.access(path, os.R_OK)
    except OSError:
        return False


def validate_media_file(
    path: str,
    allowed_ext: Iterable[str],
    label: str,
) -> str:
    if not path:
        raise ValueError(f"Не выбран файл: {label}.")
    if not is_readable_file(path):
        raise ValueError(f"Файл недоступен или не существует: {path}")
    ext = Path(path).suffix.lower()
    allowed = {item.lower() for item in allowed_ext}
    if ext not in allowed:
        allowed_text = ", ".join(sorted(allowed))
        raise ValueError(
            f"Недопустимое расширение «{ext}» у файла «{label}». "
            f"Разрешены: {allowed_text}."
        )
    return path


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def build_atempo_chain(speed: float) -> str:
    if speed <= 0:
        raise ValueError("Множитель скорости должен быть больше нуля.")
    filters: list[str] = []
    remaining = float(speed)
    while remaining > 2.0 + 1e-9:
        filters.append("atempo=2.0")
        remaining /= 2.0
    while remaining < 0.5 - 1e-9:
        filters.append("atempo=0.5")
        remaining /= 0.5
    filters.append(f"atempo={remaining:.6g}")
    return ",".join(filters)


def overlay_xy(position: str) -> tuple[str, str]:
    mapping = {
        "Верхний левый": ("10", "10"),
        "Верхний правый": ("W-w-10", "10"),
        "Нижний левый": ("10", "H-h-10"),
        "Нижний правый": ("W-w-10", "H-h-10"),
        "Центр": ("(W-w)/2", "(H-h)/2"),
    }
    return mapping.get(position, ("10", "10"))


def drawtext_xy(position: str) -> tuple[str, str]:
    mapping = {
        "Сверху": ("(w-text_w)/2", "24"),
        "По центру": ("(w-text_w)/2", "(h-text_h)/2"),
        "Снизу": ("(w-text_w)/2", "h-text_h-24"),
    }
    return mapping.get(position, ("(w-text_w)/2", "h-text_h-24"))


def quote_cmd(args: list[str]) -> str:
    parts = []
    for arg in args:
        if not arg or any(ch in arg for ch in ' \t"'):
            parts.append('"' + arg.replace('"', r"\"") + '"')
        else:
            parts.append(arg)
    return " ".join(parts)


# ---------------------------------------------------------------------------
# Обёртка над ffprobe / ffmpeg
# ---------------------------------------------------------------------------

class MediaTools:
    def __init__(self) -> None:
        self.ffmpeg = which_tool("ffmpeg")
        self.ffplay = which_tool("ffplay")
        self.ffprobe = which_tool("ffprobe")

    def run_ffprobe(self, args: list[str], timeout: float = 20.0) -> str:
        if not self.ffprobe:
            raise RuntimeError("ffprobe не найден.")
        cmd = [self.ffprobe, *args]
        completed = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
            check=False,
        )
        if completed.returncode != 0:
            err = (completed.stderr or completed.stdout or "").strip()
            raise RuntimeError(err or "ffprobe завершился с ошибкой.")
        return (completed.stdout or "").strip()

    def probe_duration(self, path: str) -> Optional[float]:
        if not self.ffprobe:
            return None
        try:
            output = self.run_ffprobe(
                [
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    path,
                ]
            )
            if not output or output.upper() == "N/A":
                return None
            duration = float(output.splitlines()[0].strip())
            if duration <= 0:
                return None
            return duration
        except Exception:
            return None

    def probe_has_audio(self, path: str) -> bool:
        if not self.ffprobe:
            return True
        try:
            output = self.run_ffprobe(
                [
                    "-v",
                    "error",
                    "-select_streams",
                    "a:0",
                    "-show_entries",
                    "stream=codec_type",
                    "-of",
                    "csv=p=0",
                    path,
                ]
            )
            return "audio" in output.lower()
        except Exception:
            return False

    def probe_video_size(self, path: str) -> Optional[tuple[int, int]]:
        if not self.ffprobe:
            return None
        try:
            output = self.run_ffprobe(
                [
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=p=0:s=x",
                    path,
                ]
            )
            line = output.splitlines()[0]
            width_s, height_s = line.replace(",", "x").split("x")[:2]
            return int(width_s), int(height_s)
        except Exception:
            return None


# ---------------------------------------------------------------------------
# Главное окно
# ---------------------------------------------------------------------------

class VideoEditorApp(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1180x860")
        self.minsize(1020, 740)

        self.tools = MediaTools()
        self.font_path = find_windows_font()

        self.output_dir_var = tk.StringVar(value="")
        self.output_dir_manual = False
        self.status_var = tk.StringVar(value="Готово")
        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_text_var = tk.StringVar(value="0%")

        self.busy = False
        self.cancel_requested = False
        self.current_process: Optional[subprocess.Popen] = None
        self.current_outputs: list[str] = []
        self.worker_thread: Optional[threading.Thread] = None
        self.preview_image = None
        self.concat_files: list[str] = []
        self.compress_files: list[str] = []
        self.temp_files: list[str] = []
        self.ui_queue: queue.Queue = queue.Queue()
        self.action_buttons: list[ctk.CTkButton] = []
        self.lockable_widgets: list[ctk.CTkBaseClass] = []
        self.readonly_combos: list[ctk.CTkComboBox] = []
        self.notify_on_success = True

        self._build_ui()
        self._check_environment()
        self.after(50, self._poll_ui_queue)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    # ----- UI construction -------------------------------------------------

    def _build_ui(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(self)
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        header.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(header, text="Выходная папка:").grid(
            row=0, column=0, padx=(10, 8), pady=10, sticky="w"
        )
        self.output_entry = ctk.CTkEntry(
            header, textvariable=self.output_dir_var, placeholder_text="Папка исходного файла + _out"
        )
        self.output_entry.grid(row=0, column=1, padx=4, pady=10, sticky="ew")
        self.browse_output_btn = ctk.CTkButton(
            header, text="Обзор…", width=110, command=self._browse_output_dir
        )
        self.browse_output_btn.grid(row=0, column=2, padx=(4, 10), pady=10)

        progress_row = ctk.CTkFrame(header, fg_color="transparent")
        progress_row.grid(row=1, column=0, columnspan=3, sticky="ew", padx=10, pady=(0, 10))
        progress_row.grid_columnconfigure(0, weight=1)

        self.progress_bar = ctk.CTkProgressBar(progress_row)
        self.progress_bar.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self.progress_bar.set(0)
        ctk.CTkLabel(progress_row, textvariable=self.progress_text_var, width=60).grid(
            row=0, column=1, padx=(0, 10)
        )
        self.cancel_btn = ctk.CTkButton(
            progress_row,
            text="Отмена",
            width=110,
            fg_color="#8B2E2E",
            hover_color="#A33A3A",
            command=self._cancel_operation,
            state="disabled",
        )
        self.cancel_btn.grid(row=0, column=2)
        ctk.CTkLabel(header, textvariable=self.status_var, anchor="w").grid(
            row=2, column=0, columnspan=3, sticky="ew", padx=12, pady=(0, 8)
        )

        self.tabs = ctk.CTkTabview(self)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=12, pady=6)
        for name in (
            "Сжатие",
            "Обрезка",
            "Склейка",
            "Наложение и текст",
            "Скорость",
            "Цвет и картинка",
        ):
            self.tabs.add(name)

        self._build_compress_tab(self.tabs.tab("Сжатие"))
        self._build_trim_tab(self.tabs.tab("Обрезка"))
        self._build_concat_tab(self.tabs.tab("Склейка"))
        self._build_overlay_tab(self.tabs.tab("Наложение и текст"))
        self._build_speed_tab(self.tabs.tab("Скорость"))
        self._build_color_tab(self.tabs.tab("Цвет и картинка"))

        log_frame = ctk.CTkFrame(self)
        log_frame.grid(row=2, column=0, sticky="ew", padx=12, pady=(6, 12))
        log_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(log_frame, text="Журнал", anchor="w").grid(
            row=0, column=0, sticky="w", padx=10, pady=(8, 0)
        )
        self.log_box = ctk.CTkTextbox(log_frame, height=150, wrap="word")
        self.log_box.grid(row=1, column=0, sticky="ew", padx=10, pady=(4, 10))
        self.log_box.configure(state="disabled")

        self.lockable_widgets.extend(
            [self.output_entry, self.browse_output_btn]
        )

    def _file_row(
        self,
        parent: ctk.CTkFrame,
        row: int,
        label: str,
        variable: tk.StringVar,
        command: Callable[[], None],
        button_text: str = "Выбрать…",
    ) -> ctk.CTkButton:
        parent.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(parent, text=label).grid(row=row, column=0, padx=10, pady=6, sticky="w")
        entry = ctk.CTkEntry(parent, textvariable=variable)
        entry.grid(row=row, column=1, padx=6, pady=6, sticky="ew")
        button = ctk.CTkButton(parent, text=button_text, width=130, command=command)
        button.grid(row=row, column=2, padx=10, pady=6)
        self.lockable_widgets.extend([entry, button])
        return button

    def _build_compress_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        self.compress_pick_btn = ctk.CTkButton(
            top, text="Выбрать видеофайлы…", command=self._pick_compress_files
        )
        self.compress_pick_btn.pack(side="left", padx=6, pady=6)
        self.compress_clear_btn = ctk.CTkButton(
            top, text="Очистить список", width=140, command=self._clear_compress_files
        )
        self.compress_clear_btn.pack(side="left", padx=6, pady=6)
        self.lockable_widgets.extend([self.compress_pick_btn, self.compress_clear_btn])

        self.compress_list = tk.Listbox(
            tab,
            bg="#1D1E1E",
            fg="#E6E6E6",
            selectbackground="#1F6AA5",
            highlightthickness=0,
            relief="flat",
            activestyle="none",
        )
        self.compress_list.grid(row=1, column=0, sticky="nsew", padx=12, pady=6)

        opts = ctk.CTkFrame(tab)
        opts.grid(row=2, column=0, sticky="ew", padx=6, pady=6)
        opts.grid_columnconfigure(1, weight=1)
        opts.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(opts, text="Уровень сжатия:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        self.compress_level = ctk.CTkComboBox(opts, values=list(CRF_LEVELS.keys()), state="readonly")
        self.compress_level.set("Среднее (CRF 24)")
        self.compress_level.grid(row=0, column=1, padx=6, pady=10, sticky="ew")
        self.readonly_combos.append(self.compress_level)

        ctk.CTkLabel(opts, text="Разрешение:").grid(row=0, column=2, padx=10, pady=10, sticky="w")
        self.compress_res = ctk.CTkComboBox(opts, values=list(RESOLUTIONS.keys()), state="readonly")
        self.compress_res.set("Исходное")
        self.compress_res.grid(row=0, column=3, padx=6, pady=10, sticky="ew")
        self.readonly_combos.append(self.compress_res)

        ctk.CTkLabel(
            opts,
            text="Кодек: libx264 (preset medium), аудио AAC 128 кбит/с",
            anchor="w",
        ).grid(row=1, column=0, columnspan=4, padx=10, pady=(0, 10), sticky="w")

        self.compress_run_btn = ctk.CTkButton(
            tab, text="Сжать", height=36, command=self._start_compress
        )
        self.compress_run_btn.grid(row=3, column=0, padx=12, pady=10, sticky="e")
        self.action_buttons.append(self.compress_run_btn)
        self.lockable_widgets.extend(
            [self.compress_level, self.compress_res, self.compress_list]
        )

    def _build_trim_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        self.trim_path = tk.StringVar()
        form = ctk.CTkFrame(tab)
        form.pack(fill="x", padx=8, pady=8)
        self._file_row(form, 0, "Видеофайл:", self.trim_path, self._pick_trim_file)

        preview_row = ctk.CTkFrame(form, fg_color="transparent")
        preview_row.grid(row=1, column=0, columnspan=3, sticky="ew", padx=10, pady=6)
        self.trim_preview_btn = ctk.CTkButton(
            preview_row, text="Открыть предпросмотр", command=self._open_trim_preview
        )
        self.trim_preview_btn.pack(side="left")
        self.lockable_widgets.append(self.trim_preview_btn)

        times = ctk.CTkFrame(tab)
        times.pack(fill="x", padx=8, pady=8)
        times.grid_columnconfigure(1, weight=1)
        times.grid_columnconfigure(3, weight=1)
        ctk.CTkLabel(times, text="Начало (HH:MM:SS):").grid(row=0, column=0, padx=10, pady=10)
        self.trim_start = ctk.CTkEntry(times, placeholder_text="00:00:00")
        self.trim_start.insert(0, "00:00:00")
        self.trim_start.grid(row=0, column=1, padx=6, pady=10, sticky="ew")
        ctk.CTkLabel(times, text="Конец (HH:MM:SS):").grid(row=0, column=2, padx=10, pady=10)
        self.trim_end = ctk.CTkEntry(times, placeholder_text="00:00:10")
        self.trim_end.insert(0, "00:00:10")
        self.trim_end.grid(row=0, column=3, padx=6, pady=10, sticky="ew")
        self.lockable_widgets.extend([self.trim_start, self.trim_end])

        mode = ctk.CTkFrame(tab)
        mode.pack(fill="x", padx=8, pady=8)
        ctk.CTkLabel(mode, text="Режим обрезки:").pack(anchor="w", padx=10, pady=(10, 4))
        self.trim_mode = tk.StringVar(value="copy")
        self.trim_mode_copy = ctk.CTkRadioButton(
            mode,
            text="Быстро без перекодирования (-c copy)",
            variable=self.trim_mode,
            value="copy",
        )
        self.trim_mode_copy.pack(anchor="w", padx=16, pady=4)
        self.trim_mode_encode = ctk.CTkRadioButton(
            mode,
            text="Точно с перекодированием",
            variable=self.trim_mode,
            value="encode",
        )
        self.trim_mode_encode.pack(anchor="w", padx=16, pady=(4, 12))
        self.lockable_widgets.extend([self.trim_mode_copy, self.trim_mode_encode])

        self.trim_run_btn = ctk.CTkButton(tab, text="Обрезать", height=36, command=self._start_trim)
        self.trim_run_btn.pack(anchor="e", padx=16, pady=12)
        self.action_buttons.append(self.trim_run_btn)

    def _build_concat_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(tab, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        self.concat_add_btn = ctk.CTkButton(top, text="Добавить файлы…", command=self._add_concat_files)
        self.concat_add_btn.pack(side="left", padx=6, pady=6)
        self.concat_up_btn = ctk.CTkButton(top, text="Вверх", width=90, command=self._concat_move_up)
        self.concat_up_btn.pack(side="left", padx=4, pady=6)
        self.concat_down_btn = ctk.CTkButton(top, text="Вниз", width=90, command=self._concat_move_down)
        self.concat_down_btn.pack(side="left", padx=4, pady=6)
        self.concat_del_btn = ctk.CTkButton(top, text="Удалить", width=90, command=self._concat_remove)
        self.concat_del_btn.pack(side="left", padx=4, pady=6)
        self.lockable_widgets.extend(
            [
                self.concat_add_btn,
                self.concat_up_btn,
                self.concat_down_btn,
                self.concat_del_btn,
            ]
        )

        self.concat_list = tk.Listbox(
            tab,
            bg="#1D1E1E",
            fg="#E6E6E6",
            selectbackground="#1F6AA5",
            highlightthickness=0,
            relief="flat",
            activestyle="none",
        )
        self.concat_list.grid(row=1, column=0, sticky="nsew", padx=12, pady=6)
        self.lockable_widgets.append(self.concat_list)

        mode = ctk.CTkFrame(tab)
        mode.grid(row=2, column=0, sticky="ew", padx=8, pady=8)
        ctk.CTkLabel(mode, text="Режим склейки:").pack(anchor="w", padx=10, pady=(10, 4))
        self.concat_mode = tk.StringVar(value="copy")
        self.concat_mode_copy = ctk.CTkRadioButton(
            mode,
            text="Без перекодирования (для одинаковых форматов)",
            variable=self.concat_mode,
            value="copy",
        )
        self.concat_mode_copy.pack(anchor="w", padx=16, pady=4)
        self.concat_mode_encode = ctk.CTkRadioButton(
            mode,
            text="С приведением к единому формату (1080p, 30 fps, H.264)",
            variable=self.concat_mode,
            value="encode",
        )
        self.concat_mode_encode.pack(anchor="w", padx=16, pady=(4, 12))
        self.lockable_widgets.extend([self.concat_mode_copy, self.concat_mode_encode])

        self.concat_run_btn = ctk.CTkButton(
            tab, text="Склеить", height=36, command=self._start_concat
        )
        self.concat_run_btn.grid(row=3, column=0, padx=12, pady=10, sticky="e")
        self.action_buttons.append(self.concat_run_btn)

    def _build_overlay_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        scroll = ctk.CTkScrollableFrame(tab)
        scroll.grid(row=0, column=0, sticky="nsew", padx=4, pady=4)
        scroll.grid_columnconfigure(0, weight=1)

        self.overlay_main = tk.StringVar()
        main_frame = ctk.CTkFrame(scroll)
        main_frame.grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        self._file_row(main_frame, 0, "Основное видео:", self.overlay_main, self._pick_overlay_main)

        block1 = ctk.CTkFrame(scroll)
        block1.grid(row=1, column=0, sticky="ew", padx=6, pady=6)
        block1.grid_columnconfigure(1, weight=1)
        self.overlay_enable_media = ctk.CTkCheckBox(block1, text="Блок 1: картинка или видео")
        self.overlay_enable_media.grid(row=0, column=0, columnspan=3, padx=10, pady=(10, 4), sticky="w")
        self.overlay_media = tk.StringVar()
        self._file_row(block1, 1, "Файл PNG/JPG/MP4:", self.overlay_media, self._pick_overlay_media)
        ctk.CTkLabel(block1, text="Положение:").grid(row=2, column=0, padx=10, pady=6, sticky="w")
        self.overlay_pos = ctk.CTkComboBox(block1, values=OVERLAY_POSITIONS, state="readonly")
        self.overlay_pos.set("Нижний правый")
        self.overlay_pos.grid(row=2, column=1, padx=6, pady=6, sticky="ew")
        self.readonly_combos.append(self.overlay_pos)
        ctk.CTkLabel(block1, text="Масштаб (% ширины видео):").grid(
            row=3, column=0, padx=10, pady=6, sticky="w"
        )
        scale_row = ctk.CTkFrame(block1, fg_color="transparent")
        scale_row.grid(row=3, column=1, columnspan=2, sticky="ew", padx=6, pady=6)
        scale_row.grid_columnconfigure(0, weight=1)
        self.overlay_scale = ctk.CTkSlider(scale_row, from_=5, to=100, number_of_steps=95)
        self.overlay_scale.set(20)
        self.overlay_scale.grid(row=0, column=0, sticky="ew")
        self.overlay_scale_label = ctk.CTkLabel(scale_row, text="20%", width=50)
        self.overlay_scale_label.grid(row=0, column=1, padx=8)
        self.overlay_scale.configure(command=self._on_overlay_scale)
        self.lockable_widgets.extend(
            [self.overlay_enable_media, self.overlay_pos, self.overlay_scale]
        )

        block2 = ctk.CTkFrame(scroll)
        block2.grid(row=2, column=0, sticky="ew", padx=6, pady=6)
        block2.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(block2, text="Блок 2: текст и субтитры").grid(
            row=0, column=0, columnspan=3, padx=10, pady=(10, 4), sticky="w"
        )
        self.overlay_text_mode = tk.StringVar(value="none")
        modes = ctk.CTkFrame(block2, fg_color="transparent")
        modes.grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=4)
        self.overlay_mode_none = ctk.CTkRadioButton(
            modes, text="Не использовать", variable=self.overlay_text_mode, value="none"
        )
        self.overlay_mode_none.pack(side="left", padx=(0, 12))
        self.overlay_mode_text = ctk.CTkRadioButton(
            modes, text="Надпись", variable=self.overlay_text_mode, value="text"
        )
        self.overlay_mode_text.pack(side="left", padx=(0, 12))
        self.overlay_mode_srt = ctk.CTkRadioButton(
            modes, text="Файл субтитров .srt", variable=self.overlay_text_mode, value="srt"
        )
        self.overlay_mode_srt.pack(side="left")

        ctk.CTkLabel(block2, text="Текст надписи:").grid(row=2, column=0, padx=10, pady=6, sticky="w")
        self.overlay_text = ctk.CTkEntry(block2, placeholder_text="Текст поверх видео")
        self.overlay_text.grid(row=2, column=1, columnspan=2, padx=6, pady=6, sticky="ew")

        ctk.CTkLabel(block2, text="Размер шрифта:").grid(row=3, column=0, padx=10, pady=6, sticky="w")
        self.overlay_fontsize = ctk.CTkEntry(block2, width=80)
        self.overlay_fontsize.insert(0, "36")
        self.overlay_fontsize.grid(row=3, column=1, padx=6, pady=6, sticky="w")

        ctk.CTkLabel(block2, text="Цвет:").grid(row=4, column=0, padx=10, pady=6, sticky="w")
        self.overlay_color = ctk.CTkComboBox(block2, values=list(TEXT_COLORS.keys()), state="readonly")
        self.overlay_color.set("Белый")
        self.overlay_color.grid(row=4, column=1, padx=6, pady=6, sticky="ew")
        self.readonly_combos.append(self.overlay_color)

        ctk.CTkLabel(block2, text="Позиция текста:").grid(row=5, column=0, padx=10, pady=6, sticky="w")
        self.overlay_text_pos = ctk.CTkComboBox(block2, values=TEXT_POSITIONS, state="readonly")
        self.overlay_text_pos.set("Снизу")
        self.overlay_text_pos.grid(row=5, column=1, padx=6, pady=6, sticky="ew")
        self.readonly_combos.append(self.overlay_text_pos)

        self.overlay_srt = tk.StringVar()
        self._file_row(block2, 6, "Файл субтитров:", self.overlay_srt, self._pick_overlay_srt)
        self.lockable_widgets.extend(
            [
                self.overlay_mode_none,
                self.overlay_mode_text,
                self.overlay_mode_srt,
                self.overlay_text,
                self.overlay_fontsize,
                self.overlay_color,
                self.overlay_text_pos,
            ]
        )

        block3 = ctk.CTkFrame(scroll)
        block3.grid(row=3, column=0, sticky="ew", padx=6, pady=6)
        self.overlay_enable_audio = ctk.CTkCheckBox(
            block3, text="Блок 3: заменить аудиодорожку"
        )
        self.overlay_enable_audio.pack(anchor="w", padx=10, pady=(10, 4))
        audio_row = ctk.CTkFrame(block3, fg_color="transparent")
        audio_row.pack(fill="x", padx=4, pady=(0, 8))
        self.overlay_audio = tk.StringVar()
        self._file_row(audio_row, 0, "Аудиофайл:", self.overlay_audio, self._pick_overlay_audio)
        self.lockable_widgets.append(self.overlay_enable_audio)

        self.overlay_run_btn = ctk.CTkButton(
            tab, text="Применить наложение", height=36, command=self._start_overlay
        )
        self.overlay_run_btn.grid(row=1, column=0, padx=12, pady=10, sticky="e")
        self.action_buttons.append(self.overlay_run_btn)

    def _build_speed_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        self.speed_path = tk.StringVar()
        form = ctk.CTkFrame(tab)
        form.pack(fill="x", padx=8, pady=8)
        self._file_row(form, 0, "Видеофайл:", self.speed_path, self._pick_speed_file)

        opts = ctk.CTkFrame(tab)
        opts.pack(fill="x", padx=8, pady=8)
        ctk.CTkLabel(opts, text="Множитель скорости:").pack(anchor="w", padx=10, pady=(10, 4))
        self.speed_value = ctk.CTkComboBox(opts, values=SPEED_VALUES, state="readonly")
        self.speed_value.set("1.5x")
        self.speed_value.pack(anchor="w", padx=10, pady=(0, 12))
        self.lockable_widgets.append(self.speed_value)
        self.readonly_combos.append(self.speed_value)
        ctk.CTkLabel(
            opts,
            text="Видео: фильтр setpts. Аудио: цепочка atempo без изменения тона.",
            anchor="w",
        ).pack(anchor="w", padx=10, pady=(0, 12))

        self.speed_run_btn = ctk.CTkButton(
            tab, text="Изменить скорость", height=36, command=self._start_speed
        )
        self.speed_run_btn.pack(anchor="e", padx=16, pady=12)
        self.action_buttons.append(self.speed_run_btn)

    def _build_color_tab(self, tab: ctk.CTkFrame) -> None:
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_columnconfigure(1, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        self.color_path = tk.StringVar()
        form = ctk.CTkFrame(tab)
        form.grid(row=0, column=0, columnspan=2, sticky="ew", padx=8, pady=8)
        self._file_row(form, 0, "Видеофайл:", self.color_path, self._pick_color_file)

        sliders = ctk.CTkFrame(tab)
        sliders.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        sliders.grid_columnconfigure(1, weight=1)

        self.color_brightness = self._add_slider(
            sliders, 0, "Яркость", -0.5, 0.5, 0.0, self._on_brightness
        )
        self.color_contrast = self._add_slider(
            sliders, 1, "Контраст", 0.5, 2.0, 1.0, self._on_contrast
        )
        self.color_saturation = self._add_slider(
            sliders, 2, "Насыщенность", 0.0, 2.0, 1.0, self._on_saturation
        )

        self.color_bw = ctk.CTkCheckBox(sliders, text="Чёрно-белый режим")
        self.color_bw.grid(row=3, column=0, columnspan=3, padx=10, pady=6, sticky="w")
        self.color_sharp = ctk.CTkCheckBox(sliders, text="Повышение резкости")
        self.color_sharp.grid(row=4, column=0, columnspan=3, padx=10, pady=6, sticky="w")
        self.lockable_widgets.extend([self.color_bw, self.color_sharp])

        preview_btns = ctk.CTkFrame(sliders, fg_color="transparent")
        preview_btns.grid(row=5, column=0, columnspan=3, sticky="ew", padx=8, pady=10)
        self.color_preview_btn = ctk.CTkButton(
            preview_btns, text="Обновить предпросмотр кадра", command=self._start_color_preview
        )
        self.color_preview_btn.pack(side="left", padx=4)
        self.color_reset_btn = ctk.CTkButton(
            preview_btns, text="Сбросить", width=110, command=self._reset_color
        )
        self.color_reset_btn.pack(side="left", padx=4)
        self.lockable_widgets.extend([self.color_preview_btn, self.color_reset_btn])

        preview_frame = ctk.CTkFrame(tab)
        preview_frame.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=8, pady=8)
        preview_frame.grid_rowconfigure(1, weight=1)
        preview_frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(preview_frame, text="Предпросмотр кадра").grid(
            row=0, column=0, padx=10, pady=8, sticky="w"
        )
        self.color_preview_label = ctk.CTkLabel(preview_frame, text="Кадр ещё не загружен")
        self.color_preview_label.grid(row=1, column=0, sticky="nsew", padx=10, pady=10)

        self.color_run_btn = ctk.CTkButton(
            tab, text="Применить цвет", height=36, command=self._start_color
        )
        self.color_run_btn.grid(row=3, column=0, columnspan=2, padx=12, pady=10, sticky="e")
        self.action_buttons.append(self.color_run_btn)

    def _add_slider(
        self,
        parent: ctk.CTkFrame,
        row: int,
        title: str,
        low: float,
        high: float,
        default: float,
        command: Callable[[float], None],
    ) -> ctk.CTkSlider:
        ctk.CTkLabel(parent, text=title).grid(row=row, column=0, padx=10, pady=8, sticky="w")
        slider = ctk.CTkSlider(parent, from_=low, to=high, command=command)
        slider.set(default)
        slider.grid(row=row, column=1, padx=6, pady=8, sticky="ew")
        value_label = ctk.CTkLabel(parent, text=f"{default:.2f}", width=50)
        value_label.grid(row=row, column=2, padx=8, pady=8)
        slider.value_label = value_label  # type: ignore[attr-defined]
        self.lockable_widgets.append(slider)
        return slider

    # ----- Environment / logging / state -----------------------------------

    def _check_environment(self) -> None:
        missing = []
        if not self.tools.ffmpeg:
            missing.append("ffmpeg")
        if not self.tools.ffplay:
            missing.append("ffplay")
        if not self.tools.ffprobe:
            missing.append("ffprobe")

        if self.tools.ffmpeg:
            self.log(f"Найден ffmpeg: {self.tools.ffmpeg}")
        if self.tools.ffplay:
            self.log(f"Найден ffplay: {self.tools.ffplay}")
        if self.tools.ffprobe:
            self.log(f"Найден ffprobe: {self.tools.ffprobe}")
        if self.font_path:
            self.log(f"Шрифт для drawtext: {self.font_path}")
        else:
            self.log("Предупреждение: системный шрифт Arial/Segoe UI не найден.")

        if missing:
            text = (
                "В системном PATH не найдены: "
                + ", ".join(missing)
                + ".\nУстановите FFmpeg и добавьте его в PATH."
            )
            self.log("Предупреждение: " + text.replace("\n", " "))
            messagebox.showwarning("FFmpeg не найден", text)

        if not self.tools.ffmpeg:
            for button in self.action_buttons:
                button.configure(state="disabled")
            self.color_preview_btn.configure(state="disabled")
            self.status_var.set("FFmpeg не найден — операции недоступны")
        if not self.tools.ffplay:
            self.trim_preview_btn.configure(state="disabled")
            self.log("Предпросмотр обрезки отключён: ffplay не найден.")
        if not self.tools.ffprobe:
            self.log(
                "Точное определение длительности недоступно: ffprobe не найден. "
                "Прогресс может отображаться без процентов."
            )

    def log(self, message: str) -> None:
        timestamp = time.strftime("%H:%M:%S")
        line = f"[{timestamp}] {message}\n"

        def append() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", line)
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        if threading.current_thread() is threading.main_thread():
            append()
        else:
            self._ui(append)

    def _ui(self, callback: Callable, *args) -> None:
        if threading.current_thread() is threading.main_thread():
            callback(*args)
        else:
            self.ui_queue.put((callback, args))

    def _poll_ui_queue(self) -> None:
        try:
            while True:
                callback, args = self.ui_queue.get_nowait()
                try:
                    callback(*args)
                except Exception as exc:
                    try:
                        self.log(f"Ошибка обновления интерфейса: {exc}")
                    except Exception:
                        pass
        except queue.Empty:
            pass
        if self.winfo_exists():
            self.after(50, self._poll_ui_queue)

    def _set_busy(self, busy: bool, status: str) -> None:
        self.busy = busy
        self.status_var.set(status)
        state_locked = "disabled" if busy else "normal"
        for widget in self.lockable_widgets:
            try:
                if widget in (self.compress_list, self.concat_list):
                    widget.configure(state="disabled" if busy else "normal")
                elif widget in self.readonly_combos:
                    widget.configure(state="disabled" if busy else "readonly")
                else:
                    widget.configure(state=state_locked)
            except Exception:
                pass
        for button in self.action_buttons:
            if not self.tools.ffmpeg:
                button.configure(state="disabled")
            else:
                button.configure(state="disabled" if busy else "normal")
        if not self.tools.ffplay:
            self.trim_preview_btn.configure(state="disabled")
        if not self.tools.ffmpeg:
            self.color_preview_btn.configure(state="disabled")
        self.cancel_btn.configure(state="normal" if busy else "disabled")

    def _set_progress(self, percent: Optional[float]) -> None:
        if percent is None:
            self.progress_text_var.set("—")
            return
        value = clamp(percent, 0.0, 100.0)
        self.progress_bar.set(value / 100.0)
        self.progress_text_var.set(f"{value:.0f}%")

    def _browse_output_dir(self) -> None:
        folder = filedialog.askdirectory(title="Выберите выходную папку")
        if folder:
            self.output_dir_manual = True
            self.output_dir_var.set(folder)

    def _remember_source(self, path: str) -> None:
        if path and not self.output_dir_manual:
            self.output_dir_var.set(default_output_dir(path))

    def _resolve_output_dir(self, source_path: str) -> str:
        folder = self.output_dir_var.get().strip()
        if not folder:
            folder = default_output_dir(source_path)
            self.output_dir_var.set(folder)
        Path(folder).mkdir(parents=True, exist_ok=True)
        if not os.access(folder, os.W_OK):
            raise ValueError(f"Нет прав на запись в папку: {folder}")
        return folder

    def _show_validation_error(self, message: str) -> None:
        self.log(f"Ошибка валидации: {message}")
        messagebox.showerror("Проверка данных", message)

    def _ensure_idle(self) -> bool:
        if self.busy:
            messagebox.showinfo("Занято", "Дождитесь окончания текущей операции или нажмите «Отмена».")
            return False
        if not self.tools.ffmpeg:
            messagebox.showerror("FFmpeg", "ffmpeg не найден. Операции недоступны.")
            return False
        return True

    # ----- File pickers ----------------------------------------------------

    def _pick_compress_files(self) -> None:
        paths = filedialog.askopenfilenames(title="Выберите видеофайлы", filetypes=VIDEO_FILETYPES)
        if not paths:
            return
        for path in paths:
            if path not in self.compress_files:
                self.compress_files.append(path)
        self._refresh_compress_list()
        self._remember_source(self.compress_files[0])

    def _clear_compress_files(self) -> None:
        self.compress_files.clear()
        self._refresh_compress_list()

    def _refresh_compress_list(self) -> None:
        self.compress_list.delete(0, "end")
        for path in self.compress_files:
            self.compress_list.insert("end", path)

    def _pick_trim_file(self) -> None:
        path = filedialog.askopenfilename(title="Выберите видеофайл", filetypes=VIDEO_FILETYPES)
        if path:
            self.trim_path.set(path)
            self._remember_source(path)

    def _pick_speed_file(self) -> None:
        path = filedialog.askopenfilename(title="Выберите видеофайл", filetypes=VIDEO_FILETYPES)
        if path:
            self.speed_path.set(path)
            self._remember_source(path)

    def _pick_color_file(self) -> None:
        path = filedialog.askopenfilename(title="Выберите видеофайл", filetypes=VIDEO_FILETYPES)
        if path:
            self.color_path.set(path)
            self._remember_source(path)

    def _pick_overlay_main(self) -> None:
        path = filedialog.askopenfilename(title="Выберите основное видео", filetypes=VIDEO_FILETYPES)
        if path:
            self.overlay_main.set(path)
            self._remember_source(path)

    def _pick_overlay_media(self) -> None:
        path = filedialog.askopenfilename(title="Выберите файл наложения", filetypes=OVERLAY_FILETYPES)
        if path:
            self.overlay_media.set(path)
            self.overlay_enable_media.select()

    def _pick_overlay_srt(self) -> None:
        path = filedialog.askopenfilename(title="Выберите файл субтитров", filetypes=SUBTITLE_FILETYPES)
        if path:
            self.overlay_srt.set(path)
            self.overlay_text_mode.set("srt")

    def _pick_overlay_audio(self) -> None:
        path = filedialog.askopenfilename(title="Выберите аудиофайл", filetypes=AUDIO_FILETYPES)
        if path:
            self.overlay_audio.set(path)
            self.overlay_enable_audio.select()

    def _add_concat_files(self) -> None:
        paths = filedialog.askopenfilenames(title="Добавьте видеофайлы", filetypes=VIDEO_FILETYPES)
        if not paths:
            return
        for path in paths:
            self.concat_files.append(path)
        self._refresh_concat_list()
        if self.concat_files:
            self._remember_source(self.concat_files[0])

    def _refresh_concat_list(self, selected: Optional[int] = None) -> None:
        self.concat_list.delete(0, "end")
        for index, path in enumerate(self.concat_files, start=1):
            self.concat_list.insert("end", f"{index}. {path}")
        if selected is not None and 0 <= selected < len(self.concat_files):
            self.concat_list.selection_set(selected)
            self.concat_list.see(selected)

    def _concat_selected_index(self) -> Optional[int]:
        selection = self.concat_list.curselection()
        if not selection:
            return None
        return int(selection[0])

    def _concat_move_up(self) -> None:
        index = self._concat_selected_index()
        if index is None or index == 0:
            return
        self.concat_files[index - 1], self.concat_files[index] = (
            self.concat_files[index],
            self.concat_files[index - 1],
        )
        self._refresh_concat_list(index - 1)

    def _concat_move_down(self) -> None:
        index = self._concat_selected_index()
        if index is None or index >= len(self.concat_files) - 1:
            return
        self.concat_files[index + 1], self.concat_files[index] = (
            self.concat_files[index],
            self.concat_files[index + 1],
        )
        self._refresh_concat_list(index + 1)

    def _concat_remove(self) -> None:
        index = self._concat_selected_index()
        if index is None:
            return
        del self.concat_files[index]
        new_index = min(index, len(self.concat_files) - 1) if self.concat_files else None
        self._refresh_concat_list(new_index)

    def _open_trim_preview(self) -> None:
        if not self.tools.ffplay:
            messagebox.showwarning("ffplay", "ffplay не найден. Предпросмотр недоступен.")
            return
        try:
            path = validate_media_file(self.trim_path.get().strip(), VIDEO_EXTENSIONS, "видео для обрезки")
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        try:
            subprocess.Popen(
                [self.tools.ffplay, "-autoexit", "-window_title", "Предпросмотр обрезки", path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.log(f"Запущен предпросмотр ffplay: {path}")
        except Exception as exc:
            self.log(f"Не удалось запустить ffplay: {exc}")
            messagebox.showerror("ffplay", f"Не удалось запустить предпросмотр:\n{exc}")

    # ----- Slider callbacks ------------------------------------------------

    def _on_overlay_scale(self, value: float) -> None:
        self.overlay_scale_label.configure(text=f"{int(round(float(value)))}%")

    def _on_brightness(self, value: float) -> None:
        self.color_brightness.value_label.configure(text=f"{float(value):.2f}")  # type: ignore[attr-defined]

    def _on_contrast(self, value: float) -> None:
        self.color_contrast.value_label.configure(text=f"{float(value):.2f}")  # type: ignore[attr-defined]

    def _on_saturation(self, value: float) -> None:
        self.color_saturation.value_label.configure(text=f"{float(value):.2f}")  # type: ignore[attr-defined]

    def _reset_color(self) -> None:
        self.color_brightness.set(0.0)
        self.color_contrast.set(1.0)
        self.color_saturation.set(1.0)
        self._on_brightness(0.0)
        self._on_contrast(1.0)
        self._on_saturation(1.0)
        self.color_bw.deselect()
        self.color_sharp.deselect()

    def _color_filters(self) -> str:
        brightness = clamp(float(self.color_brightness.get()), -0.5, 0.5)
        contrast = clamp(float(self.color_contrast.get()), 0.5, 2.0)
        saturation = clamp(float(self.color_saturation.get()), 0.0, 2.0)
        if self.color_bw.get():
            saturation = 0.0
        filters = [f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}"]
        if self.color_sharp.get():
            filters.append("unsharp=5:5:1.0:5:5:0.0")
        return ",".join(filters)

    # ----- Operation starters ----------------------------------------------

    def _start_compress(self) -> None:
        if not self._ensure_idle():
            return
        try:
            if not self.compress_files:
                raise ValueError("Выберите хотя бы один видеофайл.")
            files = [
                validate_media_file(path, VIDEO_EXTENSIONS, Path(path).name)
                for path in self.compress_files
            ]
            level = self.compress_level.get()
            if level not in CRF_LEVELS:
                raise ValueError("Выберите уровень сжатия.")
            crf = CRF_LEVELS[level]
            if crf not in (20, 24, 28, 32):
                raise ValueError("Недопустимое значение CRF.")
            resolution_name = self.compress_res.get()
            if resolution_name not in RESOLUTIONS:
                raise ValueError("Выберите целевое разрешение.")
            height = RESOLUTIONS[resolution_name]
            output_dir = self._resolve_output_dir(files[0])
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        self._run_in_thread(
            "Сжатие видео…",
            lambda: self._job_compress(files, crf, height, output_dir),
        )

    def _start_trim(self) -> None:
        if not self._ensure_idle():
            return
        try:
            path = validate_media_file(self.trim_path.get().strip(), VIDEO_EXTENSIONS, "видео для обрезки")
            start = parse_timecode(self.trim_start.get())
            end = parse_timecode(self.trim_end.get())
            if end <= start:
                raise ValueError("Время конца должно быть больше времени начала.")
            duration = self.tools.probe_duration(path)
            if duration is not None and start >= duration:
                raise ValueError("Время начала находится за пределами длительности видео.")
            mode = self.trim_mode.get()
            if mode not in ("copy", "encode"):
                raise ValueError("Выберите режим обрезки.")
            output_dir = self._resolve_output_dir(path)
            output = unique_output_path(output_dir, Path(path).stem + "_trim")
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        self._run_in_thread(
            "Обрезка видео…",
            lambda: self._job_trim(path, start, end, mode, output),
        )

    def _start_concat(self) -> None:
        if not self._ensure_idle():
            return
        try:
            if len(self.concat_files) < 2:
                raise ValueError("Для склейки нужно минимум два видеофайла.")
            files = [
                validate_media_file(path, VIDEO_EXTENSIONS, Path(path).name)
                for path in self.concat_files
            ]
            mode = self.concat_mode.get()
            if mode not in ("copy", "encode"):
                raise ValueError("Выберите режим склейки.")
            output_dir = self._resolve_output_dir(files[0])
            output = unique_output_path(output_dir, Path(files[0]).stem + "_concat")
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        self._run_in_thread(
            "Склейка видео…",
            lambda: self._job_concat(files, mode, output),
        )

    def _start_overlay(self) -> None:
        if not self._ensure_idle():
            return
        try:
            main = validate_media_file(
                self.overlay_main.get().strip(), VIDEO_EXTENSIONS, "основное видео"
            )
            use_media = bool(self.overlay_enable_media.get())
            text_mode = self.overlay_text_mode.get()
            use_audio = bool(self.overlay_enable_audio.get())
            if not use_media and text_mode == "none" and not use_audio:
                raise ValueError("Включите хотя бы один блок: наложение, текст/субтитры или звук.")

            media_path = ""
            scale_pct = 20.0
            position = self.overlay_pos.get()
            if use_media:
                media_path = validate_media_file(
                    self.overlay_media.get().strip(), OVERLAY_EXTENSIONS, "файл наложения"
                )
                scale_pct = float(self.overlay_scale.get())
                if not 5 <= scale_pct <= 100:
                    raise ValueError("Масштаб наложения должен быть в диапазоне 5–100%.")
                if position not in OVERLAY_POSITIONS:
                    raise ValueError("Выберите положение наложения.")

            text_value = ""
            font_size = 36
            font_color = "white"
            text_pos = "Снизу"
            srt_path = ""
            if text_mode == "text":
                text_value = self.overlay_text.get().strip()
                if not text_value:
                    raise ValueError("Введите текст надписи.")
                try:
                    font_size = int(self.overlay_fontsize.get().strip())
                except ValueError as exc:
                    raise ValueError("Размер шрифта должен быть целым числом.") from exc
                if not 8 <= font_size <= 200:
                    raise ValueError("Размер шрифта должен быть в диапазоне 8–200.")
                color_name = self.overlay_color.get()
                if color_name not in TEXT_COLORS:
                    raise ValueError("Выберите цвет текста.")
                font_color = TEXT_COLORS[color_name]
                text_pos = self.overlay_text_pos.get()
                if text_pos not in TEXT_POSITIONS:
                    raise ValueError("Выберите позицию текста.")
                if not self.font_path:
                    raise ValueError("Не найден системный шрифт для фильтра drawtext.")
            elif text_mode == "srt":
                srt_path = validate_media_file(
                    self.overlay_srt.get().strip(), SUBTITLE_EXTENSIONS, "файл субтитров"
                )
            elif text_mode != "none":
                raise ValueError("Некорректный режим текста/субтитров.")

            audio_path = ""
            if use_audio:
                audio_path = validate_media_file(
                    self.overlay_audio.get().strip(), AUDIO_EXTENSIONS, "аудиофайл"
                )

            output_dir = self._resolve_output_dir(main)
            output = unique_output_path(output_dir, Path(main).stem + "_overlay")
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return

        params = {
            "main": main,
            "media_path": media_path,
            "scale_pct": scale_pct,
            "position": position,
            "text_mode": text_mode,
            "text_value": text_value,
            "font_size": font_size,
            "font_color": font_color,
            "text_pos": text_pos,
            "srt_path": srt_path,
            "audio_path": audio_path,
            "output": output,
        }
        self._run_in_thread("Наложение и текст…", lambda: self._job_overlay(params))

    def _start_speed(self) -> None:
        if not self._ensure_idle():
            return
        try:
            path = validate_media_file(self.speed_path.get().strip(), VIDEO_EXTENSIONS, "видео для скорости")
            label = self.speed_value.get()
            if label not in SPEED_VALUES:
                raise ValueError("Выберите множитель скорости.")
            speed = float(label.replace("x", ""))
            if speed not in (0.25, 0.5, 0.75, 1.25, 1.5, 2.0, 4.0):
                raise ValueError("Недопустимый множитель скорости.")
            output_dir = self._resolve_output_dir(path)
            output = unique_output_path(output_dir, Path(path).stem + "_speed")
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        self._run_in_thread(
            "Изменение скорости…",
            lambda: self._job_speed(path, speed, output),
        )

    def _start_color(self) -> None:
        if not self._ensure_idle():
            return
        try:
            path = validate_media_file(self.color_path.get().strip(), VIDEO_EXTENSIONS, "видео для цветокоррекции")
            brightness = float(self.color_brightness.get())
            contrast = float(self.color_contrast.get())
            saturation = float(self.color_saturation.get())
            if not -0.5 <= brightness <= 0.5:
                raise ValueError("Яркость должна быть в диапазоне от -0.5 до 0.5.")
            if not 0.5 <= contrast <= 2.0:
                raise ValueError("Контраст должен быть в диапазоне от 0.5 до 2.0.")
            if not 0.0 <= saturation <= 2.0:
                raise ValueError("Насыщенность должна быть в диапазоне от 0.0 до 2.0.")
            filters = self._color_filters()
            output_dir = self._resolve_output_dir(path)
            output = unique_output_path(output_dir, Path(path).stem + "_color")
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        self._run_in_thread(
            "Цветокоррекция…",
            lambda: self._job_color(path, filters, output),
        )

    def _start_color_preview(self) -> None:
        if not self._ensure_idle():
            return
        try:
            path = validate_media_file(self.color_path.get().strip(), VIDEO_EXTENSIONS, "видео для предпросмотра")
            filters = self._color_filters()
        except ValueError as exc:
            self._show_validation_error(str(exc))
            return
        self._run_in_thread(
            "Извлечение кадра предпросмотра…",
            lambda: self._job_color_preview(path, filters),
            keep_outputs=False,
            notify_on_success=False,
        )

    # ----- Worker orchestration --------------------------------------------

    def _run_in_thread(
        self,
        status: str,
        job: Callable[[], None],
        keep_outputs: bool = True,
        notify_on_success: bool = True,
    ) -> None:
        self.cancel_requested = False
        self.current_outputs = []
        self.notify_on_success = notify_on_success
        self._set_busy(True, status)
        self._set_progress(0)
        self.log(status)

        def runner() -> None:
            error_message = None
            success_message = "Готово"
            try:
                job()
                if self.cancel_requested:
                    success_message = "Операция отменена пользователем"
                else:
                    success_message = "Операция успешно завершена"
            except Exception as exc:
                error_message = str(exc)
                self.log(f"Исключение: {exc}")
            finally:
                self._ui(
                    self._finish_job,
                    error_message,
                    success_message,
                    keep_outputs,
                    notify_on_success,
                )

        self.worker_thread = threading.Thread(target=runner, daemon=True)
        self.worker_thread.start()

    def _finish_job(
        self,
        error_message: Optional[str],
        success_message: str,
        keep_outputs: bool,
        notify_on_success: bool = True,
    ) -> None:
        cancelled = self.cancel_requested
        self.current_process = None
        if cancelled:
            self._cleanup_partial_outputs()
            self.log("Операция отменена пользователем")
            self._set_progress(0)
            self._set_busy(False, "Операция отменена пользователем")
            return
        if error_message:
            if keep_outputs:
                self._cleanup_partial_outputs()
            else:
                self._cleanup_temp_files()
            self._set_progress(0)
            self._set_busy(False, "Ошибка")
            messagebox.showerror("Ошибка", error_message)
            return
        self.current_outputs = []
        self._cleanup_temp_files()
        self._set_busy(False, success_message)
        self._set_progress(100)
        self.log(success_message)
        if notify_on_success:
            messagebox.showinfo("Готово", success_message)

    def _cancel_operation(self) -> None:
        if not self.busy:
            return
        self.cancel_requested = True
        self.log("Запрошена отмена операции…")
        proc = self.current_process
        if proc and proc.poll() is None:
            try:
                proc.terminate()
            except Exception as exc:
                self.log(f"Не удалось terminate(): {exc}")

    def _cleanup_partial_outputs(self) -> None:
        for path in list(self.current_outputs):
            try:
                if path and os.path.isfile(path):
                    os.remove(path)
                    self.log(f"Удалён частичный файл: {path}")
            except OSError as exc:
                self.log(f"Не удалось удалить частичный файл {path}: {exc}")
        self.current_outputs = []
        self._cleanup_temp_files()

    def _cleanup_temp_files(self) -> None:
        for path in list(self.temp_files):
            try:
                if path and os.path.isfile(path):
                    os.remove(path)
            except OSError:
                pass
        self.temp_files = []

    def _register_temp(self, path: str) -> str:
        self.temp_files.append(path)
        return path

    # ----- FFmpeg execution ------------------------------------------------

    def _run_ffmpeg(
        self,
        args: list[str],
        duration: Optional[float],
        output_path: Optional[str] = None,
        progress_base: float = 0.0,
        progress_span: float = 100.0,
    ) -> None:
        if not self.tools.ffmpeg:
            raise RuntimeError("ffmpeg не найден.")
        cmd = [self.tools.ffmpeg, "-hide_banner", "-y", *args]
        self.log("Команда: " + quote_cmd(cmd))
        if duration is None and output_path and Path(output_path).suffix.lower() != ".png":
            self.log("Предупреждение: длительность не определена, процент прогресса показан не будет.")
            self._ui(self._set_progress, None)

        if output_path:
            self.current_outputs.append(output_path)

        process = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            creationflags=CREATE_NO_WINDOW,
        )
        self.current_process = process
        stderr_lines: list[str] = []
        reader_error: list[BaseException] = []
        assert process.stderr is not None

        def handle_text(text: str) -> None:
            cleaned = text.strip()
            if not cleaned:
                return
            stderr_lines.append(cleaned)
            if len(stderr_lines) > 400:
                del stderr_lines[:200]
            match = PROGRESS_TIME_RE.search(cleaned)
            if match and duration and duration > 0:
                hours = int(match.group(1))
                minutes = int(match.group(2))
                seconds = float(match.group(3))
                current = hours * 3600 + minutes * 60 + seconds
                local = clamp(current / duration * 100.0, 0.0, 100.0)
                overall = progress_base + local / 100.0 * progress_span
                self._ui(self._set_progress, overall)

        def reader() -> None:
            buffer = b""
            try:
                while True:
                    chunk = process.stderr.read(256)
                    if not chunk:
                        break
                    buffer += chunk
                    while True:
                        idx_r = buffer.find(b"\r")
                        idx_n = buffer.find(b"\n")
                        indexes = [i for i in (idx_r, idx_n) if i >= 0]
                        if not indexes:
                            break
                        idx = min(indexes)
                        piece = buffer[:idx]
                        buffer = buffer[idx + 1 :]
                        handle_text(piece.decode("utf-8", errors="replace"))
                if buffer:
                    handle_text(buffer.decode("utf-8", errors="replace"))
            except Exception as exc:
                reader_error.append(exc)

        reader_thread = threading.Thread(target=reader, daemon=True)
        reader_thread.start()
        try:
            while True:
                if self.cancel_requested:
                    self._stop_process(process)
                    reader_thread.join(timeout=2)
                    raise RuntimeError("Операция отменена пользователем")
                if process.poll() is not None:
                    break
                time.sleep(0.1)
            returncode = process.wait()
            reader_thread.join(timeout=2)
        finally:
            if process.stderr:
                try:
                    process.stderr.close()
                except Exception:
                    pass
            if self.current_process is process:
                self.current_process = None

        if reader_error:
            raise RuntimeError(f"Ошибка чтения вывода FFmpeg: {reader_error[0]}")

        if self.cancel_requested:
            raise RuntimeError("Операция отменена пользователем")

        if returncode != 0:
            tail = stderr_lines[-40:]
            self.log("Ошибка FFmpeg. Последние строки журнала:")
            for line in tail:
                self.log(line)
            raise RuntimeError("Ошибка FFmpeg. Подробности в логе")

        if output_path:
            out = Path(output_path)
            if not out.is_file() or out.stat().st_size <= 0:
                self.log("FFmpeg завершился без ошибки, но выходной файл отсутствует или пуст.")
                raise RuntimeError("Ошибка FFmpeg. Подробности в логе")

        self._ui(self._set_progress, progress_base + progress_span)

    def _stop_process(self, process: subprocess.Popen) -> None:
        if process.poll() is not None:
            return
        try:
            process.terminate()
        except Exception:
            pass
        deadline = time.time() + 4.0
        while time.time() < deadline:
            if process.poll() is not None:
                return
            time.sleep(0.1)
        try:
            process.kill()
        except Exception:
            pass
        try:
            process.wait(timeout=2)
        except Exception:
            pass

    def _duration_or_none(self, path: str) -> Optional[float]:
        duration = self.tools.probe_duration(path)
        if duration is None:
            self.log(f"Предупреждение: не удалось определить длительность файла {path}")
        return duration

    # ----- Jobs ------------------------------------------------------------

    def _job_compress(
        self,
        files: list[str],
        crf: int,
        height: Optional[int],
        output_dir: str,
    ) -> None:
        total = len(files)
        for index, path in enumerate(files):
            if self.cancel_requested:
                raise RuntimeError("Операция отменена пользователем")
            output = unique_output_path(output_dir, Path(path).stem + "_compressed")
            args = ["-i", path]
            if height:
                args += ["-vf", f"scale=-2:min(ih\\,{height})"]
            args += [
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                str(crf),
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                output,
            ]
            duration = self._duration_or_none(path)
            self.log(f"Сжатие файла {index + 1} из {total}: {path}")
            self._run_ffmpeg(
                args,
                duration,
                output,
                progress_base=index / total * 100.0,
                progress_span=100.0 / total,
            )
            self.log(f"Сохранено: {output}")

    def _job_trim(
        self,
        path: str,
        start: float,
        end: float,
        mode: str,
        output: str,
    ) -> None:
        start_tc = format_seconds(start)
        end_tc = format_seconds(end)
        clip_duration = end - start
        if mode == "copy":
            args = ["-ss", start_tc, "-to", end_tc, "-i", path, "-c", "copy", output]
        else:
            args = [
                "-i",
                path,
                "-ss",
                start_tc,
                "-to",
                end_tc,
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                output,
            ]
        self._run_ffmpeg(args, clip_duration, output)
        self.log(f"Сохранено: {output}")

    def _job_concat(self, files: list[str], mode: str, output: str) -> None:
        durations = [self._duration_or_none(path) for path in files]
        total_duration = None
        if all(item is not None for item in durations):
            total_duration = float(sum(durations))  # type: ignore[arg-type]

        if mode == "copy":
            handle = tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False, encoding="utf-8"
            )
            list_file = self._register_temp(handle.name)
            try:
                for path in files:
                    posix = to_posix_path(path).replace("'", r"'\''")
                    handle.write(f"file '{posix}'\n")
            finally:
                handle.close()
            args = ["-f", "concat", "-safe", "0", "-i", list_file, "-c", "copy", output]
            self._run_ffmpeg(args, total_duration, output)
        else:
            args: list[str] = []
            filter_parts: list[str] = []
            concat_inputs: list[str] = []
            for index, path in enumerate(files):
                args += ["-i", path]
                filter_parts.append(
                    f"[{index}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
                    f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2,fps=30,setsar=1,format=yuv420p[v{index}]"
                )
                if self.tools.probe_has_audio(path):
                    filter_parts.append(
                        f"[{index}:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo[a{index}]"
                    )
                else:
                    dur = durations[index] or 0.1
                    filter_parts.append(
                        f"anullsrc=channel_layout=stereo:sample_rate=44100,atrim=duration={dur:.3f},"
                        f"asetpts=PTS-STARTPTS[a{index}]"
                    )
                concat_inputs.append(f"[v{index}][a{index}]")
            filter_parts.append(
                "".join(concat_inputs) + f"concat=n={len(files)}:v=1:a=1[v][a]"
            )
            args += [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                output,
            ]
            self._run_ffmpeg(args, total_duration, output)
        self._cleanup_temp_files()
        self.log(f"Сохранено: {output}")

    def _job_overlay(self, params: dict) -> None:
        main = params["main"]
        output = params["output"]
        args: list[str] = ["-i", main]
        next_index = 1
        overlay_index = None
        audio_index = None

        media_path = params["media_path"]
        if media_path:
            ext = Path(media_path).suffix.lower()
            if ext in IMAGE_EXTENSIONS:
                args += ["-loop", "1", "-i", media_path]
            else:
                args += ["-stream_loop", "-1", "-i", media_path]
            overlay_index = next_index
            next_index += 1

        audio_path = params["audio_path"]
        if audio_path:
            args += ["-i", audio_path]
            audio_index = next_index
            next_index += 1

        filters: list[str] = []
        current = "[0:v]"
        if overlay_index is not None:
            size = self.tools.probe_video_size(main)
            if size:
                target_w = max(2, int(size[0] * float(params["scale_pct"]) / 100.0))
                if target_w % 2:
                    target_w += 1
                scale_expr = f"{target_w}:-1"
            else:
                scale_expr = f"iw*{float(params['scale_pct']) / 100.0:.4f}:-1"
            x, y = overlay_xy(params["position"])
            filters.append(f"[{overlay_index}:v]scale={scale_expr}[ov]")
            filters.append(f"{current}[ov]overlay={x}:{y}:shortest=1[v1]")
            current = "[v1]"

        if params["text_mode"] == "text":
            font = escape_filter_path(self.font_path or "")
            text = escape_drawtext(params["text_value"])
            x, y = drawtext_xy(params["text_pos"])
            filters.append(
                f"{current}drawtext=fontfile='{font}':text='{text}':"
                f"fontsize={int(params['font_size'])}:fontcolor={params['font_color']}:"
                f"x={x}:y={y}:borderw=2:bordercolor=black@0.6[v2]"
            )
            current = "[v2]"
        elif params["text_mode"] == "srt":
            srt = escape_filter_path(params["srt_path"])
            filters.append(f"{current}subtitles='{srt}'[v2]")
            current = "[v2]"

        if filters:
            args += ["-filter_complex", ";".join(filters), "-map", current]
        else:
            args += ["-map", "0:v:0"]

        if audio_index is not None:
            args += ["-map", f"{audio_index}:a:0"]
        elif self.tools.probe_has_audio(main):
            args += ["-map", "0:a:0"]

        args += [
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
        ]
        if media_path:
            args.append("-shortest")
        elif audio_path:
            duration_limit = self.tools.probe_duration(main)
            if duration_limit:
                args += ["-t", f"{duration_limit:.3f}"]
        args.append(output)
        duration = self._duration_or_none(main)
        self._run_ffmpeg(args, duration, output)
        self.log(f"Сохранено: {output}")

    def _job_speed(self, path: str, speed: float, output: str) -> None:
        has_audio = self.tools.probe_has_audio(path)
        setpts = 1.0 / speed
        if has_audio:
            atempo = build_atempo_chain(speed)
            filter_complex = f"[0:v]setpts={setpts:.6f}*PTS[v];[0:a]{atempo}[a]"
            args = [
                "-i",
                path,
                "-filter_complex",
                filter_complex,
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                output,
            ]
        else:
            args = [
                "-i",
                path,
                "-filter:v",
                f"setpts={setpts:.6f}*PTS",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "medium",
                "-crf",
                "20",
                output,
            ]
        duration = self._duration_or_none(path)
        out_duration = duration / speed if duration else None
        self._run_ffmpeg(args, out_duration, output)
        self.log(f"Сохранено: {output}")

    def _job_color(self, path: str, filters: str, output: str) -> None:
        args = [
            "-i",
            path,
            "-vf",
            filters,
            "-c:v",
            "libx264",
            "-preset",
            "medium",
            "-crf",
            "20",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            output,
        ]
        duration = self._duration_or_none(path)
        self._run_ffmpeg(args, duration, output)
        self.log(f"Сохранено: {output}")

    def _job_color_preview(self, path: str, filters: str) -> None:
        duration = self.tools.probe_duration(path)
        midpoint = (duration / 2.0) if duration else 0.0
        fd, tmp_path = tempfile.mkstemp(suffix=".png")
        os.close(fd)
        self._register_temp(tmp_path)
        args = [
            "-ss",
            f"{midpoint:.3f}",
            "-i",
            path,
            "-vf",
            filters,
            "-frames:v",
            "1",
            tmp_path,
        ]
        self._run_ffmpeg(args, None, tmp_path)
        image = Image.open(tmp_path)
        image.load()
        preview = image.copy()
        image.close()
        self._ui(self._show_preview_image, preview)
        self._cleanup_temp_files()
        self.log("Предпросмотр кадра обновлён.")

    def _show_preview_image(self, image: Image.Image) -> None:
        max_w, max_h = 520, 320
        image.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
        ctk_image = ctk.CTkImage(light_image=image, dark_image=image, size=image.size)
        self.preview_image = ctk_image
        self.color_preview_label.configure(image=ctk_image, text="")

    def _on_close(self) -> None:
        if self.busy:
            if not messagebox.askyesno(
                "Выход",
                "Сейчас выполняется операция. Отменить её и закрыть программу?",
            ):
                return
            self._cancel_operation()
            proc = self.current_process
            if proc:
                self._stop_process(proc)
            self._cleanup_partial_outputs()
        self._cleanup_temp_files()
        self.destroy()


def main() -> None:
    app = VideoEditorApp()
    app.mainloop()


if __name__ == "__main__":
    main()
