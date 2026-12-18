# pip install customtkinter cryptography
import os
import struct
import shutil
import tempfile
import threading
import ctypes
from tkinter import filedialog, messagebox
import customtkinter as ctk
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id

# Настраиваем внешний вид (тему)
ctk.set_appearance_mode("System")  # Будет подстраиваться под Windows (темная/светлая)
ctk.set_default_color_theme("green")  # Основной цвет элементов — синий

# Формат: MAGIC | salt | [nonce | ct_len(u32 BE) | ciphertext+tag]...
# Чанки потоково; временный файл кладём на диск, где хватает места.
MAGIC = b"AESGCM02"
SALT_LEN = 16
NONCE_LEN = 12
KEY_LEN = 32
CHUNK_SIZE = 8 * 1024 * 1024  # 8 MiB на чанк
CHUNK_OVERHEAD = NONCE_LEN + 4 + 16  # nonce + len + GCM-tag
# Параметры Argon2id (память в кибибайтах) — фиксированный расход ~64 MiB при выводе ключа
ARGON2_TIME_COST = 3
ARGON2_MEMORY_KIB = 64 * 1024  # 64 MiB
ARGON2_LANES = 4
FAT32_MAX_FILE = 0xFFFFFFFF  # 4 ГиБ − 1 байт


class CryptoApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # Настройки окна
        self.title("Шифровальщик файлов 🔐")
        self.geometry("520x400")
        self.resizable(False, False) # Запрещаем менять размер окна

        # Переменная для хранения пути к выбранному файлу
        self.selected_file_path = ""
        self._worker = None

        # --- Создание элементов интерфейса (Виджетов) ---

        # 1. Главный заголовок
        self.label_title = ctk.CTkLabel(self, text="Защита файлов паролем мухаха", font=ctk.CTkFont(size=20, weight="bold"))
        self.label_title.pack(pady=20)

        # 2. Кнопка выбора файла
        self.btn_select = ctk.CTkButton(self, text="Выбрать файл", command=self.select_file, fg_color="#2c3e50", hover_color="#34495e")
        self.btn_select.pack(pady=10)

        # Текст с названием выбранного файла
        self.label_file_status = ctk.CTkLabel(self, text="Файл не выбран", font=ctk.CTkFont(size=12))
        self.label_file_status.pack(pady=5)

        # 3. Поле ввода текстового пароля
        self.entry_password = ctk.CTkEntry(self, placeholder_text="Введите ваш текстовый пароль...", width=300, show="*")
        self.entry_password.pack(pady=15)

        # 4. Фрейм (контейнер) для кнопок действий, чтобы они были в один ряд
        self.button_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.button_frame.pack(pady=15)

        # Кнопка Зашифровать
        self.btn_encrypt = ctk.CTkButton(self.button_frame, text="Зашифровать 🔒", command=self.encrypt_action, fg_color="#c0392b", hover_color="#e74c3c")
        self.btn_encrypt.grid(row=0, column=0, padx=10)

        # Кнопка Расшифровать
        self.btn_decrypt = ctk.CTkButton(self.button_frame, text="Расшифровать 🔓", command=self.decrypt_action, fg_color="#27ae60", hover_color="#2ecc71")
        self.btn_decrypt.grid(row=0, column=1, padx=10)

        self.progress = ctk.CTkProgressBar(self, width=400)
        self.progress.set(0)
        self.progress.pack(pady=(10, 5))
        self.label_progress = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=11))
        self.label_progress.pack(pady=(0, 10))

    def select_file(self):
        """Открывает проводник для выбора любого файла"""
        file_path = filedialog.askopenfilename()
        if file_path:
            self.selected_file_path = file_path
            # Показываем только имя файла, а не весь длинный путь
            file_name = os.path.basename(file_path)
            size_gb = os.path.getsize(file_path) / (1024 ** 3)
            self.label_file_status.configure(
                text=f"Выбран: {file_name} ({size_gb:.2f} ГБ)",
                text_color="#3498db",
            )

    def set_busy(self, busy: bool, status: str | None = None):
        state = "disabled" if busy else "normal"
        self.btn_select.configure(state=state)
        self.btn_encrypt.configure(state=state)
        self.btn_decrypt.configure(state=state)
        self.entry_password.configure(state=state)
        if status is not None:
            self.label_file_status.configure(text=status, text_color="#e67e22" if busy else "#3498db")
        if not busy:
            self.progress.set(0)
            self.label_progress.configure(text="")

    def report_progress(self, done: int, total: int, phase: str):
        fraction = 0.0 if total <= 0 else min(1.0, done / total)
        self.progress.set(fraction)
        self.label_progress.configure(
            text=f"{phase}: {done / (1024 ** 3):.2f} / {total / (1024 ** 3):.2f} ГБ"
        )

    @staticmethod
    def free_space(path: str) -> int:
        """Свободные байты на томе, где лежит path."""
        folder = path if os.path.isdir(path) else os.path.dirname(path) or os.getcwd()
        if os.name == "nt":
            free = ctypes.c_ulonglong(0)
            ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                ctypes.c_wchar_p(os.path.abspath(folder)),
                None,
                None,
                ctypes.byref(free),
            )
            return int(free.value)
        return shutil.disk_usage(folder).free

    @staticmethod
    def encrypted_size(plain_size: int) -> int:
        if plain_size < 0:
            raise ValueError("bad_size")
        chunks = (plain_size + CHUNK_SIZE - 1) // CHUNK_SIZE if plain_size else 0
        return len(MAGIC) + SALT_LEN + plain_size + CHUNK_OVERHEAD * chunks

    def pick_temp_dir(self, needed: int, prefer_near: str) -> str:
        """Ищем каталог с достаточным свободным местом (рядом с файлом или на другом диске)."""
        candidates: list[str] = []
        near = os.path.dirname(os.path.abspath(prefer_near)) or os.getcwd()
        candidates.append(near)
        candidates.append(tempfile.gettempdir())
        if os.name == "nt":
            for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                root = f"{letter}:\\"
                if os.path.exists(root):
                    candidates.append(root)
        seen: set[str] = set()
        best_shortage = None
        for raw in candidates:
            folder = os.path.abspath(raw)
            if folder in seen:
                continue
            seen.add(folder)
            try:
                free = self.free_space(folder)
            except OSError:
                continue
            if free >= needed:
                return folder
            short = needed - free
            if best_shortage is None or short < best_shortage[0]:
                best_shortage = (short, free, folder)
        if best_shortage is None:
            raise OSError("Не удалось проверить свободное место на дисках.")
        need_gb = needed / (1024 ** 3)
        free_gb = best_shortage[1] / (1024 ** 3)
        raise OSError(
            f"Не хватает места для временного файла (~{need_gb:.2f} ГБ). "
            f"Больше всего свободно: {free_gb:.2f} ГБ. "
            f"Освободите место на любом диске и повторите."
        )

    def derive_key(self, password: str, salt: bytes) -> bytes:
        """Превращает пароль в ключ AES-256 через Argon2id"""
        kdf = Argon2id(
            salt=salt,
            length=KEY_LEN,
            iterations=ARGON2_TIME_COST,
            lanes=ARGON2_LANES,
            memory_cost=ARGON2_MEMORY_KIB,
        )
        return kdf.derive(password.encode("utf-8"))

    def _replace_with_temp(self, tmp_path: str, dest_path: str) -> None:
        """Подменяет dest файлом tmp (в т.ч. между разными дисками)."""
        dest_dir = os.path.dirname(os.path.abspath(dest_path)) or os.getcwd()
        # На целевом томе должно хватить места под результат после удаления исходника
        needed = os.path.getsize(tmp_path)
        free_after_delete = self.free_space(dest_dir) + (
            os.path.getsize(dest_path) if os.path.exists(dest_path) else 0
        )
        if free_after_delete < needed:
            raise OSError(
                f"На диске файла не хватит места для результата "
                f"(нужно ~{needed / (1024 ** 3):.2f} ГБ после замены)."
            )
        if os.path.exists(dest_path):
            os.remove(dest_path)
        shutil.move(tmp_path, dest_path)

    def encrypt_file(self, path: str, password: str, progress_cb) -> None:
        plain_size = os.path.getsize(path)
        with open(path, "rb") as probe:
            if probe.read(len(MAGIC)) == MAGIC:
                raise ValueError("already_encrypted")

        out_size = self.encrypted_size(plain_size)
        if out_size > FAT32_MAX_FILE:
            # Не запрещаем — только частая причина сбоя на флешках FAT32
            pass

        salt = os.urandom(SALT_LEN)
        progress_cb(0, plain_size, "Ключ Argon2id")
        key = self.derive_key(password, salt)
        aesgcm = AESGCM(key)

        tmp_dir = self.pick_temp_dir(out_size + (16 * 1024 * 1024), path)
        fd, tmp_path = tempfile.mkstemp(prefix=".enc_", suffix=".tmp", dir=tmp_dir)
        os.close(fd)
        try:
            processed = 0
            with open(path, "rb") as src, open(tmp_path, "wb") as dst:
                dst.write(MAGIC + salt)
                while True:
                    chunk = src.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    nonce = os.urandom(NONCE_LEN)
                    ciphertext = aesgcm.encrypt(nonce, chunk, None)
                    dst.write(nonce)
                    dst.write(struct.pack(">I", len(ciphertext)))
                    dst.write(ciphertext)
                    processed += len(chunk)
                    progress_cb(processed, plain_size, "Шифрование")
            progress_cb(plain_size, plain_size, "Замена файла")
            self._replace_with_temp(tmp_path, path)
        except Exception:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def decrypt_file(self, path: str, password: str, progress_cb) -> None:
        enc_size = os.path.getsize(path)
        # Результат чуть меньше зашифрованного; берём enc_size как верхнюю оценку места
        tmp_dir = self.pick_temp_dir(enc_size + (16 * 1024 * 1024), path)
        fd, tmp_path = tempfile.mkstemp(prefix=".dec_", suffix=".tmp", dir=tmp_dir)
        os.close(fd)
        try:
            with open(path, "rb") as src, open(tmp_path, "wb") as dst:
                magic = src.read(len(MAGIC))
                if magic != MAGIC:
                    raise ValueError("bad_format")
                salt = src.read(SALT_LEN)
                if len(salt) != SALT_LEN:
                    raise ValueError("bad_format")

                progress_cb(0, enc_size, "Ключ Argon2id")
                key = self.derive_key(password, salt)
                aesgcm = AESGCM(key)

                while True:
                    nonce = src.read(NONCE_LEN)
                    if not nonce:
                        break
                    if len(nonce) != NONCE_LEN:
                        raise ValueError("bad_format")
                    len_bytes = src.read(4)
                    if len(len_bytes) != 4:
                        raise ValueError("bad_format")
                    ct_len = struct.unpack(">I", len_bytes)[0]
                    ciphertext = src.read(ct_len)
                    if len(ciphertext) != ct_len:
                        raise ValueError("bad_format")
                    dst.write(aesgcm.decrypt(nonce, ciphertext, None))
                    progress_cb(src.tell(), enc_size, "Расшифровка")
            progress_cb(enc_size, enc_size, "Замена файла")
            self._replace_with_temp(tmp_path, path)
        except Exception:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise

    def _run_in_background(self, work, on_ok, on_err):
        if self._worker and self._worker.is_alive():
            messagebox.showwarning("Занято", "Дождитесь окончания текущей операции.")
            return

        def progress_cb(done, total, phase):
            self.after(0, lambda: self.report_progress(done, total, phase))

        def runner():
            try:
                work(progress_cb)
            except Exception as exc:
                self.after(0, lambda: on_err(exc))
            else:
                self.after(0, on_ok)

        self._worker = threading.Thread(target=runner, daemon=True)
        self._worker.start()

    def encrypt_action(self):
        """Логика кнопки Зашифровать"""
        password = self.entry_password.get()

        if not self.selected_file_path:
            messagebox.showerror("Ошибка", "Сначала выберите файл!")
            return
        if not password:
            messagebox.showerror("Ошибка", "Введите пароль!")
            return

        path = self.selected_file_path
        name = os.path.basename(path)
        out_size = self.encrypted_size(os.path.getsize(path))
        if out_size > FAT32_MAX_FILE:
            if not messagebox.askokcancel(
                "Возможна проблема",
                "После шифрования файл станет больше 4 ГБ.\n"
                "На томах FAT32 (многие флешки) такие файлы нельзя сохранить.\n"
                "Продолжить?",
            ):
                return

        self.set_busy(True, f"Шифрование: {name}…")

        def work(progress_cb):
            self.encrypt_file(path, password, progress_cb)

        def on_ok():
            self.set_busy(False)
            self.entry_password.delete(0, "end")
            size_gb = os.path.getsize(path) / (1024 ** 3)
            self.label_file_status.configure(
                text=f"Выбран: {name} ({size_gb:.2f} ГБ)",
                text_color="#3498db",
            )
            messagebox.showinfo("Успех", "Файл успешно зашифрован и превращен в защищенный код!")

        def on_err(exc: Exception):
            self.set_busy(False)
            if isinstance(exc, ValueError) and str(exc) == "already_encrypted":
                messagebox.showerror("Ошибка", "Файл уже выглядит зашифрованным этой программой!")
            else:
                messagebox.showerror("Ошибка", f"Что-то пошло не так:\n{exc}")

        self._run_in_background(work, on_ok, on_err)

    def decrypt_action(self):
        """Логика кнопки Расшифровать"""
        password = self.entry_password.get()

        if not self.selected_file_path:
            messagebox.showerror("Ошибка", "Сначала выберите файл!")
            return
        if not password:
            messagebox.showerror("Ошибка", "Введите пароль!")
            return

        path = self.selected_file_path
        name = os.path.basename(path)
        self.set_busy(True, f"Расшифровка: {name}…")

        def work(progress_cb):
            self.decrypt_file(path, password, progress_cb)

        def on_ok():
            self.set_busy(False)
            self.entry_password.delete(0, "end")
            size_gb = os.path.getsize(path) / (1024 ** 3)
            self.label_file_status.configure(
                text=f"Выбран: {name} ({size_gb:.2f} ГБ)",
                text_color="#3498db",
            )
            messagebox.showinfo("Успех", "Файл успешно расшифрован в исходный вид!")

        def on_err(exc: Exception):
            self.set_busy(False)
            if isinstance(exc, ValueError):
                messagebox.showerror("Ошибка", "Файл не в формате AES-GCM этой программы!")
            elif isinstance(exc, OSError):
                messagebox.showerror("Ошибка", str(exc))
            else:
                messagebox.showerror("Ошибка взлома", "Неверный пароль! Файл невозможно расшифровать.")

        self._run_in_background(work, on_ok, on_err)

if __name__ == "__main__":
    app = CryptoApp()
    app.mainloop()
