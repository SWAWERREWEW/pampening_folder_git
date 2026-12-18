# -*- coding: utf-8 -*-
"""Прозрачность окон Windows. Значок живёт в трее рядом с часами.

Запуск:
    pip install -r requirements.txt
    дважды щёлкните запуск.bat
    либо: pythonw air_windows.py

Левый щелчок по значку включает и выключает прозрачность.
Правый щелчок открывает меню. Пункт «Выход» обязателен:
он возвращает окнам обычный вид. Закрытие процесса через диспетчер
задач этого не делает — окна останутся прозрачными, пока их не откроют заново.

Скрипт меняет только картинку. Кнопки в окнах нажимаются как обычно.
Окна программ, запущенных от имени администратора, меняются, только если
этот скрипт тоже запущен от имени администратора.

Окно Far Manager — это консоль Windows. Она слоистая с момента создания,
и ей задаётся та же прозрачность, что браузеру и проводнику.
Современная игра в DirectX 12, Vulkan или исключительном полноэкранном режиме
выводит кадры мимо этого слоя, поэтому картинка остаётся плотной.
Это ограничение композиции Windows. Оконный режим более старых игр слой обычно принимает.
Если у игры вместо картинки появился чёрный прямоугольник, добавьте её exe
в ПРОПУСКАТЬ_ПРОЦЕССЫ. Пункт меню «Почему это окно» пишет причину по последнему
окну, в которое вы щёлкали.
"""

# =============================================================================
# НАСТРОЙКИ
# Их читают один раз при запуске. Правки в меню трея живут до пункта «Выход».
# Чтобы новое число сохранилось на следующий запуск — меняйте его здесь.
# =============================================================================

# Прозрачность окон в процентах.
# 0 — окна обычные, эффекта нет.
# 30 — лёгкая прозрачность: текст ещё читается, фон за окном уже просвечивает.
# 60 — сильная прозрачность, мелкий текст читать трудно.
# Число выше МАКСИМАЛЬНАЯ_ПРОЗРАЧНОСТЬ будет уменьшено до неё.
ПРОЗРАЧНОСТЬ = 30

# Потолок прозрачности. 100 скрипт не ставит: окно исчезло бы с экрана,
# но продолжало бы забирать щелчки мыши, и попасть в кнопку было бы нельзя.
# Практический потолок, выше которого значение всё равно не поднимется, — 95.
МАКСИМАЛЬНАЯ_ПРОЗРАЧНОСТЬ = 90

# Яркость всего экрана в процентах. Это отдельная настройка, не замена прозрачности.
# 100 — картинка как обычно, затемнения нет.
# 80 — мягко темнее, удобно вечером.
# 60 — заметно темный экран.
# Затемнение — чёрный прозрачный слой поверх изображения. Щелчки мыши сквозь него
# проходят, поэтому значок в трее и окна остаются нажимаемыми.
# Число ниже МИНИМАЛЬНАЯ_ЯРКОСТЬ будет поднято до неё, чтобы экран не стал чёрным.
ЯРКОСТЬ = 100

# Ниже этой яркости скрипт не опускается при обычных числах в ЯРКОСТЬ.
# 0 разрешает почти чёрный экран. Горячая клавиша при этом продолжает работать,
# а слой затемнения щелчки не перехватывает.
МИНИМАЛЬНАЯ_ЯРКОСТЬ = 20

# Цвет слоя затемнения: красный, зелёный, синий. Каждое число от 0 до 255.
# (0, 0, 0) — обычное нейтральное затемнение.
# Цвет читается при запуске. После изменения скрипт нужно запустить заново.
ЦВЕТ_ЗАТЕМНЕНИЯ = (0, 0, 0)

# True — как только значок появился в трее, окна сразу становятся прозрачными.
# False — в трее только значок; эффект включится левым щелчком или горячей клавишей.
ВКЛЮЧАТЬ_СРАЗУ = True

# Горячая клавиша переключения прозрачности.
# Пишите латинские буквы. На русской раскладке срабатывает та же физическая клавиша:
# ctrl+alt+t — это Ctrl+Alt и клавиша, где в латинской раскладке написано T.
# Другие примеры: "ctrl+shift+q", "alt+f8", "ctrl+alt+f9".
# Пустая строка "" отключает горячую клавишу. Занятую другой программой клавишу
# скрипт не отбирает: при неудаче останется управление из трея.
# Новая комбинация подхватывается после перезапуска скрипта.
ГОРЯЧАЯ_КЛАВИША = "ctrl+alt+t"

# Как часто искать окна, которые открылись уже после включения, в секундах.
# 0.5 — новое окно стекленеет примерно через полсекунды.
# Значение ниже 0.2 будет поднято до 0.2.
ИНТЕРВАЛ_СЕКУНДЫ = 0.5

# True — панель задач остаётся обычной, часы и значки удобно нажимать.
# False — панель задач тоже становится прозрачной.
ПРОПУСКАТЬ_ПАНЕЛЬ_ЗАДАЧ = True

# True — не трогать мелкие меню, подсказки и панели без кнопки на панели задач.
# Крупное окно (см. размеры ниже) обрабатывается даже без заголовка и без кнопки
# на панели задач: так себя помечают многие игры в режиме «без рамки».
ПРОПУСКАТЬ_СЛУЖЕБНЫЕ_ОКНА = True

# True — не трогать оверлеи: уже слоистые окна, которые пропускают щелчки насквозь,
# вырезаны цветовым ключом или рисуют себя попиксельно.
# Обычное слоистое окно при этом обрабатывается. Консоль Far как раз такая:
# Windows создаёт её с WS_EX_LAYERED и альфой 255 (полностью плотная).
НЕ_ТРОГАТЬ_УЖЕ_ПРОЗРАЧНЫЕ = True

# Окна меньше этого размера пропускаются. Ширина и высота в пикселях.
МИНИМАЛЬНАЯ_ШИРИНА = 120
МИНИМАЛЬНАЯ_ВЫСОТА = 80

# Начиная с этого размера окно уже не считается всплывающим меню.
# Без рамки и без подписи на панели задач его всё равно делают прозрачным.
КРУПНОЕ_ОКНО_ШИРИНА = 480
КРУПНОЕ_ОКНО_ВЫСОТА = 320

# Имена exe-файлов, которые остаются обычными. Регистр букв не важен.
# Скобки обязательны даже для одного имени: ["notepad.exe"]
# Пустой список [] — не пропускать программы по имени.
# Если игра или плеер чернеет, мигает или пропадает картинка — добавьте его exe сюда.
ПРОПУСКАТЬ_ПРОЦЕССЫ = []

# Дополнительные классы окон Windows, которые скрипт не трогает.
# Рабочий стол, всплывающие подсказки и само затемнение пропускаются всегда.
# Скобки обязательны: ["имя_класса"]
ПРОПУСКАТЬ_КЛАССЫ = []

# Пункты меню «Степень прозрачности». Числа — те же проценты, что у ПРОЗРАЧНОСТЬ.
СТЕПЕНИ_ПРОЗРАЧНОСТИ = (15, 30, 45, 60)

# Пункты меню «Яркость экрана». 100 — без затемнения.
УРОВНИ_ЯРКОСТИ = (100, 90, 75, 60)

# Подпись значка в трее.
НАЗВАНИЕ = "Прозрачные окна"

