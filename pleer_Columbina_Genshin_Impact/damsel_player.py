"""Песнь Дамселетки — фоновый плеер-шкатулка для Windows."""

from __future__ import annotations

import json
import logging
import os
import queue
import random
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)

AUDIO_EXT = {".wav", ".mp3", ".ogg", ".flac"}
SETTINGS_PATH = ROOT / "settings.json"
SINGLETON_PORT = 47291

DEFAULTS = {
    "hotkey": "ctrl+alt+c",
    "hotkey_enabled": True,
    "volume": 0.55,
    "sounds_library": "sounds/library",
    "sounds_startup": "sounds/startup",
    "startup_sound_enabled": True,
    "startup_volume": 0.22,
    "random_mode_enabled": True,
    "random_min_minutes": 1,
    "random_max_minutes": 20,
    "dont_interrupt_playback": True,
    "run_at_windows_login": True,
    "log_file": "damsel_player.log",
}


def message(text: str, title: str = "Песнь Дамселетки") -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        pass


def load_settings() -> dict:
    data = dict(DEFAULTS)
    if SETTINGS_PATH.exists():
        with SETTINGS_PATH.open(encoding="utf-8") as fh:
            raw = json.load(fh)
        for key, value in raw.items():
            if not str(key).startswith("_"):
                data[key] = value
    return data


def setup_logging(settings: dict) -> None:
    log_path = ROOT / str(settings.get("log_file") or "damsel_player.log")
    logging.basicConfig(
        filename=str(log_path),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        encoding="utf-8",
    )
    logging.getLogger().addHandler(logging.StreamHandler(sys.stdout))


def acquire_singleton() -> socket.socket | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", SINGLETON_PORT))
        sock.listen(1)
        return sock
    except OSError:
        sock.close()
        return None


def scan_audio(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    files: list[Path] = []
    for path in folder.rglob("*"):
        if path.is_file() and path.suffix.lower() in AUDIO_EXT:
            files.append(path)
    return sorted(files)


def to_pynput_hotkey(spec: str) -> str:
    parts = [p.strip().lower() for p in spec.replace("-", "+").split("+") if p.strip()]
    mapped = []
    for part in parts:
        if part in {"ctrl", "control"}:
            mapped.append("<ctrl>")
        elif part in {"alt", "option"}:
            mapped.append("<alt>")
        elif part in {"shift"}:
            mapped.append("<shift>")
        elif part in {"win", "cmd", "super", "windows"}:
            mapped.append("<cmd>")
        elif len(part) == 1:
            mapped.append(part)
        else:
            mapped.append(f"<{part}>")
    return "+".join(mapped)


def pythonw_executable() -> Path:
    current = Path(sys.executable)
    sibling = current.with_name("pythonw.exe")
    pinned = Path(r"D:\Programs\pythons\python_3.12.10\pythonw.exe")
    for candidate in (sibling, pinned, current):
        if candidate.exists():
            return candidate
    return current


def sync_windows_autostart(enabled: bool) -> None:
    startup_dir = Path(os.environ.get("APPDATA", "")) / (
        "Microsoft/Windows/Start Menu/Programs/Startup"
    )
    bat = startup_dir / "Pesn_Damseletki.bat"
    if not enabled:
        if bat.exists():
            bat.unlink()
            logging.info("Автозагрузка Windows отключена")
        return
    startup_dir.mkdir(parents=True, exist_ok=True)
    pyw = pythonw_executable()
    bat.write_text(
        "\n".join(
            [
                "@echo off",
                f'cd /d "{ROOT}"',
                f'start "" "{pyw}" "{ROOT / "damsel_player.py"}"',
                "",
            ]
        ),
        encoding="utf-8",
    )
    logging.info("Автозагрузка Windows: %s", bat)


def make_tray_icon():
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((2, 2, 62, 62), fill=(18, 32, 58, 255), outline=(168, 214, 232, 255), width=3)
    draw.ellipse((20, 38, 38, 52), fill=(226, 238, 246, 255))
    draw.rectangle((34, 14, 38, 44), fill=(226, 238, 246, 255))
    draw.polygon([(38, 14), (52, 20), (38, 26)], fill=(196, 220, 236, 255))
    return img


class AudioWorker:
    """Все вызовы pygame.mixer только из этого потока — иначе Windows может зависнуть."""

    def __init__(self) -> None:
        self.jobs: queue.Queue = queue.Queue()
        self.ready = threading.Event()
        self._error: str | None = None
        self.thread = threading.Thread(target=self._run, name="audio-worker", daemon=True)

    def start(self) -> None:
        self.thread.start()
        if not self.ready.wait(12):
            raise RuntimeError(self._error or "Не удалось запустить аудио")

    def _run(self) -> None:
        try:
            import pygame

            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=2048)
        except Exception as exc:
            self._error = str(exc)
            logging.exception("Ошибка инициализации звука")
            self.ready.set()
            return
        self.ready.set()
        while True:
            job = self.jobs.get()
            if job is None:
                try:
                    pygame.mixer.quit()
                except Exception:
                    pass
                return
            op = job[0]
            try:
                if op == "play":
                    _, path, volume, interrupt, done, result = job
                    busy = bool(pygame.mixer.music.get_busy())
                    if busy and not interrupt:
                        result["ok"] = False
                        result["skipped"] = True
                    else:
                        pygame.mixer.music.load(str(path))
                        pygame.mixer.music.set_volume(max(0.0, min(1.0, float(volume))))
                        pygame.mixer.music.play()
                        result["ok"] = True
                    done.set()
                elif op == "stop":
                    pygame.mixer.music.fadeout(400)
                    job[1].set()
                elif op == "busy":
                    job[2]["busy"] = bool(pygame.mixer.music.get_busy())
                    job[1].set()
            except Exception:
                logging.exception("Ошибка аудиокоманды %s", op)
                if op == "play":
                    job[4].set()
                elif op in {"stop", "busy"}:
                    job[1].set()

    def _call(self, job, done: threading.Event, timeout: float) -> None:
        self.jobs.put(job)
        if not done.wait(timeout):
            logging.warning("Аудиокоманда не ответила за %.1f с", timeout)

    def play(self, path: Path, volume: float, interrupt: bool) -> str:
        done = threading.Event()
        result: dict = {"ok": False}
        self._call(("play", path, volume, interrupt, done, result), done, 8)
        if result.get("skipped"):
            return "skipped"
        return "ok" if result.get("ok") else "error"

    def stop(self) -> None:
        done = threading.Event()
        self._call(("stop", done), done, 3)

    def busy(self) -> bool:
        done = threading.Event()
        result = {"busy": False}
        self._call(("busy", done, result), done, 2)
        return bool(result.get("busy"))

    def close(self) -> None:
        self.jobs.put(None)


