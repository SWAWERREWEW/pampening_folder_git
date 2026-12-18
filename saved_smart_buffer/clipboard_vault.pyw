# -*- coding: utf-8 -*-
# Журнал буфера обмена для Windows без иконки в трее.
# Включение: start.bat. Выключение: выключить.bat.
# Пароль: задать_пароль.bat. Он нужен только для расшифровать.bat.
# зашифровать.bat закрывает открытые записи без вопроса, если пароль уже задан.
# Если пароль не задан, записи остаются текстом и расшифровка его не спрашивает.

# =============================================================================
# НАСТРОЙКИ
# Меняйте только этот блок. Пароль сюда писать не нужно: его задаёт
# задать_пароль.bat и сохраняет системная защита Windows (DPAPI).
# =============================================================================

# Папка ежедневных файлов. Относительный путь считается от папки этого скрипта.
# Можно указать и абсолютный, например r"D:\secret\clipboard".
# Не выбирайте каталог с посторонними файлами вида ГГГГ-ММ-ДД.txt или
# ГГГГ-ММ-ДД.enc: скрипт работает именно с такими именами.
DATA_DIR = "clipboard_data"

# Пауза между проверками буфера обмена, в секундах.
# Пока Windows не сообщит, что буфер изменился, сам текст не читается.
POLL_INTERVAL_SECONDS = 1.0

# Сколько минут записи могут лежать расшифрованными .txt, пока программа включена.
# Отсчёт начинается, когда записи стали текстом. Потом они снова становятся .enc,
# если пароль задан. 0 отключает таймер. зашифровать.bat и выключить.bat
# шифруют их сразу, не дожидаясь этого времени.
AUTO_REENCRYPT_AFTER_MINUTES = 15

# Если .txt открыт в редакторе и Windows не даёт его удалить,
# следующая попытка автошифрования будет через столько секунд.
AUTO_REENCRYPT_RETRY_SECONDS = 60

# Не сохранять копирование, в котором нет ни одного видимого символа.
SKIP_BLANK_CLIPBOARD = True

# Не сохранять текст длиннее этого числа символов.
# 0 снимает ограничение.
MAX_CLIPBOARD_CHARS = 400_000

# Число итераций PBKDF2-HMAC-SHA256 для нового хранилища.
# 600000 — ориентир OWASP для SHA-256. Уже созданные файлы хранят своё число.
# Больше итераций — дольше проверка пароля при расшифровке и смене пароля.
PBKDF2_ITERATIONS = 600_000

# Служебный журнал .vault.log в папке записей: старт, режим, ошибки.
# Текст буфера обмена туда не пишется.
WRITE_LOG = True

# =============================================================================
# Дальше логика программы.
# =============================================================================

import base64
import ctypes
import hmac
import os
import struct
import sys
import threading
import time
from contextlib import contextmanager
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import tkinter as tk
from tkinter import messagebox, ttk


MAGIC = b"CVLT1"
SALT_LEN = 16
KDF_RECORD_LEN = SALT_LEN + 4
SALT_FILE_NAME = ".vault.salt"
SECRET_FILE_NAME = ".vault.secret"
PID_FILE_NAME = ".vault.pid"
COMMAND_FILE_NAME = ".vault.cmd"
PART_SUFFIX = ".part"
DAY_FORMAT = "%Y-%m-%d"
INSTANCE_MUTEX_NAME = "Local\\ClipboardVault_SavedSmartBuffer"
FILE_MUTEX_NAME = "Local\\ClipboardVault_FileOp"
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5
WAIT_OBJECT_0 = 0
WAIT_ABANDONED = 0x00000080
INFINITE = 0xFFFFFFFF
CRYPTPROTECT_UI_FORBIDDEN = 0x1
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CF_TEXT = 1
CF_UNICODETEXT = 13
EXCLUDE_FORMAT_NAME = "ExcludeClipboardContentFromMonitorProcessing"
CAN_INCLUDE_FORMAT_NAME = "CanIncludeInClipboardHistory"
APP_TITLE = "Журнал буфера"
STATUS_ON_LOCKED = "Включено. Зашифровано"
STATUS_ON_OPEN = "Включено. Расшифровано"
STATUS_OFF_LOCKED = "Выключено. Зашифровано"
STATUS_OFF_OPEN = "Выключено. Расшифровано"
STATUS_NAMES = (
    STATUS_ON_LOCKED,
    STATUS_ON_OPEN,
    STATUS_OFF_LOCKED,
    STATUS_OFF_OPEN,
)

_LOG_PATH: Path | None = None
_LOG_LOCK = threading.Lock()
_LOG_LAST = {"text": "", "at": 0.0}
_DPI_READY = False
_INSTANCE_MUTEX = None

user32 = None
kernel32 = None
crypt32 = None