# True — спрятать чёрное окно консоли, если оно открылось только ради этого скрипта
# (двойной щелчок по файлу). Общее окно терминала, из которого скрипт запустили
# командой, не прячется. Текст фатальной ошибки всё равно показывается отдельным окном.
# запуск.bat открывает скрипт через pythonw, и консоль тогда не появляется.
СКРЫВАТЬ_КОНСОЛЬ = True

# =============================================================================
# Дальше служебный код. Для обычной настройки его менять не нужно.
# =============================================================================

import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass

try:
    import pystray
    import win32api
    import win32con
    import win32gui
    import win32process
    from PIL import Image, ImageDraw
except ImportError as ошибка_импорта:
    ctypes.windll.user32.MessageBoxW(
        0,
        "Не удалось загрузить библиотеки Python.\n\n"
        "Откройте командную строку в папке скрипта и выполните:\n"
        "pip install -r requirements.txt\n\n"
        f"Подробность: {ошибка_импорта}",
        "Прозрачные окна",
        0x00000010,
    )
    raise SystemExit(1) from ошибка_импорта


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

WM_HOTKEY = 0x0312
WM_NULL = 0x0000
WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
PM_REMOVE = 0x0001
QS_ALLINPUT = 0x04FF
LWA_ALPHA = 0x00000002
LWA_COLORKEY = 0x00000001
WS_EX_NOREDIRECTIONBITMAP = 0x00200000
SMTO_ABORTIFHUNG = 0x0002
ПОВТОР_НЕУДАЧИ_СЕК = 2.0
DWMWA_CLOAKED = 14
WS_EX_LAYERED = 0x00080000
GWL_EXSTYLE = -20
ERROR_ALREADY_EXISTS = 183
MOD_NOREPEAT = 0x4000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# Рабочий стол, подсказки и тень окна. Панель задач добавляется отдельно.
ВСЕГДА_ПРОПУСКАТЬ_КЛАССЫ = (
    "progman",
    "workerw",
    "tooltips_class32",
    "sysshadow",
    "airwindowsdimmer",
)

МОДИФИКАТОРЫ_КЛАВИШ = {
    "ctrl": 0x0002,
    "control": 0x0002,
    "alt": 0x0001,
    "shift": 0x0004,
    "win": 0x0008,
    "windows": 0x0008,
}


class Состояние:
    def __init__(self):
        self.lock = threading.RLock()
        self.on = False
        self.percent = 0
        self.bright = 100
        self.exit = False
        self.dirty = True

    def забрать(self):
        with self.lock:
            данные = (self.exit, self.dirty, self.on, self.percent, self.bright)
            self.dirty = False
            return данные


СОСТОЯНИЕ = Состояние()
ЗАМОК_ОКОН = threading.RLock()
ГОТОВНОСТЬ = threading.Event()
ЗНАЧОК = None
МЬЮТЕКС = None
ИД_ПОТОКА = 0
КЛАВИША_ВКЛЮЧЕНА = False
КЛАВИША_КОД = None
КЛАВИША_ОШИБКА = ""
КЛАССЫ_ПРОПУСКА = set()
ПРОЦЕССЫ_ПРОПУСКА = set()
ИЗМЕНЁННЫЕ = {}
НЕУДАЧНЫЕ = {}
ПОСЛЕДНИЙ_ФОКУС = 0
ОКНО_ЗАТЕМНЕНИЯ = None
КИСТЬ_ЗАТЕМНЕНИЯ = None
ЗАТЕМНЕНИЕ_ВИДНО = False
ЗАТЕМНЕНИЕ_АЛЬФА = None
ЗАТЕМНЕНИЕ_ПРЯМОУГОЛЬНИК = None
УВЕДОМЛЕНИЕ_ПОКАЗАНО = False
ОБРАБОТЧИК_КОНСОЛИ = None


@dataclass
class ПамятьОкна:
    стиль: int
    был_слой: bool
    цвет: int
    альфа: int
    флаги: int
    применено: int