class DamselPlayer:
    def __init__(self, settings: dict, audio: AudioWorker) -> None:
        self.settings = settings
        self.audio = audio
        self.library_dir = (ROOT / str(settings["sounds_library"])).resolve()
        self.startup_dir = (ROOT / str(settings["sounds_startup"])).resolve()
        self.library: list[Path] = []
        self.stop_event = threading.Event()
        self.random_enabled = bool(settings["random_mode_enabled"])
        self.hotkeys = None
        self.icon = None
        self._library_count = -1
        self._ensure_folders()
        self.reload_library()

    def _ensure_folders(self) -> None:
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.startup_dir.mkdir(parents=True, exist_ok=True)
        if not scan_audio(self.library_dir) and not scan_audio(self.startup_dir):
            from generate_default_sounds import generate_all

            created = generate_all(ROOT)
            logging.info("Созданы мелодии по умолчанию: %s", [p.name for p in created])

    def reload_library(self) -> None:
        self.library = scan_audio(self.library_dir)
        if len(self.library) != self._library_count:
            self._library_count = len(self.library)
            logging.info("В библиотеке %s файл(ов)", len(self.library))

    def play_path(self, path: Path, volume: float, interrupt: bool = True) -> bool:
        status = self.audio.play(path, volume, interrupt)
        if status == "ok":
            logging.info("Играет: %s", path.name)
            return True
        if status == "skipped":
            logging.info("Пропуск: уже играет музыка")
            return False
        logging.warning("Не удалось воспроизвести %s", path.name)
        return False

    def play_random(self, interrupt: bool = True) -> None:
        self.reload_library()
        if not self.library:
            logging.warning("Папка библиотеки пуста: %s", self.library_dir)
            return
        path = random.choice(self.library)
        self.play_path(path, float(self.settings["volume"]), interrupt=interrupt)

    def play_startup(self) -> None:
        if not self.settings["startup_sound_enabled"]:
            return
        files = scan_audio(self.startup_dir)
        if not files:
            logging.info("Нет startup-звука, пропуск")
            return
        self.play_path(
            random.choice(files),
            float(self.settings["startup_volume"]),
            interrupt=True,
        )

    def stop_playback(self, icon=None, item=None) -> None:
        self.audio.stop()

    def _wait(self, seconds: float) -> bool:
        """Ждёт seconds. True — пришёл сигнал остановки."""
        deadline = time.monotonic() + max(0.0, seconds)
        while not self.stop_event.is_set():
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            if self.stop_event.wait(min(1.0, left)):
                return True
        return True

    def _wait_until_idle(self, max_seconds: float = 90.0) -> None:
        deadline = time.monotonic() + max_seconds
        while self.audio.busy() and time.monotonic() < deadline:
            if self._wait(0.4):
                return

    def random_loop(self) -> None:
        logging.info("Случайный режим включён и будет работать, пока плеер запущен")
        while not self.stop_event.is_set():
            try:
                if not self.random_enabled:
                    if self._wait(1.0):
                        break
                    continue
                low = max(0.05, float(self.settings["random_min_minutes"]))
                high = max(low, float(self.settings["random_max_minutes"]))
                delay = random.uniform(low * 60.0, high * 60.0)
                logging.info("Следующий случайный трек через %.1f мин", delay / 60.0)
                if self._wait(delay):
                    break
                if not self.random_enabled:
                    continue
                if self.settings["dont_interrupt_playback"]:
                    self._wait_until_idle()
                    if self.stop_event.is_set():
                        break
                logging.info("Таймер случайного режима сработал")
                self.play_random(interrupt=True)
            except Exception:
                logging.exception("Сбой в случайном режиме, повтор через минуту")
                if self._wait(60):
                    break

    def on_hotkey(self) -> None:
        logging.info("Горячая клавиша")
        interrupt = not bool(self.settings["dont_interrupt_playback"])
        self.play_random(interrupt=interrupt)

    def start_hotkeys(self) -> None:
        if not self.settings["hotkey_enabled"]:
            return
        from pynput.keyboard import GlobalHotKeys

        combo = to_pynput_hotkey(str(self.settings["hotkey"]))
        self.hotkeys = GlobalHotKeys({combo: self.on_hotkey})
        self.hotkeys.start()
        logging.info("Хоткей: %s (%s)", self.settings["hotkey"], combo)

    def quit(self, icon=None, item=None) -> None:
        self.stop_event.set()
        self.stop_playback()
        if self.hotkeys is not None:
            try:
                self.hotkeys.stop()
            except Exception:
                pass
        if self.icon is not None:
            self.icon.stop()

    def toggle_random(self, icon=None, item=None) -> None:
        self.random_enabled = not self.random_enabled
        logging.info("Случайный режим: %s", self.random_enabled)
        if self.icon is not None:
            self.icon.update_menu()

    def open_sounds(self, icon=None, item=None) -> None:
        os.startfile(self.library_dir)

    def random_label(self, item=None) -> str:
        state = "вкл" if self.random_enabled else "выкл"
        return f"Случайный режим: {state}"

    def run_tray(self) -> None:
        import pystray
        from pystray import MenuItem as Item

        menu = pystray.Menu(
            Item("Играть случайный трек", lambda *_: self.play_random(interrupt=True)),
            Item("Остановить", self.stop_playback),
            Item(self.random_label, self.toggle_random),
            Item("Открыть папку со звуками", self.open_sounds),
            Item("Выход", self.quit),
        )
        self.icon = pystray.Icon(
            "pesn_damseletki",
            make_tray_icon(),
            "Песнь Дамселетки",
            menu,
        )
        self.icon.run()


def main() -> int:
    settings = load_settings()
    setup_logging(settings)
    lock = acquire_singleton()
    if lock is None:
        message("Плеер уже запущен.\nИщите иконку в трее рядом с часами.")
        return 0

    audio = AudioWorker()
    try:
        audio.start()
    except Exception:
        message("Не удалось запустить звук.\nЗапустите start.bat ещё раз.")
        lock.close()
        return 1

    player = DamselPlayer(settings, audio)
    sync_windows_autostart(bool(settings["run_at_windows_login"]))
    player.play_startup()
    player.start_hotkeys()
    threading.Thread(target=player.random_loop, name="random-mode", daemon=True).start()
    logging.info("Плеер запущен")
    try:
        player.run_tray()
    finally:
        player.quit()
        audio.close()
        lock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