class DATA_BLOB(ctypes.Structure):
    _fields_ = (
        ("cbData", wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    )


def enable_dpi() -> None:
    """Чтобы окно пароля не было размытым на масштабе Windows."""
    global _DPI_READY
    if _DPI_READY:
        return
    _DPI_READY = True
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def configure_log(data_dir: Path) -> None:
    global _LOG_PATH
    _LOG_PATH = data_dir / ".vault.log"


def log(message: str) -> None:
    """Короткая служебная запись. Одинаковые строки не чаще раза в 30 секунд."""
    if not WRITE_LOG or _LOG_PATH is None:
        return
    now = time.monotonic()
    with _LOG_LOCK:
        if message == _LOG_LAST["text"] and now - _LOG_LAST["at"] < 30:
            return
        _LOG_LAST["text"] = message
        _LOG_LAST["at"] = now
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n"
        try:
            _LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(_LOG_PATH, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            pass


def console(text: str) -> None:
    try:
        print(text)
    except Exception:
        pass


def show_error(text: str, title: str = APP_TITLE) -> None:
    enable_dpi()
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    messagebox.showerror(title, text, parent=root)
    root.destroy()


def show_info(text: str, title: str = APP_TITLE) -> None:
    enable_dpi()
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    messagebox.showinfo(title, text, parent=root)
    root.destroy()


def ask_yes_no(text: str) -> bool:
    enable_dpi()
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    answer = messagebox.askyesno(APP_TITLE, text, parent=root)
    root.destroy()
    return bool(answer)


def missing_libraries(detail: str) -> None:
    show_error(
        "Не установлены библиотеки, без которых скрипт не запустится.\n\n"
        f"{detail}\n\n"
        "В папке скрипта выполните:\n"
        "py -3 -m pip install -r req.txt\n\n"
        "Либо запустите start.bat — он установит их сам."
    )


try:
    from cryptography.fernet import Fernet, InvalidToken
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
except ImportError as exc:
    missing_libraries(str(exc))
    raise SystemExit(1) from exc


def bind_winapi() -> None:
    """Привязки WinAPI с явными типами: на 64-битной Windows это обязательно."""
    global user32, kernel32, crypt32
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)

    user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    user32.RegisterClipboardFormatW.restype = wintypes.UINT
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
    user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
    user32.GetClipboardData.argtypes = [wintypes.UINT]
    user32.GetClipboardData.restype = wintypes.HANDLE
    user32.GetClipboardSequenceNumber.argtypes = []
    user32.GetClipboardSequenceNumber.restype = wintypes.DWORD

    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalSize.restype = ctypes.c_size_t
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel32.ReleaseMutex.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        wintypes.LPCWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(DATA_BLOB),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DATA_BLOB),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL


def script_dir() -> Path:
    return Path(__file__).resolve().parent


def acquire_single_instance() -> bool:
    """Второй сборщик не должен писать в те же файлы."""
    global _INSTANCE_MUTEX
    handle = kernel32.CreateMutexW(None, False, INSTANCE_MUTEX_NAME)
    already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
    if not handle or already:
        if handle:
            kernel32.CloseHandle(handle)
        return False
    _INSTANCE_MUTEX = handle
    return True


@contextmanager
def file_lock():
    """Общий мьютекс сборщика и bat-команд, пока они меняют дневные файлы."""
    handle = kernel32.CreateMutexW(None, False, FILE_MUTEX_NAME)
    if not handle:
        raise OSError("Не удалось открыть блокировку файлов")
    wait_code = kernel32.WaitForSingleObject(handle, INFINITE)
    if wait_code not in (WAIT_OBJECT_0, WAIT_ABANDONED):
        kernel32.CloseHandle(handle)
        raise OSError("Не удалось дождаться блокировки файлов")
    try:
        yield
    finally:
        kernel32.ReleaseMutex(handle)
        kernel32.CloseHandle(handle)


def clipboard_is_confidential(exclude_format_present: bool, include_in_history: int | None) -> bool:
    """
    Пароли из браузеров и менеджеров паролей помечаются Windows-форматом
    ExcludeClipboardContentFromMonitorProcessing: такой буфер нельзя читать.

    Дополнительно учитывается CanIncludeInClipboardHistory: значение DWORD 0
    тоже означает «не забирать в историю». None — формата нет, текст сохранять можно.
    """
    if exclude_format_present:
        return True
    if include_in_history is None:
        return False
    return include_in_history == 0


def resolve_data_dir() -> Path:
    raw = str(DATA_DIR).strip()
    path = Path(raw)
    if not path.is_absolute():
        path = script_dir() / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def configured_iterations() -> int:
    value = int(PBKDF2_ITERATIONS)
    if not 1 <= value <= 20_000_000:
        raise ValueError("PBKDF2_ITERATIONS вне допустимого диапазона")
    return value


def is_day_stem(stem: str) -> bool:
    try:
        datetime.strptime(stem, DAY_FORMAT)
    except ValueError:
        return False
    return True


def list_day_files(data_dir: Path, suffix: str) -> list[Path]:
    found: list[Path] = []
    if not data_dir.is_dir():
        return found
    for path in data_dir.iterdir():
        if path.is_file() and path.suffix.lower() == suffix and is_day_stem(path.stem):
            found.append(path)
    found.sort(key=lambda item: item.stem)
    return found


def cleanup_part_files(data_dir: Path) -> None:
    if not data_dir.is_dir():
        return
    for path in data_dir.glob(f"*{PART_SUFFIX}"):
        if path.is_file():
            try:
                path.unlink()
            except OSError:
                log(f"не удалось удалить временный файл {path.name}")


def atomic_write(path: Path, data: bytes) -> None:
    """Сначала полный файл рядом, затем замена."""
    temporary = path.with_name(path.name + PART_SUFFIX)
    try:
        with open(temporary, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise


def derive_fernet(password: str, salt: bytes, iterations: int) -> Fernet:
    """Пароль → ключ Fernet. Байтовая копия пароля после вывода затирается."""
    password_bytes = bytearray(password.encode("utf-8"))
    try:
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iterations,
        )
        raw = kdf.derive(bytes(password_bytes))
        return Fernet(base64.urlsafe_b64encode(raw))
    finally:
        for index in range(len(password_bytes)):
            password_bytes[index] = 0


def pack_kdf_record(salt: bytes, iterations: int) -> bytes:
    if len(salt) != SALT_LEN:
        raise ValueError("bad_salt")
    return salt + struct.pack(">I", iterations)


def unpack_kdf_record(data: bytes) -> tuple[bytes, int] | None:
    if len(data) != KDF_RECORD_LEN:
        return None
    salt = data[:SALT_LEN]
    iterations = struct.unpack(">I", data[SALT_LEN:])[0]
    if not 1 <= iterations <= 20_000_000:
        return None
    return salt, iterations


def salt_path(data_dir: Path) -> Path:
    return data_dir / SALT_FILE_NAME


def read_salt_file(data_dir: Path) -> tuple[bytes, int] | None:
    path = salt_path(data_dir)
    if not path.is_file():
        return None
    try:
        return unpack_kdf_record(path.read_bytes())
    except OSError:
        return None