def подготовить_вызовы():
    user32.MessageBoxW.argtypes = [
        wintypes.HWND,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.UINT,
    ]
    user32.MessageBoxW.restype = ctypes.c_int
    user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
    user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
    user32.SetProcessDPIAware.argtypes = []
    user32.SetProcessDPIAware.restype = wintypes.BOOL
    user32.RegisterHotKey.argtypes = [
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.RegisterHotKey.restype = wintypes.BOOL
    user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.UnregisterHotKey.restype = wintypes.BOOL
    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.PeekMessageW.restype = wintypes.BOOL
    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL
    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = ctypes.c_ssize_t
    user32.MsgWaitForMultipleObjects.argtypes = [
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    user32.MsgWaitForMultipleObjects.restype = wintypes.DWORD
    user32.PostThreadMessageW.argtypes = [
        wintypes.DWORD,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.PostThreadMessageW.restype = wintypes.BOOL
    user32.SetLayeredWindowAttributes.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_ubyte,
        wintypes.DWORD,
    ]
    user32.SetLayeredWindowAttributes.restype = wintypes.BOOL
    user32.GetLayeredWindowAttributes.argtypes = [
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(ctypes.c_ubyte),
        ctypes.POINTER(wintypes.DWORD),
    ]
    user32.GetLayeredWindowAttributes.restype = wintypes.BOOL
    user32.IsHungAppWindow.argtypes = [wintypes.HWND]
    user32.IsHungAppWindow.restype = wintypes.BOOL
    user32.SendMessageTimeoutW.argtypes = [
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
        wintypes.UINT,
        wintypes.UINT,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    user32.SendMessageTimeoutW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.GetCurrentThreadId.argtypes = []
    kernel32.GetCurrentThreadId.restype = wintypes.DWORD
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    kernel32.SetConsoleCtrlHandler.argtypes = [ctypes.c_void_p, wintypes.BOOL]
    kernel32.SetConsoleCtrlHandler.restype = wintypes.BOOL
    kernel32.GetConsoleWindow.argtypes = []
    kernel32.GetConsoleWindow.restype = wintypes.HWND
    kernel32.GetConsoleProcessList.argtypes = [
        ctypes.POINTER(wintypes.DWORD),
        wintypes.DWORD,
    ]
    kernel32.GetConsoleProcessList.restype = wintypes.DWORD
    user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wintypes.BOOL
    dwmapi.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


def сообщение(текст, ошибка=False):
    флаги = 0x00000010 if ошибка else 0x00000040
    флаги |= 0x00010000
    user32.MessageBoxW(None, str(текст), НАЗВАНИЕ or "Прозрачные окна", флаги)


def ограничить_целое(значение, низ, верх, имя):
    try:
        число = int(значение)
    except (TypeError, ValueError) as ошибка:
        raise ValueError(f"{имя} должно быть целым числом.") from ошибка
    return max(низ, min(верх, число))


def список_строк(значение, имя):
    if значение is None:
        return []
    if isinstance(значение, str):
        raise ValueError(
            f"{имя} записана как текст. Нужны квадратные скобки, "
            'например ["notepad.exe"].'
        )
    try:
        return [str(элемент).strip() for элемент in значение if str(элемент).strip()]
    except TypeError as ошибка:
        raise ValueError(f"{имя} должна быть списком в квадратных скобках.") from ошибка


def разобрать_клавишу(текст):
    исходный = "" if текст is None else str(текст).strip()
    if not исходный:
        return None
    части = [часть.strip().lower() for часть in исходный.split("+") if часть.strip()]
    модификаторы = MOD_NOREPEAT
    клавиша = None
    for часть in части:
        if часть in МОДИФИКАТОРЫ_КЛАВИШ:
            модификаторы |= МОДИФИКАТОРЫ_КЛАВИШ[часть]
            continue
        if часть.startswith("f") and часть[1:].isdigit():
            номер = int(часть[1:])
            if 1 <= номер <= 12:
                клавиша = 0x70 + номер - 1
                continue
        if len(часть) == 1 and часть.isascii() and часть.isalnum():
            клавиша = ord(часть.upper())
            continue
        raise ValueError(
            f"В ГОРЯЧАЯ_КЛАВИША не разобрана часть «{часть}». "
            'Пример рабочей записи: "ctrl+alt+t".'
        )
    if клавиша is None:
        raise ValueError(
            'В ГОРЯЧАЯ_КЛАВИША нет основной клавиши. Пример: "ctrl+alt+t".'
        )
    return модификаторы, клавиша


def ступени(значения, низ, верх):
    результат = []
    for значение in значения:
        число = ограничить_целое(значение, низ, верх, "Пункт меню")
        if число not in результат:
            результат.append(число)
    return tuple(результат)


def нормализовать_настройки():
    global ПРОЗРАЧНОСТЬ, ЯРКОСТЬ, ЦВЕТ_ЗАТЕМНЕНИЯ
    global МАКСИМАЛЬНАЯ_ПРОЗРАЧНОСТЬ, МИНИМАЛЬНАЯ_ЯРКОСТЬ
    global ИНТЕРВАЛ_СЕКУНДЫ, НАЗВАНИЕ, КЛАВИША_КОД
    global МИНИМАЛЬНАЯ_ШИРИНА, МИНИМАЛЬНАЯ_ВЫСОТА
    global КРУПНОЕ_ОКНО_ШИРИНА, КРУПНОЕ_ОКНО_ВЫСОТА
    global КЛАССЫ_ПРОПУСКА, ПРОЦЕССЫ_ПРОПУСКА
    global СТЕПЕНИ_ПРОЗРАЧНОСТИ, УРОВНИ_ЯРКОСТИ

    ошибки = []
    try:
        потолок = ограничить_целое(МАКСИМАЛЬНАЯ_ПРОЗРАЧНОСТЬ, 1, 95, "МАКСИМАЛЬНАЯ_ПРОЗРАЧНОСТЬ")
        МАКСИМАЛЬНАЯ_ПРОЗРАЧНОСТЬ = потолок
        ПРОЗРАЧНОСТЬ = ограничить_целое(ПРОЗРАЧНОСТЬ, 0, потолок, "ПРОЗРАЧНОСТЬ")
        пол_яркости = ограничить_целое(МИНИМАЛЬНАЯ_ЯРКОСТЬ, 0, 100, "МИНИМАЛЬНАЯ_ЯРКОСТЬ")
        МИНИМАЛЬНАЯ_ЯРКОСТЬ = пол_яркости
        ЯРКОСТЬ = ограничить_целое(ЯРКОСТЬ, пол_яркости, 100, "ЯРКОСТЬ")
        try:
            ИНТЕРВАЛ_СЕКУНДЫ = float(ИНТЕРВАЛ_СЕКУНДЫ)
        except (TypeError, ValueError) as ошибка:
            raise ValueError("ИНТЕРВАЛ_СЕКУНДЫ должен быть числом, например 0.5.") from ошибка
        if ИНТЕРВАЛ_СЕКУНДЫ < 0.2:
            ИНТЕРВАЛ_СЕКУНДЫ = 0.2
        МИНИМАЛЬНАЯ_ШИРИНА = ограничить_целое(МИНИМАЛЬНАЯ_ШИРИНА, 1, 4000, "МИНИМАЛЬНАЯ_ШИРИНА")
        МИНИМАЛЬНАЯ_ВЫСОТА = ограничить_целое(МИНИМАЛЬНАЯ_ВЫСОТА, 1, 4000, "МИНИМАЛЬНАЯ_ВЫСОТА")
        КРУПНОЕ_ОКНО_ШИРИНА = ограничить_целое(КРУПНОЕ_ОКНО_ШИРИНА, МИНИМАЛЬНАЯ_ШИРИНА, 8000, "КРУПНОЕ_ОКНО_ШИРИНА")
        КРУПНОЕ_ОКНО_ВЫСОТА = ограничить_целое(КРУПНОЕ_ОКНО_ВЫСОТА, МИНИМАЛЬНАЯ_ВЫСОТА, 8000, "КРУПНОЕ_ОКНО_ВЫСОТА")

        if (
            not isinstance(ЦВЕТ_ЗАТЕМНЕНИЯ, (tuple, list))
            or len(ЦВЕТ_ЗАТЕМНЕНИЯ) != 3
        ):
            raise ValueError("ЦВЕТ_ЗАТЕМНЕНИЯ — три числа от 0 до 255, например (0, 0, 0).")
        цвет = []
        for канал in ЦВЕТ_ЗАТЕМНЕНИЯ:
            число = ограничить_целое(канал, 0, 255, "ЦВЕТ_ЗАТЕМНЕНИЯ")
            цвет.append(число)
        ЦВЕТ_ЗАТЕМНЕНИЯ = tuple(цвет)

        процессы = список_строк(ПРОПУСКАТЬ_ПРОЦЕССЫ, "ПРОПУСКАТЬ_ПРОЦЕССЫ")
        классы = список_строк(ПРОПУСКАТЬ_КЛАССЫ, "ПРОПУСКАТЬ_КЛАССЫ")
        ПРОЦЕССЫ_ПРОПУСКА = {имя.lower() for имя in процессы}
        КЛАССЫ_ПРОПУСКА = set(ВСЕГДА_ПРОПУСКАТЬ_КЛАССЫ)
        КЛАССЫ_ПРОПУСКА.update(имя.lower() for имя in классы)
        if ПРОПУСКАТЬ_ПАНЕЛЬ_ЗАДАЧ:
            КЛАССЫ_ПРОПУСКА.add("shell_traywnd")
            КЛАССЫ_ПРОПУСКА.add("shell_secondarytraywnd")

        СТЕПЕНИ_ПРОЗРАЧНОСТИ = tuple(
            шаг for шаг in ступени(СТЕПЕНИ_ПРОЗРАЧНОСТИ, 0, потолок) if шаг > 0
        )
        УРОВНИ_ЯРКОСТИ = ступени(УРОВНИ_ЯРКОСТИ, пол_яркости, 100)
        if not НАЗВАНИЕ or not str(НАЗВАНИЕ).strip():
            НАЗВАНИЕ = "Прозрачные окна"
        else:
            НАЗВАНИЕ = str(НАЗВАНИЕ).strip()
        КЛАВИША_КОД = разобрать_клавишу(ГОРЯЧАЯ_КЛАВИША)
    except ValueError as ошибка:
        ошибки.append(str(ошибка))

    if ошибки:
        сообщение("Проверьте настройки в начале air_windows.py:\n\n" + "\n".join(ошибки), ошибка=True)
        raise SystemExit(1)

    with СОСТОЯНИЕ.lock:
        СОСТОЯНИЕ.percent = ПРОЗРАЧНОСТЬ
        СОСТОЯНИЕ.bright = ЯРКОСТЬ
        СОСТОЯНИЕ.on = bool(ВКЛЮЧАТЬ_СРАЗУ and ПРОЗРАЧНОСТЬ > 0)
        СОСТОЯНИЕ.dirty = True


def включить_dpi():
    try:
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        shcore = ctypes.WinDLL("shcore", use_last_error=True)
        shcore.SetProcessDpiAwareness.argtypes = [ctypes.c_int]
        shcore.SetProcessDpiAwareness.restype = ctypes.c_long
        if shcore.SetProcessDpiAwareness(2) == 0:
            return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def скрыть_консоль():
    if not СКРЫВАТЬ_КОНСОЛЬ:
        return
    окно = kernel32.GetConsoleWindow()
    if not окно:
        return
    процессы = (wintypes.DWORD * 16)()
    количество = int(kernel32.GetConsoleProcessList(процессы, len(процессы)))
    # 1 — консоль принадлежит только этому скрипту. Иначе это уже открытый терминал.
    if количество == 1:
        user32.ShowWindow(окно, 0)


def занять_единственный_запуск():
    global МЬЮТЕКС
    МЬЮТЕКС = kernel32.CreateMutexW(None, False, "Local\\AirWindowsTransparencyTray")
    ошибка = ctypes.get_last_error()
    if not МЬЮТЕКС:
        return True
    if ошибка == ERROR_ALREADY_EXISTS:
        сообщение(
            "Скрипт уже запущен. Значок находится в трее рядом с часами.\n"
            "Левый щелчок по нему переключает прозрачность."
        )
        return False
    return True


def разбудить():
    if ИД_ПОТОКА:
        user32.PostThreadMessageW(ИД_ПОТОКА, WM_NULL, 0, 0)


def запросить_выход(icon=None, item=None):
    with СОСТОЯНИЕ.lock:
        СОСТОЯНИЕ.exit = True
    разбудить()


def установить_обработчик_консоли():
    global ОБРАБОТЧИК_КОНСОЛИ

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.DWORD)
    def обработчик(код):
        if код in (0, 1, 2, 5, 6):
            запросить_выход()
            восстановить_все()
            return True
        return False

    ОБРАБОТЧИК_КОНСОЛИ = обработчик
    kernel32.SetConsoleCtrlHandler(обработчик, True)


def стиль_окна(hwnd):
    return int(win32gui.GetWindowLong(hwnd, GWL_EXSTYLE)) & 0xFFFFFFFF


def записать_стиль(hwnd, стиль):
    стиль &= 0xFFFFFFFF
    if стиль >= 0x80000000:
        значение = стиль - 0x100000000
    else:
        значение = стиль
    win32gui.SetWindowLong(hwnd, GWL_EXSTYLE, значение)
    win32gui.SetWindowPos(
        hwnd,
        0,
        0,
        0,
        0,
        0,
        win32con.SWP_NOMOVE
        | win32con.SWP_NOSIZE
        | win32con.SWP_NOZORDER
        | win32con.SWP_NOACTIVATE
        | win32con.SWP_FRAMECHANGED,
    )


def прочитать_слой(hwnd):
    цвет = wintypes.DWORD()
    альфа = ctypes.c_ubyte()
    флаги = wintypes.DWORD()
    if not user32.GetLayeredWindowAttributes(
        hwnd, ctypes.byref(цвет), ctypes.byref(альфа), ctypes.byref(флаги)
    ):
        return None
    return int(цвет.value), int(альфа.value) & 0xFF, int(флаги.value)


def задать_слой(hwnd, альфа, цвет=0, флаги=LWA_ALPHA):
    if not user32.SetLayeredWindowAttributes(hwnd, цвет, альфа, флаги):
        raise ctypes.WinError(ctypes.get_last_error())


def скрыто_системой(hwnd):
    значение = wintypes.DWORD()
    код = dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(значение), ctypes.sizeof(значение)
    )
    return код == 0 and значение.value != 0


def имя_процесса(pid, кэш):
    if pid in кэш:
        return кэш[pid]
    имя = ""
    дескриптор = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if дескриптор:
        try:
            размер = wintypes.DWORD(32768)
            буфер = ctypes.create_unicode_buffer(32768)
            if kernel32.QueryFullProcessImageNameW(дескриптор, 0, буфер, ctypes.byref(размер)):
                имя = os.path.basename(буфер.value)
        finally:
            kernel32.CloseHandle(дескриптор)
    кэш[pid] = имя
    return имя


def окно_зависло(hwnd):
    """True, если окну нельзя безопасно менять стиль.

    IsHungAppWindow помечает часть игр, хотя их очередь сообщений ещё жива.
    Таким окнам даётся короткий WM_NULL. Кто не ответил, пропускается:
    SetWindowLong к зависшему окну подвешивает уже этот скрипт.
    """
    try:
        if not user32.IsHungAppWindow(hwnd):
            return False
        результат = ctypes.c_size_t()
        ответ = user32.SendMessageTimeoutW(
            hwnd,
            0,
            0,
            0,
            SMTO_ABORTIFHUNG,
            120,
            ctypes.byref(результат),
        )
        return not bool(ответ)
    except Exception:
        return True


def это_оверлей(hwnd, стиль):
    if стиль & win32con.WS_EX_TRANSPARENT:
        return True
    снимок = прочитать_слой(hwnd)
    if снимок is None:
        # Попиксельное UpdateLayeredWindow. Подмена альфы ломает такое окно.
        return True
    флаги = снимок[2]
    return bool(флаги & LWA_COLORKEY) and not bool(флаги & LWA_ALPHA)


def _подходящее(hwnd, кэш_процессов, уже_наши):
    hwnd = int(hwnd)
    if not win32gui.IsWindowVisible(hwnd):
        return False
    if int(win32gui.GetAncestor(hwnd, win32con.GA_ROOT)) != hwnd:
        return False
    if окно_зависло(hwnd):
        return False
    if скрыто_системой(hwnd):
        return False

    класс = win32gui.GetClassName(hwnd).lower()
    if класс in КЛАССЫ_ПРОПУСКА:
        return False
    консоль = класс == "consolewindowclass"

    стиль = стиль_окна(hwnd)
    # Окна, которым слой включили мы сами, нужно по-прежнему обновлять.
    # Консоль Far тоже уже слоистая, но её альфа изначально 255 — её меняем.
    if (
        НЕ_ТРОГАТЬ_УЖЕ_ПРОЗРАЧНЫЕ
        and (стиль & WS_EX_LAYERED)
        and hwnd not in уже_наши
        and not консоль
        and это_оверлей(hwnd, стиль)
    ):
        return False

    свёрнуто = bool(win32gui.IsIconic(hwnd))
    ширина = высота = 0
    if not свёрнуто:
        лево, верх, право, низ = win32gui.GetWindowRect(hwnd)
        ширина = право - лево
        высота = низ - верх
        if ширина < МИНИМАЛЬНАЯ_ШИРИНА or высота < МИНИМАЛЬНАЯ_ВЫСОТА:
            return False
    крупное = ширина >= КРУПНОЕ_ОКНО_ШИРИНА and высота >= КРУПНОЕ_ОКНО_ВЫСОТА

    заголовок = win32gui.GetWindowText(hwnd)
    if ПРОПУСКАТЬ_СЛУЖЕБНЫЕ_ОКНА and not крупное and not консоль:
        служебное = bool(стиль & win32con.WS_EX_TOOLWINDOW) and not bool(
            стиль & win32con.WS_EX_APPWINDOW
        )
        if служебное:
            return False
        if not заголовок and not (стиль & win32con.WS_EX_APPWINDOW):
            return False

    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    if not pid or pid == os.getpid():
        return False
    имя = имя_процесса(pid, кэш_процессов).lower()
    if имя and имя in ПРОЦЕССЫ_ПРОПУСКА:
        return False
    return True


def подходящее_окно(hwnd, кэш_процессов, уже_наши):
    try:
        return _подходящее(hwnd, кэш_процессов, уже_наши)
    except Exception:
        return False


def найти_окна():
    найденные = []

    def собрать(hwnd, _extra):
        найденные.append(int(hwnd))
        return True

    win32gui.EnumWindows(собрать, None)
    кэш = {}
    with ЗАМОК_ОКОН:
        уже_наши = set(ИЗМЕНЁННЫЕ)
    return [hwnd for hwnd in найденные if подходящее_окно(hwnd, кэш, уже_наши)]


def альфа_из_процентов(процент):
    return int(round(255 * (100 - процент) / 100.0))


def альфа_затемнения(яркость):
    return int(round(255 * (100 - яркость) / 100.0))


def _восстановить(hwnd):
    hwnd = int(hwnd)
    память = ИЗМЕНЁННЫЕ.pop(hwnd, None)
    if память is None:
        return
    if not win32gui.IsWindow(hwnd):
        return
    try:
        if память.был_слой:
            флаги = память.флаги or LWA_ALPHA
            альфа = память.альфа if (память.флаги & LWA_ALPHA) else 255
            цвет = память.цвет if (память.флаги & LWA_COLORKEY) else 0
            задать_слой(hwnd, альфа, цвет, флаги)
        else:
            try:
                задать_слой(hwnd, 255)
            except Exception:
                pass
            текущий = стиль_окна(hwnd)
            исходный = память.стиль & ~WS_EX_LAYERED
            if текущий != исходный:
                записать_стиль(hwnd, исходный)
        win32gui.RedrawWindow(
            hwnd,
            None,
            None,
            win32con.RDW_INVALIDATE
            | win32con.RDW_ALLCHILDREN
            | win32con.RDW_UPDATENOW
            | win32con.RDW_FRAME,
        )
    except Exception:
        pass


def восстановить_все():
    with ЗАМОК_ОКОН:
        for hwnd in list(ИЗМЕНЁННЫЕ):
            _восстановить(hwnd)


def неудача_свежая(hwnd):
    момент = НЕУДАЧНЫЕ.get(hwnd)
    if момент is None:
        return False
    if time.monotonic() - момент >= ПОВТОР_НЕУДАЧИ_СЕК:
        НЕУДАЧНЫЕ.pop(hwnd, None)
        return False
    return True


def отметить_неудачу(hwnd):
    НЕУДАЧНЫЕ[hwnd] = time.monotonic()


def слой_уже_наш(hwnd, альфа):
    текущий = прочитать_слой(hwnd)
    return (
        текущий is not None
        and текущий[1] == альфа
        and bool(текущий[2] & LWA_ALPHA)
    )


def _применить(hwnd, альфа):
    hwnd = int(hwnd)
    if неудача_свежая(hwnd):
        return False
    память = ИЗМЕНЁННЫЕ.get(hwnd)
    if память is not None:
        try:
            if not память.был_слой:
                стиль = стиль_окна(hwnd)
                if not (стиль & WS_EX_LAYERED):
                    записать_стиль(hwnd, стиль | WS_EX_LAYERED)
            # Консоль и часть программ сами возвращают альфу 255. Проверяем живое значение.
            if слой_уже_наш(hwnd, альфа):
                память.применено = альфа
                return True
            задать_слой(hwnd, альфа)
        except Exception:
            отметить_неудачу(hwnd)
            return False
        память.применено = альфа
        return True

    стиль = 0
    был_слой = False
    try:
        стиль = стиль_окна(hwnd)
        был_слой = bool(стиль & WS_EX_LAYERED)
        снимок = прочитать_слой(hwnd) if был_слой else None
        if not был_слой:
            записать_стиль(hwnd, стиль | WS_EX_LAYERED)
        задать_слой(hwnd, альфа)
    except Exception:
        try:
            if not был_слой:
                записать_стиль(hwnd, стиль)
        except Exception:
            pass
        отметить_неудачу(hwnd)
        return False

    if снимок is None:
        цвет, старая_альфа, флаги = (0, 255, LWA_ALPHA) if был_слой else (0, 255, 0)
    else:
        цвет, старая_альфа, флаги = снимок
    ИЗМЕНЁННЫЕ[hwnd] = ПамятьОкна(стиль, был_слой, цвет, старая_альфа, флаги, альфа)
    return True


def синхронизировать(включено, процент, яркость):
    обновить_затемнение(яркость)
    активно = bool(включено and процент > 0)
    if not активно:
        восстановить_все()
        НЕУДАЧНЫЕ.clear()
        return 0, 0
    альфа = альфа_из_процентов(процент)
    цели = найти_окна()
    for hwnd in list(НЕУДАЧНЫЕ):
        if not win32gui.IsWindow(hwnd):
            НЕУДАЧНЫЕ.pop(hwnd, None)
    успешно = 0
    with ЗАМОК_ОКОН:
        живые = set(цели)
        for hwnd in list(ИЗМЕНЁННЫЕ):
            if hwnd not in живые or not win32gui.IsWindow(hwnd):
                _восстановить(hwnd)
        for hwnd in цели:
            if _применить(hwnd, альфа):
                успешно += 1
    return успешно, len(цели)


def оконная_процедура(hwnd, msg, wparam, lparam):
    if msg == WM_QUERYENDSESSION:
        запросить_выход()
        восстановить_все()
        return 1
    if msg == WM_ENDSESSION and wparam:
        запросить_выход()
        восстановить_все()
        return 0
    return win32gui.DefWindowProc(hwnd, msg, wparam, lparam)


def создать_затемнение():
    global ОКНО_ЗАТЕМНЕНИЯ, КИСТЬ_ЗАТЕМНЕНИЯ
    красный, зелёный, синий = ЦВЕТ_ЗАТЕМНЕНИЯ
    кисть = win32gui.CreateSolidBrush(win32api.RGB(красный, зелёный, синий))
    класс = win32gui.WNDCLASS()
    класс.hInstance = win32api.GetModuleHandle(None)
    класс.lpszClassName = "AirWindowsDimmer"
    класс.lpfnWndProc = оконная_процедура
    класс.hbrBackground = кисть
    класс.hCursor = win32gui.LoadCursor(0, win32con.IDC_ARROW)
    try:
        win32gui.RegisterClass(класс)
    except win32gui.error:
        pass
    экран = виртуальный_экран()
    if экран is None:
        КИСТЬ_ЗАТЕМНЕНИЯ = кисть
        return
    x, y, ширина, высота = экран
    стиль_расширенный = (
        win32con.WS_EX_LAYERED
        | win32con.WS_EX_TRANSPARENT
        | win32con.WS_EX_TOPMOST
        | win32con.WS_EX_TOOLWINDOW
        | win32con.WS_EX_NOACTIVATE
    )
    окно = win32gui.CreateWindowEx(
        стиль_расширенный,
        "AirWindowsDimmer",
        "AirWindowsDimmer",
        win32con.WS_POPUP,
        x,
        y,
        ширина,
        высота,
        0,
        0,
        класс.hInstance,
        None,
    )
    задать_слой(окно, 1)
    win32gui.ShowWindow(окно, win32con.SW_HIDE)
    ОКНО_ЗАТЕМНЕНИЯ = окно
    КИСТЬ_ЗАТЕМНЕНИЯ = кисть


def виртуальный_экран():
    x = win32api.GetSystemMetrics(win32con.SM_XVIRTUALSCREEN)
    y = win32api.GetSystemMetrics(win32con.SM_YVIRTUALSCREEN)
    ширина = win32api.GetSystemMetrics(win32con.SM_CXVIRTUALSCREEN)
    высота = win32api.GetSystemMetrics(win32con.SM_CYVIRTUALSCREEN)
    if ширина <= 0 or высота <= 0:
        return None
    return x, y, ширина, высота


def обновить_затемнение(яркость):
    global ЗАТЕМНЕНИЕ_ВИДНО, ЗАТЕМНЕНИЕ_АЛЬФА, ЗАТЕМНЕНИЕ_ПРЯМОУГОЛЬНИК
    окно = ОКНО_ЗАТЕМНЕНИЯ
    if not окно or not win32gui.IsWindow(окно):
        return
    if яркость >= 100:
        if ЗАТЕМНЕНИЕ_ВИДНО:
            win32gui.ShowWindow(окно, win32con.SW_HIDE)
            ЗАТЕМНЕНИЕ_ВИДНО = False
        return
    прямоугольник = виртуальный_экран()
    if прямоугольник is None:
        return
    альфа = альфа_затемнения(яркость)
    if альфа != ЗАТЕМНЕНИЕ_АЛЬФА or not ЗАТЕМНЕНИЕ_ВИДНО:
        задать_слой(окно, альфа)
        ЗАТЕМНЕНИЕ_АЛЬФА = альфа
    if (not ЗАТЕМНЕНИЕ_ВИДНО) or прямоугольник != ЗАТЕМНЕНИЕ_ПРЯМОУГОЛЬНИК:
        x, y, ширина, высота = прямоугольник
        win32gui.SetWindowPos(
            окно,
            win32con.HWND_TOPMOST,
            x,
            y,
            ширина,
            высота,
            win32con.SWP_NOACTIVATE | win32con.SWP_SHOWWINDOW,
        )
        ЗАТЕМНЕНИЕ_ПРЯМОУГОЛЬНИК = прямоугольник
        ЗАТЕМНЕНИЕ_ВИДНО = True


def убрать_затемнение():
    global ОКНО_ЗАТЕМНЕНИЯ, КИСТЬ_ЗАТЕМНЕНИЯ
    global ЗАТЕМНЕНИЕ_ВИДНО, ЗАТЕМНЕНИЕ_АЛЬФА, ЗАТЕМНЕНИЕ_ПРЯМОУГОЛЬНИК
    окно = ОКНО_ЗАТЕМНЕНИЯ
    кисть = КИСТЬ_ЗАТЕМНЕНИЯ
    ОКНО_ЗАТЕМНЕНИЯ = None
    КИСТЬ_ЗАТЕМНЕНИЯ = None
    ЗАТЕМНЕНИЕ_ВИДНО = False
    ЗАТЕМНЕНИЕ_АЛЬФА = None
    ЗАТЕМНЕНИЕ_ПРЯМОУГОЛЬНИК = None
    if окно:
        try:
            if win32gui.IsWindow(окно):
                win32gui.DestroyWindow(окно)
        except Exception:
            pass
    класс_снят = False
    try:
        win32gui.UnregisterClass("AirWindowsDimmer", win32api.GetModuleHandle(None))
        класс_снят = True
    except win32gui.error:
        pass
    # После снятия класса Windows уже освобождает кисть фона.
    # Повторное удаление даёт ошибку и не должно обрывать выход из трея.
    if кисть and not класс_снят:
        try:
            win32gui.DeleteObject(кисть)
        except win32gui.error:
            pass


def зарегистрировать_клавишу():
    global КЛАВИША_ВКЛЮЧЕНА, КЛАВИША_ОШИБКА
    if not КЛАВИША_КОД:
        return
    модификаторы, клавиша = КЛАВИША_КОД
    if user32.RegisterHotKey(None, 1, модификаторы, клавиша):
        КЛАВИША_ВКЛЮЧЕНА = True
        return
    КЛАВИША_ОШИБКА = (
        f"Клавиша {ГОРЯЧАЯ_КЛАВИША} занята другой программой. "
        "Переключение остаётся на значке в трее."
    )


def снять_клавишу():
    global КЛАВИША_ВКЛЮЧЕНА
    if КЛАВИША_ВКЛЮЧЕНА:
        user32.UnregisterHotKey(None, 1)
        КЛАВИША_ВКЛЮЧЕНА = False


def переключить_с_клавиши():
    with СОСТОЯНИЕ.lock:
        СОСТОЯНИЕ.on = not СОСТОЯНИЕ.on
        if СОСТОЯНИЕ.on and СОСТОЯНИЕ.percent <= 0:
            СОСТОЯНИЕ.percent = ПРОЗРАЧНОСТЬ if ПРОЗРАЧНОСТЬ > 0 else 30
        СОСТОЯНИЕ.dirty = True


def качать_сообщения():
    msg = wintypes.MSG()
    while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
        if msg.message == WM_HOTKEY:
            переключить_с_клавиши()
            continue
        user32.TranslateMessage(ctypes.byref(msg))
        user32.DispatchMessageW(ctypes.byref(msg))


def ждать_сообщения():
    user32.MsgWaitForMultipleObjects(0, None, False, 100, QS_ALLINPUT)


def эффект_включён(включено, процент, яркость):
    return bool((включено and процент > 0) or яркость < 100)


def текст_подсказки(включено, процент, яркость):
    части = []
    if включено and процент > 0:
        части.append(f"прозрачность {процент}%")
    else:
        части.append("прозрачность выключена")
    if яркость < 100:
        части.append(f"яркость {яркость}%")
    else:
        части.append("яркость обычная")
    текст = НАЗВАНИЕ + " — " + ", ".join(части)
    return текст[:120]


def создать_иконку(активно):
    размер = 64
    картинка = Image.new("RGBA", (размер, размер), (0, 0, 0, 0))
    рисунок = ImageDraw.Draw(картинка)
    if активно:
        задний = (176, 214, 242, 230)
        передний = (36, 122, 214, 210)
        блик = (255, 255, 255, 150)
    else:
        задний = (196, 196, 196, 230)
        передний = (120, 120, 120, 230)
        блик = (255, 255, 255, 120)
    фигура = getattr(рисунок, "rounded_rectangle", рисунок.rectangle)
    фигура((16, 6, 58, 42), 8, fill=задний)
    фигура((6, 20, 48, 58), 8, fill=передний)
    фигура((12, 26, 40, 34), 3, fill=блик)
    return картинка


ПОКАЗАННЫЙ_ВИД = None


def обновить_значок(включено, процент, яркость):
    global ПОКАЗАННЫЙ_ВИД
    if ЗНАЧОК is None:
        return
    вид = (
        эффект_включён(включено, процент, яркость),
        текст_подсказки(включено, процент, яркость),
    )
    if вид == ПОКАЗАННЫЙ_ВИД:
        return
    ПОКАЗАННЫЙ_ВИД = вид
    ЗНАЧОК.icon = создать_иконку(вид[0])
    ЗНАЧОК.title = вид[1]
    try:
        ЗНАЧОК.update_menu()
    except Exception:
        pass


def показать_уведомление(текст):
    if ЗНАЧОК is None:
        return
    try:
        ЗНАЧОК.notify(текст, НАЗВАНИЕ)
    except Exception:
        pass


def режим_прозрачности_включён():
    with СОСТОЯНИЕ.lock:
        return СОСТОЯНИЕ.on and СОСТОЯНИЕ.percent > 0


def действие_переключить(icon, item):
    with СОСТОЯНИЕ.lock:
        включить = not (СОСТОЯНИЕ.on and СОСТОЯНИЕ.percent > 0)
        СОСТОЯНИЕ.on = включить
        if включить and СОСТОЯНИЕ.percent <= 0:
            СОСТОЯНИЕ.percent = ПРОЗРАЧНОСТЬ if ПРОЗРАЧНОСТЬ > 0 else 30
        СОСТОЯНИЕ.dirty = True
    разбудить()


def действие_прозрачности(процент):
    def выполнить(icon, item):
        with СОСТОЯНИЕ.lock:
            if процент <= 0:
                СОСТОЯНИЕ.on = False
            else:
                СОСТОЯНИЕ.on = True
                СОСТОЯНИЕ.percent = процент
            СОСТОЯНИЕ.dirty = True
        разбудить()

    return выполнить


def действие_яркости(яркость):
    def выполнить(icon, item):
        with СОСТОЯНИЕ.lock:
            СОСТОЯНИЕ.bright = яркость
            СОСТОЯНИЕ.dirty = True
        разбудить()

    return выполнить


def запомнить_фокус():
    global ПОСЛЕДНИЙ_ФОКУС
    try:
        hwnd = int(win32gui.GetForegroundWindow() or 0)
    except Exception:
        return
    if not hwnd:
        return
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
    except Exception:
        return
    if pid and pid != os.getpid():
        ПОСЛЕДНИЙ_ФОКУС = hwnd


def _описание_окна(hwnd):
    hwnd = int(hwnd)
    if not win32gui.IsWindow(hwnd):
        return "Окно уже закрыто. Щёлкните по нужному окну и откройте пункт ещё раз."

    класс = win32gui.GetClassName(hwnd)
    класс_нижний = класс.lower()
    заголовок = win32gui.GetWindowText(hwnd) or "(без заголовка)"
    _, pid = win32process.GetWindowThreadProcessId(hwnd)
    имя = имя_процесса(pid, {}) or f"pid {pid}"
    стиль = стиль_окна(hwnd)
    слой = прочитать_слой(hwnd)
    прямо = win32gui.GetWindowRect(hwnd)
    ширина = прямо[2] - прямо[0]
    высота = прямо[3] - прямо[1]
    строки = [
        заголовок,
        f"Программа: {имя}",
        f"Класс окна: {класс}",
        f"Размер: {ширина}×{высота}",
    ]

    with ЗАМОК_ОКОН:
        уже_изменено = hwnd in ИЗМЕНЁННЫЕ
    if уже_изменено or (слой is not None and слой[1] < 255 and (стиль & WS_EX_LAYERED)):
        альфа = слой[1] if слой else "не прочиталась"
        строки.append(f"Альфа окна: {альфа} из 255. 255 — полностью плотная картинка.")
        if класс_нижний == "consolewindowclass":
            строки.append(
                "Это консольное окно, как у Far Manager. Прозрачность ставится его альфе. "
                "Режим Alt+Enter на весь экран консоль из этого слоя вынимает."
            )
        elif стиль & WS_EX_NOREDIRECTIONBITMAP:
            строки.append(
                "Окно рисует кадры видеокартой напрямую, без поверхности, "
                "которой Windows умеет задавать прозрачность. Картинка остаётся плотной."
            )
        else:
            строки.append(
                "Слой прозрачности поставлен: его показывают браузер, проводник, консоль и "
                "оконные программы. Игра на DirectX 12, Vulkan или в исключительном "
                "полноэкранном режиме рисует кадры мимо этого слоя, и картинка остаётся плотной."
            )
        return "\n".join(строки)

    if pid == os.getpid():
        строки.append("Это окно самого скрипта, его прозрачность не меняется.")
        return "\n".join(строки)
    if класс_нижний in КЛАССЫ_ПРОПУСКА:
        строки.append("Этот класс окна записан в пропускаемые.")
        return "\n".join(строки)
    if имя.lower() in ПРОЦЕССЫ_ПРОПУСКА:
        строки.append("Эта программа записана в ПРОПУСКАТЬ_ПРОЦЕССЫ.")
        return "\n".join(строки)
    if окно_зависло(hwnd):
        строки.append(
            "Окно не отвечает на сообщения. Скрипт его не трогает, "
            "чтобы самому не зависнуть. Так бывает у исключительного полноэкранного режима."
        )
        return "\n".join(строки)
    if скрыто_системой(hwnd):
        строки.append("Windows прячет это окно (оно свёрнуто системой), поэтому слой не ставится.")
        return "\n".join(строки)
    if (
        НЕ_ТРОГАТЬ_УЖЕ_ПРОЗРАЧНЫЕ
        and (стиль & WS_EX_LAYERED)
        and класс_нижний != "consolewindowclass"
        and это_оверлей(hwnd, стиль)
    ):
        строки.append(
            "Окно уже прозрачное само по себе: это оверлей, цветовой ключ "
            "или попиксельная слоистая картинка. Такие скрипт не подменяет, они от этого ломаются."
        )
        return "\n".join(строки)
    if ширина < МИНИМАЛЬНАЯ_ШИРИНА or высота < МИНИМАЛЬНАЯ_ВЫСОТА:
        строки.append("Окно меньше минимального размера из настроек.")
        return "\n".join(строки)
    крупное = ширина >= КРУПНОЕ_ОКНО_ШИРИНА and высота >= КРУПНОЕ_ОКНО_ВЫСОТА
    служебное = bool(стиль & win32con.WS_EX_TOOLWINDOW) and not bool(стиль & win32con.WS_EX_APPWINDOW)
    if ПРОПУСКАТЬ_СЛУЖЕБНЫЕ_ОКНА and not крупное and класс_нижний != "consolewindowclass":
        if служебное or (not win32gui.GetWindowText(hwnd) and not (стиль & win32con.WS_EX_APPWINDOW)):
            строки.append(
                "Мелкое служебное окно без нормальной кнопки на панели задач. "
                "Крупное окно без рамки скрипт всё же обрабатывает."
            )
            return "\n".join(строки)
    if not win32gui.IsWindowVisible(hwnd):
        строки.append("Окно скрыто.")
        return "\n".join(строки)
    строки.append(
        "Окно подходит под правила скрипта. Включите прозрачность и подождите около секунды. "
        "Если программа запущена от имени администратора, так же запустите и этот скрипт."
    )
    return "\n".join(строки)


def описание_окна(hwnd):
    try:
        return _описание_окна(hwnd)
    except Exception as ошибка:
        return f"Не удалось прочитать окно: {ошибка}"


def показать_причину(icon, item):
    hwnd = ПОСЛЕДНИЙ_ФОКУС
    if not hwnd:
        сообщение(
            "Сначала щёлкните по окну Far, игры или другой программы, "
            "затем снова откройте этот пункт."
        )
        return
    сообщение(описание_окна(hwnd))


def текст_состояния(_item):
    with СОСТОЯНИЕ.lock:
        if СОСТОЯНИЕ.on and СОСТОЯНИЕ.percent > 0:
            прозрачность = f"{СОСТОЯНИЕ.percent}%"
        else:
            прозрачность = "выключена"
        return f"Сейчас: прозрачность {прозрачность}, яркость {СОСТОЯНИЕ.bright}%"


def меню_значка():
    with СОСТОЯНИЕ.lock:
        процент = СОСТОЯНИЕ.percent
        яркость = СОСТОЯНИЕ.bright
        включено = СОСТОЯНИЕ.on and процент > 0

    пункты_прозрачности = [
        pystray.MenuItem(
            "Выключена",
            действие_прозрачности(0),
            checked=lambda _item: not режим_прозрачности_включён(),
            radio=True,
        )
    ]
    степени = list(СТЕПЕНИ_ПРОЗРАЧНОСТИ)
    if процент > 0 and процент not in степени:
        степени.insert(0, процент)
    for шаг in степени:
        подпись = f"{шаг}%"
        if шаг == процент and шаг not in СТЕПЕНИ_ПРОЗРАЧНОСТИ:
            подпись = f"{шаг}% — из настроек"
        пункты_прозрачности.append(
            pystray.MenuItem(
                подпись,
                действие_прозрачности(шаг),
                checked=lambda _item, шаг=шаг: (
                    режим_прозрачности_включён() and СОСТОЯНИЕ.percent == шаг
                ),
                radio=True,
            )
        )

    уровни = list(УРОВНИ_ЯРКОСТИ)
    if яркость not in уровни:
        уровни.insert(0, яркость)
    пункты_яркости = []
    for шаг in уровни:
        if шаг >= 100:
            подпись = "100% — без затемнения"
        elif шаг == яркость and шаг not in УРОВНИ_ЯРКОСТИ:
            подпись = f"{шаг}% — из настроек"
        else:
            подпись = f"{шаг}%"
        пункты_яркости.append(
            pystray.MenuItem(
                подпись,
                действие_яркости(шаг),
                checked=lambda _item, шаг=шаг: СОСТОЯНИЕ.bright == шаг,
                radio=True,
            )
        )

    if ГОРЯЧАЯ_КЛАВИША and str(ГОРЯЧАЯ_КЛАВИША).strip():
        подпись_клавиши = f"Клавиша: {ГОРЯЧАЯ_КЛАВИША}"
    else:
        подпись_клавиши = "Горячая клавиша не задана"

    return (
        pystray.MenuItem(текст_состояния, None, enabled=False),
        pystray.MenuItem(
            "Прозрачность окон",
            действие_переключить,
            checked=lambda _item: включено,
            default=True,
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Степень прозрачности", pystray.Menu(*пункты_прозрачности)),
        pystray.MenuItem("Яркость экрана", pystray.Menu(*пункты_яркости)),
        pystray.MenuItem(подпись_клавиши, None, enabled=False),
        pystray.MenuItem("Почему это окно", показать_причину),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Выход", запросить_выход),
    )


def подготовка_значка(icon):
    icon.visible = True
    ГОТОВНОСТЬ.set()


def секунды_до_автовыхода():
    предел = os.environ.get("AIR_WINDOWS_EXIT_SEC", "").strip()
    if not предел:
        return None
    try:
        секунды = float(предел)
    except ValueError:
        return None
    if секунды <= 0:
        return None
    return time.monotonic() + секунды


def цикл():
    global УВЕДОМЛЕНИЕ_ПОКАЗАНО
    последний_обход = 0.0
    предупреждение_показано = False
    момент_выхода = секунды_до_автовыхода()
    while True:
        запомнить_фокус()
        качать_сообщения()
        выход, грязно, включено, процент, яркость = СОСТОЯНИЕ.забрать()
        if выход:
            break
        if момент_выхода is not None and time.monotonic() >= момент_выхода:
            break
        сейчас = time.monotonic()
        пора = грязно or (сейчас - последний_обход) >= ИНТЕРВАЛ_СЕКУНДЫ
        if not пора:
            ждать_сообщения()
            continue
        try:
            успешно, всего = синхронизировать(включено, процент, яркость)
        except Exception as ошибка:
            if not предупреждение_показано:
                предупреждение_показано = True
                показать_уведомление(f"Ошибка обновления окон: {ошибка}")
            успешно, всего = 0, 0
        обновить_значок(включено, процент, яркость)
        последний_обход = time.monotonic()
        if КЛАВИША_ОШИБКА and not УВЕДОМЛЕНИЕ_ПОКАЗАНО:
            показать_уведомление(КЛАВИША_ОШИБКА)
            УВЕДОМЛЕНИЕ_ПОКАЗАНО = True
        elif включено and процент > 0 and успешно and not УВЕДОМЛЕНИЕ_ПОКАЗАНО:
            клавиша = ""
            if КЛАВИША_ВКЛЮЧЕНА and ГОРЯЧАЯ_КЛАВИША:
                клавиша = f" Клавиша {ГОРЯЧАЯ_КЛАВИША}."
            показать_уведомление(
                "Окна прозрачные. Левый щелчок по значку переключает режим. "
                "Пункт «Выход» возвращает обычный вид." + клавиша
            )
            УВЕДОМЛЕНИЕ_ПОКАЗАНО = True
        elif (
            включено
            and процент > 0
            and всего > 0
            and успешно == 0
            and not предупреждение_показано
        ):
            предупреждение_показано = True
            показать_уведомление(
                "Окна не изменились. Если программы запущены от имени администратора, "
                "запустите так же и этот скрипт."
            )


def поток_окон():
    global ИД_ПОТОКА
    msg = wintypes.MSG()
    user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
    ИД_ПОТОКА = int(kernel32.GetCurrentThreadId())
    try:
        зарегистрировать_клавишу()
        создать_затемнение()
        ГОТОВНОСТЬ.wait(timeout=10)
        цикл()
    finally:
        try:
            восстановить_все()
        except Exception:
            pass
        try:
            убрать_затемнение()
        except Exception:
            pass
        try:
            снять_клавишу()
        except Exception:
            pass
        if ЗНАЧОК is not None:
            try:
                ЗНАЧОК.stop()
            except Exception:
                pass


def main():
    global ЗНАЧОК
    подготовить_вызовы()
    нормализовать_настройки()
    if not занять_единственный_запуск():
        return
    включить_dpi()
    скрыть_консоль()
    установить_обработчик_консоли()

    картинка = создать_иконку(эффект_включён(СОСТОЯНИЕ.on, СОСТОЯНИЕ.percent, СОСТОЯНИЕ.bright))
    ЗНАЧОК = pystray.Icon(
        "air_windows",
        картинка,
        текст_подсказки(СОСТОЯНИЕ.on, СОСТОЯНИЕ.percent, СОСТОЯНИЕ.bright),
        menu=pystray.Menu(меню_значка),
    )
    работник = threading.Thread(target=поток_окон, name="air-windows", daemon=False)
    работник.start()
    try:
        ЗНАЧОК.run(подготовка_значка)
    finally:
        запросить_выход()
        работник.join(timeout=5)
        восстановить_все()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as ошибка:
        try:
            восстановить_все()
        except Exception:
            pass
        try:
            подготовить_вызовы()
            сообщение(f"Скрипт остановился из-за ошибки:\n{ошибка}", ошибка=True)
        except Exception:
            pass
        sys.exit(1)