def write_salt_file(data_dir: Path, salt: bytes, iterations: int) -> None:
    atomic_write(salt_path(data_dir), pack_kdf_record(salt, iterations))


def secret_path(data_dir: Path) -> Path:
    return data_dir / SECRET_FILE_NAME


def secret_exists(data_dir: Path) -> bool:
    return secret_path(data_dir).is_file()


def dpapi_protect(data: bytes) -> bytes:
    """Секрет может прочитать только текущий пользователь Windows."""
    raw = ctypes.create_string_buffer(data)
    incoming = DATA_BLOB(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_char)))
    outgoing = DATA_BLOB()
    ok = crypt32.CryptProtectData(
        ctypes.byref(incoming),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(outgoing),
    )
    if not ok:
        raise OSError(ctypes.get_last_error(), "CryptProtectData")
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel32.LocalFree(outgoing.pbData)


def dpapi_unprotect(data: bytes) -> bytes:
    raw = ctypes.create_string_buffer(data)
    incoming = DATA_BLOB(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_char)))
    outgoing = DATA_BLOB()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(incoming),
        None,
        None,
        None,
        None,
        CRYPTPROTECT_UI_FORBIDDEN,
        ctypes.byref(outgoing),
    )
    if not ok:
        raise OSError(ctypes.get_last_error(), "CryptUnprotectData")
    try:
        return ctypes.string_at(outgoing.pbData, outgoing.cbData)
    finally:
        kernel32.LocalFree(outgoing.pbData)


def save_secret(data_dir: Path, password: str) -> None:
    atomic_write(secret_path(data_dir), dpapi_protect(password.encode("utf-8")))


def load_secret_password(data_dir: Path) -> str | None:
    path = secret_path(data_dir)
    if not path.is_file():
        return None
    try:
        return dpapi_unprotect(path.read_bytes()).decode("utf-8")
    except (OSError, UnicodeError):
        log("не удалось прочитать сохранённый пароль")
        return None


def delete_secret(data_dir: Path) -> None:
    try:
        secret_path(data_dir).unlink()
    except OSError:
        pass


def passwords_match(left: str, right: str) -> bool:
    left_bytes = left.encode("utf-8")
    right_bytes = right.encode("utf-8")
    if len(left_bytes) != len(right_bytes):
        return False
    return hmac.compare_digest(left_bytes, right_bytes)


def split_enc(blob: bytes) -> tuple[bytes, int, bytes]:
    head = len(MAGIC) + SALT_LEN + 4
    if len(blob) <= head or blob[: len(MAGIC)] != MAGIC:
        raise ValueError("bad_format")
    salt = blob[len(MAGIC) : len(MAGIC) + SALT_LEN]
    iterations = struct.unpack(">I", blob[len(MAGIC) + SALT_LEN : head])[0]
    if not 1 <= iterations <= 20_000_000:
        raise ValueError("bad_format")
    return salt, iterations, blob[head:]


def seal(vault: "Vault", text: str) -> bytes:
    token = vault.fernet.encrypt(text.encode("utf-8"))
    return MAGIC + pack_kdf_record(vault.salt, vault.iterations) + token


def open_day_file(vault: "Vault", path: Path) -> str:
    salt, iterations, token = split_enc(path.read_bytes())
    if not hmac.compare_digest(salt, vault.salt) or iterations != vault.iterations:
        raise ValueError("kdf_mismatch")
    try:
        plain = vault.fernet.decrypt(token)
    except InvalidToken as exc:
        raise ValueError("bad_token") from exc
    return plain.decode("utf-8")


@dataclass
class Vault:
    data_dir: Path
    fernet: Fernet
    salt: bytes
    iterations: int


def unlock_existing(password: str, data_dir: Path) -> Vault | None:
    """None — пароль не подошёл. Исключение — ни один файл не читается."""
    files = list_day_files(data_dir, ".enc")
    if not files:
        raise FileNotFoundError(data_dir)
    groups: dict[tuple[bytes, int], list[bytes]] = {}
    for path in files:
        try:
            salt, iterations, token = split_enc(path.read_bytes())
        except (OSError, ValueError):
            continue
        groups.setdefault((salt, iterations), []).append(token)
    if not groups:
        raise ValueError("bad_format")
    for (salt, iterations), tokens in groups.items():
        fernet = derive_fernet(password, salt, iterations)
        ordered = sorted(tokens, key=len)
        probes = [ordered[0]]
        if ordered[-1] is not ordered[0]:
            probes.append(ordered[-1])
        for token in probes:
            try:
                fernet.decrypt(token)
            except InvalidToken:
                continue
            write_salt_file(data_dir, salt, iterations)
            return Vault(data_dir, fernet, salt, iterations)
    return None


def create_vault(password: str, data_dir: Path) -> Vault:
    existing = read_salt_file(data_dir)
    if existing is None:
        salt = os.urandom(SALT_LEN)
        iterations = configured_iterations()
        write_salt_file(data_dir, salt, iterations)
    else:
        salt, iterations = existing
    fernet = derive_fernet(password, salt, iterations)
    return Vault(data_dir, fernet, salt, iterations)


def load_vault_silent(data_dir: Path) -> Vault | None:
    """Ключ из сохранённого секрета, без окна. None — пароль не задан или не подходит."""
    password = load_secret_password(data_dir)
    if password is None:
        return None
    try:
        if list_day_files(data_dir, ".enc"):
            return unlock_existing(password, data_dir)
        return create_vault(password, data_dir)
    finally:
        password = ""


def format_entry(text: str, moment: datetime) -> str:
    body = text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    return f"[{moment:%H:%M:%S}]\n{body}\n"


def combine_text(existing: str, extra: str) -> str:
    """Склеивает уже сохранённый день и более поздний текст без потери обоих."""
    base = existing.strip("\n")
    added = extra.strip("\n")
    if not base:
        merged = added
    elif not added or added == base or base.endswith(added):
        merged = base
    elif added.startswith(base):
        merged = added
    else:
        merged = base + "\n\n" + added
    if not merged:
        return ""
    return merged + "\n"


def append_clipboard_text(vault: Vault, text: str, moment: datetime | None = None) -> None:
    """Читает .enc текущего дня в память, дописывает запись и шифрует обратно."""
    moment = moment or datetime.now()
    path = vault.data_dir / f"{moment.strftime(DAY_FORMAT)}.enc"
    current = ""
    if path.is_file():
        current = open_day_file(vault, path)
    block = format_entry(text, moment)
    if current:
        if not current.endswith("\n"):
            current += "\n"
        merged = current + "\n" + block
    else:
        merged = block
    atomic_write(path, seal(vault, merged))


def append_plain_text(data_dir: Path, text: str, moment: datetime | None = None) -> None:
    """Дописывает дневной .txt, когда пароль не задан или записи расшифрованы."""
    moment = moment or datetime.now()
    path = data_dir / f"{moment.strftime(DAY_FORMAT)}.txt"
    current = ""
    if path.is_file():
        current = path.read_text(encoding="utf-8-sig")
    block = format_entry(text, moment)
    if current:
        if not current.endswith("\n"):
            current += "\n"
        merged = current + "\n" + block
    else:
        merged = block
    atomic_write(path, merged.encode("utf-8"))


def decrypt_all(vault: Vault) -> int:
    """Все дневные .enc → .txt. Уже существующий текст того же дня не выбрасывается."""
    files = list_day_files(vault.data_dir, ".enc")
    decoded: list[tuple[Path, str]] = []
    for enc in files:
        text = open_day_file(vault, enc)
        txt = enc.with_suffix(".txt")
        if txt.is_file():
            try:
                text = combine_text(text, txt.read_text(encoding="utf-8-sig"))
            except (OSError, UnicodeError):
                pass
        decoded.append((enc, text))
    written: list[tuple[Path, Path]] = []
    try:
        for enc, text in decoded:
            txt = enc.with_suffix(".txt")
            atomic_write(txt, text.encode("utf-8"))
            written.append((enc, txt))
    except Exception:
        for enc, txt in written:
            if enc.exists():
                try:
                    txt.unlink()
                except OSError:
                    pass
        raise
    for enc, _txt in written:
        try:
            enc.unlink()
        except OSError:
            log(f"не удалось удалить {enc.name} после расшифровки")
    return len(decoded)


def seal_plaintext(vault: Vault) -> list[str]:
    """Дневные .txt снова становятся .enc. Если рядом есть .enc, тексты склеиваются."""
    failed: list[str] = []
    for txt in list_day_files(vault.data_dir, ".txt"):
        enc = txt.with_suffix(".enc")
        try:
            extra = txt.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            failed.append(txt.name)
            continue
        try:
            base = open_day_file(vault, enc) if enc.is_file() else ""
        except (OSError, ValueError):
            failed.append(txt.name)
            continue
        try:
            atomic_write(enc, seal(vault, combine_text(base, extra)))
        except OSError:
            failed.append(txt.name)
            continue
        try:
            txt.unlink()
        except OSError:
            failed.append(txt.name)
    return failed


def plaintext_left(data_dir: Path) -> bool:
    return bool(list_day_files(data_dir, ".txt"))


def records_encrypted(data_dir: Path) -> bool:
    """Без заданного пароля состояние всегда «Расшифровано»."""
    if not secret_exists(data_dir):
        return False
    return not plaintext_left(data_dir)


def write_status(running: bool, encrypted: bool, folder: Path | None = None) -> None:
    """Один txt рядом со скриптом: имя и текст равны текущему состоянию."""
    if running and encrypted:
        text = STATUS_ON_LOCKED
    elif running:
        text = STATUS_ON_OPEN
    elif encrypted:
        text = STATUS_OFF_LOCKED
    else:
        text = STATUS_OFF_OPEN
    folder = folder or script_dir()
    target = folder / f"{text}.txt"
    others_present = False
    for name in STATUS_NAMES:
        if name == text:
            continue
        other = folder / f"{name}.txt"
        if other.exists():
            others_present = True
            try:
                other.unlink()
            except OSError:
                log(f"не удалось убрать старый статус {other.name}")
    same = False
    if target.is_file() and not others_present:
        try:
            same = target.read_text(encoding="utf-8").strip() == text
        except (OSError, UnicodeError):
            same = False
    if same:
        return
    try:
        atomic_write(target, (text + "\n").encode("utf-8"))
    except OSError:
        log("не удалось обновить файл статуса")


def refresh_status(data_dir: Path, folder: Path | None = None) -> None:
    write_status(collector_alive(data_dir), records_encrypted(data_dir), folder)


def pid_path(data_dir: Path) -> Path:
    return data_dir / PID_FILE_NAME


def command_path(data_dir: Path) -> Path:
    return data_dir / COMMAND_FILE_NAME


def read_pid(data_dir: Path) -> int | None:
    path = pid_path(data_dir)
    if not path.is_file():
        return None
    try:
        return int(path.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        return None


def pid_running(pid: int) -> bool:
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if handle:
        kernel32.CloseHandle(handle)
        return True
    return ctypes.get_last_error() == ERROR_ACCESS_DENIED


def collector_alive(data_dir: Path) -> bool:
    pid = read_pid(data_dir)
    if pid is None:
        return False
    if pid_running(pid):
        return True
    try:
        pid_path(data_dir).unlink()
    except OSError:
        pass
    return False


def write_pid(data_dir: Path) -> None:
    atomic_write(pid_path(data_dir), str(os.getpid()).encode("ascii"))


def remove_pid_if_ours(data_dir: Path) -> None:
    if read_pid(data_dir) == os.getpid():
        try:
            pid_path(data_dir).unlink()
        except OSError:
            pass


def read_command(data_dir: Path) -> str:
    path = command_path(data_dir)
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def write_command(data_dir: Path, command: str) -> None:
    atomic_write(command_path(data_dir), command.encode("ascii"))


def clear_command(data_dir: Path) -> None:
    try:
        command_path(data_dir).unlink()
    except OSError:
        pass


@contextmanager
def exclusive_files(data_dir: Path):
    """Просит сборщик не писать день, пока другая команда меняет файлы."""
    write_command(data_dir, "hold")
    try:
        with file_lock():
            yield
    finally:
        try:
            with file_lock():
                if read_command(data_dir) == "hold":
                    clear_command(data_dir)
        except OSError:
            pass


class ClipboardReader:
    """Читает буфер только после проверки флага конфиденциальности Windows."""

    def __init__(self) -> None:
        self._exclude = user32.RegisterClipboardFormatW(EXCLUDE_FORMAT_NAME)
        self._can_include = user32.RegisterClipboardFormatW(CAN_INCLUDE_FORMAT_NAME)
        if not self._exclude:
            raise OSError("Не удалось зарегистрировать формат буфера обмена Windows")
        self._last_seq = user32.GetClipboardSequenceNumber()
        self._pending_seq: int | None = None

    def commit(self) -> None:
        if self._pending_seq is not None:
            self._last_seq = self._pending_seq
            self._pending_seq = None

    def peek(self) -> str | None:
        """
        Новый обычный текст либо None.
        Конфиденциальный буфер не читается: GetClipboardData для текста не вызывается.
        """
        sequence = int(user32.GetClipboardSequenceNumber())
        if sequence == self._last_seq:
            return None
        if not self._open():
            return None
        try:
            exclude_present = bool(user32.IsClipboardFormatAvailable(self._exclude))
            include_value: int | None = None
            if self._can_include and user32.IsClipboardFormatAvailable(self._can_include):
                include_value = self._read_dword(self._can_include)
                if include_value is None:
                    include_value = 0
            if clipboard_is_confidential(exclude_present, include_value):
                self._last_seq = sequence
                self._pending_seq = None
                return None
            text = self._read_text()
        finally:
            user32.CloseClipboard()

        if text is None:
            self._last_seq = sequence
            self._pending_seq = None
            return None
        normalized = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
        if SKIP_BLANK_CLIPBOARD and not normalized.strip():
            self._last_seq = sequence
            self._pending_seq = None
            return None
        limit = int(MAX_CLIPBOARD_CHARS)
        if limit > 0 and len(normalized) > limit:
            log(f"пропущена запись длиннее {limit} символов")
            self._last_seq = sequence
            self._pending_seq = None
            return None
        self._pending_seq = sequence
        return normalized

    def _open(self) -> bool:
        for _ in range(8):
            if user32.OpenClipboard(None):
                return True
            time.sleep(0.02)
        return False

    def _read_dword(self, fmt: int) -> int | None:
        handle = user32.GetClipboardData(fmt)
        if not handle:
            return None
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return None
        try:
            size = int(kernel32.GlobalSize(handle))
            if size < 4:
                return None
            return struct.unpack("<I", ctypes.string_at(pointer, 4))[0]
        finally:
            kernel32.GlobalUnlock(handle)

    def _read_text(self) -> str | None:
        if user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            handle = user32.GetClipboardData(CF_UNICODETEXT)
            pointer = kernel32.GlobalLock(handle) if handle else None
            if pointer:
                try:
                    return ctypes.wstring_at(pointer)
                finally:
                    kernel32.GlobalUnlock(handle)
        if user32.IsClipboardFormatAvailable(CF_TEXT):
            handle = user32.GetClipboardData(CF_TEXT)
            pointer = kernel32.GlobalLock(handle) if handle else None
            if pointer:
                try:
                    return ctypes.string_at(pointer).decode("mbcs", errors="replace")
                finally:
                    kernel32.GlobalUnlock(handle)
        return None


def center_window(root: tk.Tk) -> None:
    root.update_idletasks()
    width = max(root.winfo_reqwidth(), 460)
    height = root.winfo_reqheight()
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2)
    root.geometry(f"{width}x{height}+{x}+{y}")


def ask_password(title: str, note: str, confirm: bool) -> str | None:
    """Окно пароля. None — пользователь закрыл его."""
    root = tk.Tk()
    root.title(title)
    root.resizable(False, False)
    root.attributes("-topmost", True)
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass

    frame = ttk.Frame(root, padding=16)
    frame.grid(row=0, column=0, sticky="nsew")
    ttk.Label(frame, text=title, font=("Segoe UI", 14, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w"
    )
    ttk.Label(frame, text=note, wraplength=420, justify="left").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=(8, 10)
    )
    ttk.Label(frame, text="Пароль").grid(row=2, column=0, columnspan=2, sticky="w")
    password_entry = ttk.Entry(frame, show="*", width=42, font=("Segoe UI", 11))
    password_entry.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(2, 8))
    confirm_entry: ttk.Entry | None = None
    next_row = 4
    if confirm:
        ttk.Label(frame, text="Повтор пароля").grid(row=4, column=0, columnspan=2, sticky="w")
        confirm_entry = ttk.Entry(frame, show="*", width=42, font=("Segoe UI", 11))
        confirm_entry.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        next_row = 6

    show_password = tk.BooleanVar(value=False)

    def toggle_show() -> None:
        secret_char = "" if show_password.get() else "*"
        password_entry.configure(show=secret_char)
        if confirm_entry is not None:
            confirm_entry.configure(show=secret_char)

    ttk.Checkbutton(
        frame, text="Показать пароль", variable=show_password, command=toggle_show
    ).grid(row=next_row, column=0, columnspan=2, sticky="w", pady=(0, 8))
    status = ttk.Label(frame, text="", foreground="#a04000")
    status.grid(row=next_row + 1, column=0, columnspan=2, sticky="w", pady=(0, 8))

    holder: list[str] = []

    def clear_entries() -> None:
        password_entry.delete(0, "end")
        if confirm_entry is not None:
            confirm_entry.delete(0, "end")

    def finish_cancel() -> None:
        clear_entries()
        root.destroy()

    def on_ok(_event: object = None) -> None:
        password = password_entry.get()
        repeated = confirm_entry.get() if confirm_entry is not None else password
        if not password:
            status.configure(text="Введите пароль.")
            return
        if confirm and password != repeated:
            status.configure(text="Пароли не совпадают.")
            return
        holder.append(password)
        clear_entries()
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=next_row + 2, column=0, columnspan=2, sticky="e")
    ttk.Button(buttons, text="Отмена", command=finish_cancel).grid(row=0, column=0, padx=(0, 8))
    ttk.Button(buttons, text="Продолжить", command=on_ok).grid(row=0, column=1)
    root.protocol("WM_DELETE_WINDOW", finish_cancel)
    root.bind("<Return>", on_ok)
    root.bind("<Escape>", lambda _event: finish_cancel())
    password_entry.focus_set()
    center_window(root)
    root.mainloop()
    return holder[0] if holder else None


def setup_password_dialog(has_secret: bool, has_enc: bool) -> tuple[str, str]:
    """Возвращает (save|clear|cancel, пароль)."""
    root = tk.Tk()
    root.title("Задать пароль")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    try:
        ttk.Style().theme_use("vista")
    except tk.TclError:
        pass

    if has_enc and not has_secret:
        note = (
            "Уже есть зашифрованные записи. Введите тот мастер-пароль, "
            "которым они закрыты. Он сохранится, и дальше запуск программы "
            "спрашивать его не будет."
        )
    elif has_secret:
        note = (
            "Пароль уже задан. Новый пароль заменит его, "
            "а записи будут перешифрованы. Можно и убрать пароль: "
            "тогда записи останутся текстом."
        )
    else:
        note = (
            "После сохранения расшифровка будет каждый раз спрашивать этот пароль. "
            "Пока он не задан, записи лежат текстом и расшифровка пароль не спрашивает."
        )

    frame = ttk.Frame(root, padding=16)
    frame.grid(row=0, column=0, sticky="nsew")
    ttk.Label(frame, text="Пароль журнала", font=("Segoe UI", 14, "bold")).grid(
        row=0, column=0, columnspan=2, sticky="w"
    )
    ttk.Label(frame, text=note, wraplength=440, justify="left").grid(
        row=1, column=0, columnspan=2, sticky="w", pady=(8, 10)
    )
    ttk.Label(frame, text="Пароль").grid(row=2, column=0, columnspan=2, sticky="w")
    password_entry = ttk.Entry(frame, show="*", width=44, font=("Segoe UI", 11))
    password_entry.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(2, 8))
    ttk.Label(frame, text="Повтор пароля").grid(row=4, column=0, columnspan=2, sticky="w")
    confirm_entry = ttk.Entry(frame, show="*", width=44, font=("Segoe UI", 11))
    confirm_entry.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 8))
    show_password = tk.BooleanVar(value=False)

    def toggle_show() -> None:
        secret_char = "" if show_password.get() else "*"
        password_entry.configure(show=secret_char)
        confirm_entry.configure(show=secret_char)

    ttk.Checkbutton(
        frame, text="Показать пароль", variable=show_password, command=toggle_show
    ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(0, 8))
    status = ttk.Label(frame, text="", foreground="#a04000")
    status.grid(row=7, column=0, columnspan=2, sticky="w", pady=(0, 8))
    result = {"action": "cancel", "password": ""}

    def clear_entries() -> None:
        password_entry.delete(0, "end")
        confirm_entry.delete(0, "end")

    def finish_cancel() -> None:
        clear_entries()
        root.destroy()

    def on_save() -> None:
        password = password_entry.get()
        repeated = confirm_entry.get()
        if not password:
            status.configure(text="Введите пароль.")
            return
        if password != repeated:
            status.configure(text="Пароли не совпадают.")
            return
        result["action"] = "save"
        result["password"] = password
        clear_entries()
        root.destroy()

    def on_clear() -> None:
        if not messagebox.askyesno(
            APP_TITLE,
            "Убрать пароль? Записи останутся обычным текстом.",
            parent=root,
        ):
            return
        result["action"] = "clear"
        clear_entries()
        root.destroy()

    buttons = ttk.Frame(frame)
    buttons.grid(row=8, column=0, columnspan=2, sticky="e")
    ttk.Button(buttons, text="Отмена", command=finish_cancel).grid(row=0, column=0, padx=(0, 8))
    if has_secret:
        ttk.Button(buttons, text="Убрать пароль", command=on_clear).grid(row=0, column=1, padx=(0, 8))
    ttk.Button(buttons, text="Сохранить", command=on_save).grid(row=0, column=2)
    root.protocol("WM_DELETE_WINDOW", finish_cancel)
    root.bind("<Return>", lambda _event: on_save())
    root.bind("<Escape>", lambda _event: finish_cancel())
    password_entry.focus_set()
    center_window(root)
    root.mainloop()
    return result["action"], result["password"]


def reseal_with_new_password(old_vault: Vault, password: str) -> list[str]:
    """Перешифровывает все дни новым паролем и сохраняет секрет."""
    payloads: dict[str, str] = {}
    for enc in list_day_files(old_vault.data_dir, ".enc"):
        payloads[enc.stem] = open_day_file(old_vault, enc)
    failed: list[str] = []
    for txt in list_day_files(old_vault.data_dir, ".txt"):
        try:
            extra = txt.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeError):
            failed.append(txt.name)
            continue
        payloads[txt.stem] = combine_text(payloads.get(txt.stem, ""), extra)
    if failed:
        return failed
    new_vault = Vault(
        old_vault.data_dir,
        derive_fernet(password, old_vault.salt, old_vault.iterations),
        old_vault.salt,
        old_vault.iterations,
    )
    staged: list[tuple[Path, bytes]] = []
    for stem, text in payloads.items():
        staged.append((old_vault.data_dir / f"{stem}.enc", seal(new_vault, text)))
    try:
        for path, blob in staged:
            atomic_write(path, blob)
    except OSError:
        return [path.name for path, _blob in staged] or ["записи"]
    save_secret(old_vault.data_dir, password)
    write_salt_file(old_vault.data_dir, old_vault.salt, old_vault.iterations)
    for txt in list_day_files(old_vault.data_dir, ".txt"):
        try:
            txt.unlink()
        except OSError:
            failed.append(txt.name)
    return failed


def clear_password(data_dir: Path) -> int:
    password = load_secret_password(data_dir)
    try:
        with exclusive_files(data_dir):
            if password and list_day_files(data_dir, ".enc"):
                vault = unlock_existing(password, data_dir)
                if vault is None:
                    show_error("Сохранённый пароль не открывает записи. Пароль не убран.")
                    return 1
                decrypt_all(vault)
            delete_secret(data_dir)
            refresh_status(data_dir)
    finally:
        password = ""
    show_info("Пароль убран. Записи лежат текстом, расшифровка его больше не спрашивает.")
    log("пароль убран")
    return 0


def save_password_action(data_dir: Path, password: str) -> int:
    has_secret = secret_exists(data_dir)
    has_enc = bool(list_day_files(data_dir, ".enc"))
    failed: list[str] = []
    try:
        if has_enc and not has_secret:
            vault = unlock_existing(password, data_dir)
            if vault is None:
                show_error("Этот пароль не открывает существующие записи.")
                return 1
            save_secret(data_dir, password)
            with exclusive_files(data_dir):
                failed = seal_plaintext(vault)
                refresh_status(data_dir)
        elif has_secret:
            old_password = load_secret_password(data_dir)
            if old_password is None:
                show_error("Не удалось прочитать сохранённый пароль.")
                return 1
            try:
                if has_enc:
                    old_vault = unlock_existing(old_password, data_dir)
                    if old_vault is None:
                        show_error("Сохранённый пароль не открывает записи.")
                        return 1
                else:
                    old_vault = create_vault(old_password, data_dir)
                with exclusive_files(data_dir):
                    failed = reseal_with_new_password(old_vault, password)
                    refresh_status(data_dir)
            finally:
                old_password = ""
        else:
            save_secret(data_dir, password)
            vault = create_vault(password, data_dir)
            with exclusive_files(data_dir):
                failed = seal_plaintext(vault)
                refresh_status(data_dir)
    finally:
        password = ""
    if failed:
        show_error(
            "Пароль сохранён, но часть файлов не удалось зашифровать. "
            "Закройте их в редакторе и повторите.\n\n" + ", ".join(failed)
        )
        return 1
    show_info("Пароль задан. Запуск программы его больше не спрашивает. Расшифровка спрашивает каждый раз.")
    log("пароль задан")
    return 0


def command_set_password(data_dir: Path) -> int:
    action, password = setup_password_dialog(secret_exists(data_dir), bool(list_day_files(data_dir, ".enc")))
    if action == "cancel":
        return 0
    if action == "clear":
        return clear_password(data_dir)
    return save_password_action(data_dir, password)


def command_decrypt(data_dir: Path) -> int:
    has_secret = secret_exists(data_dir)
    enc_files = list_day_files(data_dir, ".enc")
    if not has_secret and not enc_files:
        refresh_status(data_dir)
        log("расшифровка без пароля: записей в шифре нет")
        return 0

    if has_secret and enc_files:
        note = "Введите пароль журнала. Каждый запуск расшифровки спрашивает его заново."
    elif enc_files:
        note = (
            "Пароль ещё не сохранён, но есть зашифрованные записи. "
            "Введите прежний мастер-пароль: он будет сохранён и файлы откроются."
        )
    else:
        note = "Введите пароль журнала, чтобы подтвердить расшифровку."
    password = ask_password("Расшифровать записи", note, confirm=False)
    if password is None:
        return 0
    try:
        if enc_files:
            vault = unlock_existing(password, data_dir)
            if vault is None:
                show_error("Неверный пароль. Записи остались зашифрованными.")
                return 1
            if not has_secret:
                save_secret(data_dir, password)
        else:
            saved = load_secret_password(data_dir)
            if saved is None or not passwords_match(password, saved or ""):
                show_error("Неверный пароль.")
                return 1
            vault = create_vault(password, data_dir)
        had_encrypted_files = bool(list_day_files(data_dir, ".enc"))
        with exclusive_files(data_dir):
            if had_encrypted_files:
                decrypt_all(vault)
            refresh_status(data_dir)
    finally:
        password = ""
    if had_encrypted_files:
        show_info("Записи расшифрованы.")
    else:
        show_info("Пароль верный. Записи уже открыты.")
    log("записи расшифрованы")
    return 0


def command_encrypt(data_dir: Path) -> int:
    """Закрывает дневные .txt в .enc сохранённым паролем и не останавливает сбор."""
    if not secret_exists(data_dir):
        refresh_status(data_dir)
        show_info("Пароль не задан, поэтому записи остаются текстом. Сначала запустите задать_пароль.bat.")
        log("шифрование пропущено: пароль не задан")
        return 0
    if read_command(data_dir) == "stop":
        show_info("Сейчас идёт выключение. Записи зашифруются вместе с ним.")
        return 0
    with exclusive_files(data_dir):
        vault = load_vault_silent(data_dir)
        if vault is None:
            refresh_status(data_dir)
            show_error("Сохранённый пароль не открывает записи.")
            return 1
        if not plaintext_left(data_dir):
            refresh_status(data_dir)
            show_info("Записи уже зашифрованы.")
            return 0
        failed = seal_plaintext(vault)
        refresh_status(data_dir)
    if failed or plaintext_left(data_dir):
        names = ", ".join(failed) if failed else ""
        detail = f"\n\n{names}" if names else ""
        show_error("Записи не зашифрованы: закройте открытые TXT-файлы и повторите." + detail)
        log("шифрование не завершено")
        return 1
    show_info("Записи зашифрованы.")
    log("записи зашифрованы")
    return 0


def command_stop(data_dir: Path) -> int:
    if collector_alive(data_dir):
        write_command(data_dir, "stop")
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if not collector_alive(data_dir):
                refresh_status(data_dir)
                console("Журнал буфера выключен.")
                return 0
            time.sleep(0.1)
        console("Не удалось выключить журнал. Закройте открытые TXT-файлы и повторите.")
        show_error("Не удалось выключить журнал. Закройте открытые TXT-файлы и повторите.")
        return 1

    with file_lock():
        vault = load_vault_silent(data_dir)
        failed: list[str] = []
        if vault is not None:
            failed = seal_plaintext(vault)
        clear_command(data_dir)
        try:
            pid_path(data_dir).unlink()
        except OSError:
            pass
        refresh_status(data_dir)
    if failed or (secret_exists(data_dir) and plaintext_left(data_dir)):
        console("Записи не зашифрованы: закройте открытые TXT-файлы и повторите.")
        show_error("Записи не зашифрованы: закройте открытые TXT-файлы и повторите.")
        return 1
    console("Журнал буфера выключен.")
    return 0


def finish_stop_locked(data_dir: Path) -> bool:
    vault = load_vault_silent(data_dir)
    if vault is not None:
        failed = seal_plaintext(vault)
        if failed or plaintext_left(data_dir):
            clear_command(data_dir)
            refresh_status(data_dir)
            log("выключение отложено: TXT заняты")
            return False
    clear_command(data_dir)
    remove_pid_if_ours(data_dir)
    refresh_status(data_dir)
    log("сбор остановлен")
    return True


def maybe_autoseal(data_dir: Path, deadline: float | None, vault: Vault | None) -> float | None:
    minutes = float(AUTO_REENCRYPT_AFTER_MINUTES)
    if vault is None or not plaintext_left(data_dir) or minutes <= 0:
        return None
    if deadline is None:
        return time.monotonic() + minutes * 60
    if time.monotonic() < deadline:
        return deadline
    failed = seal_plaintext(vault)
    if failed or plaintext_left(data_dir):
        log("автошифрование отложено")
        retry = float(AUTO_REENCRYPT_RETRY_SECONDS)
        return time.monotonic() + (retry if retry >= 5 else 5)
    log("записи автоматически зашифрованы")
    return None


def run_collector(data_dir: Path) -> None:
    if not acquire_single_instance():
        show_error("Журнал буфера уже запущен.")
        return
    write_pid(data_dir)
    reader = ClipboardReader()
    reveal_deadline: float | None = None
    clean_exit = False
    cached_stamp: object = object()
    cached_vault: Vault | None = None

    def current_vault() -> Vault | None:
        nonlocal cached_stamp, cached_vault
        path = secret_path(data_dir)
        stamp: object
        try:
            stamp = path.stat().st_mtime if path.is_file() else None
        except OSError:
            stamp = None
        if stamp != cached_stamp:
            cached_stamp = stamp
            cached_vault = load_vault_silent(data_dir)
        return cached_vault

    log("сбор буфера запущен")
    try:
        with file_lock():
            vault = current_vault()
            if vault is not None:
                failed = seal_plaintext(vault)
                if failed:
                    reveal_deadline = time.monotonic() + max(5.0, float(AUTO_REENCRYPT_RETRY_SECONDS))
            refresh_status(data_dir)
        interval = max(0.2, float(POLL_INTERVAL_SECONDS))
        while True:
            time.sleep(interval)
            captured = reader.peek()
            with file_lock():
                command = read_command(data_dir)
                if command == "hold":
                    continue
                vault = current_vault()
                if captured is not None:
                    try:
                        if vault is not None and not plaintext_left(data_dir):
                            append_clipboard_text(vault, captured)
                        else:
                            append_plain_text(data_dir, captured)
                    except Exception:
                        log("не удалось дописать дневной файл")
                    else:
                        reader.commit()
                    captured = None
                if command == "stop":
                    clean_exit = finish_stop_locked(data_dir)
                    if clean_exit:
                        return
                    continue
                reveal_deadline = maybe_autoseal(data_dir, reveal_deadline, vault)
                refresh_status(data_dir)
    finally:
        remove_pid_if_ours(data_dir)
        if not clean_exit:
            try:
                refresh_status(data_dir)
            except Exception:
                pass
            log("сбор завершён")


def main() -> int:
    enable_dpi()
    if sys.version_info < (3, 10):
        show_error("Нужен Python 3.10 или новее.")
        return 1
    if sys.platform != "win32":
        show_error("Скрипт рассчитан на Windows.")
        return 1
    try:
        configured_iterations()
    except Exception:
        show_error("В настройках PBKDF2_ITERATIONS должно быть целое число от 1 до 20000000.")
        return 1
    bind_winapi()
    try:
        data_dir = resolve_data_dir()
    except OSError:
        show_error("Не удалось создать папку для записей. Проверьте DATA_DIR.")
        return 1
    configure_log(data_dir)
    cleanup_part_files(data_dir)
    flags = {arg for arg in sys.argv[1:] if arg.startswith("--")}
    if len(flags) > 1:
        show_error("Укажите только одну команду.")
        return 1
    if "--set-password" in flags:
        return command_set_password(data_dir)
    if "--decrypt" in flags:
        return command_decrypt(data_dir)
    if "--encrypt" in flags:
        return command_encrypt(data_dir)
    if "--stop" in flags:
        return command_stop(data_dir)
    if flags:
        show_error("Неизвестная команда. Используйте bat-файлы в папке скрипта.")
        return 1
    run_collector(data_dir)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        log("аварийное завершение")
        show_error("Программа остановилась из-за ошибки. Подробность есть в .vault.log, если журнал включён.")
        raise SystemExit(1)
