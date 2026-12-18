"""Экранная клавиатура — оверлей индикации нажатий. Нажатия не логируются."""

from __future__ import annotations

import ctypes
import json
import os
import socket
import threading
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
SETTINGS_PATH = ROOT / "settings.json"
SINGLETON_PORT = 47292

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
LLKHF_EXTENDED = 0x01
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
RESIZE_BORDER = 8
MIN_WIDTH = 420
MIN_HEIGHT = 160

DEFAULTS = {
    "scale": 1.0,
    "key_size": 34,
    "gap": 4,
    "opacity": 0.88,
    "pos_x": 40,
    "pos_y": 40,
    "window_width": 0,
    "window_height": 0,
    "color_idle": "#1a2332",
    "color_pressed": "#7c3aed",
    "color_idle_text": "#9eb0c8",
    "color_pressed_text": "#f5f3ff",
    "color_idle_border": "#3d4f6b",
    "color_pressed_border": "#c4b5fd",
    "color_background": "#0b1020",
    "click_through": True,
    "always_on_top": True,
    "follow_layout": True,
    "show_function_row": True,
    "show_arrows": True,
    "show_nav_cluster": True,
    "show_numpad": True,
}

VK_TO_ID = {
    0x08: "backspace",
    0x09: "tab",
    0x0D: "enter",
    0x10: "shift",
    0x11: "ctrl",
    0x12: "alt",
    0x13: "pause",
    0x14: "caps",
    0x1B: "esc",
    0x20: "space",
    0x21: "pageup",
    0x22: "pagedown",
    0x23: "end",
    0x24: "home",
    0x25: "left",
    0x26: "up",
    0x27: "right",
    0x28: "down",
    0x2C: "print",
    0x2D: "insert",
    0x2E: "delete",
    0x5B: "lwin",
    0x5C: "rwin",
    0x5D: "menu",
    0x6A: "num_mul",
    0x6B: "num_add",
    0x6D: "num_sub",
    0x6E: "num_dec",
    0x6F: "num_div",
    0x90: "numlock",
    0x91: "scroll",
    0xA0: "lshift",
    0xA1: "rshift",
    0xA2: "lctrl",
    0xA3: "rctrl",
    0xA4: "lalt",
    0xA5: "ralt",
    0xBA: "semicolon",
    0xBB: "equal",
    0xBC: "comma",
    0xBD: "minus",
    0xBE: "period",
    0xBF: "slash",
    0xC0: "grave",
    0xDB: "lbracket",
    0xDC: "backslash",
    0xDD: "rbracket",
    0xDE: "quote",
}
VK_TO_ID.update({0x30 + i: str(i) for i in range(10)})
VK_TO_ID.update({0x41 + i: chr(ord("a") + i) for i in range(26)})
VK_TO_ID.update({0x60 + i: f"num_{i}" for i in range(10)})
VK_TO_ID.update({0x70 + i: f"f{i + 1}" for i in range(12)})

# Физические скан-коды numpad (без extended) — подсветка не зависит от NumLock.
SCAN_NUMPAD = {
    0x37: "num_mul",
    0x45: "numlock",
    0x47: "num_7",
    0x48: "num_8",
    0x49: "num_9",
    0x4A: "num_sub",
    0x4B: "num_4",
    0x4C: "num_5",
    0x4D: "num_6",
    0x4E: "num_add",
    0x4F: "num_1",
    0x50: "num_2",
    0x51: "num_3",
    0x52: "num_0",
    0x53: "num_dec",
}

# Extended: навигация, numpad / и Enter.
SCAN_EXTENDED = {
    0x1C: "num_enter",
    0x1D: "rctrl",
    0x35: "num_div",
    0x38: "ralt",
    0x47: "home",
    0x48: "up",
    0x49: "pageup",
    0x4B: "left",
    0x4D: "right",
    0x4F: "end",
    0x50: "down",
    0x51: "pagedown",
    0x52: "insert",
    0x53: "delete",
    0x5B: "lwin",
    0x5C: "rwin",
    0x5D: "menu",
}

ID_TO_VK = {value: key for key, value in VK_TO_ID.items()}
ID_TO_VK.update(
    {
        "numlock": 0x90,
        "num_div": 0x6F,
        "num_mul": 0x6A,
        "num_sub": 0x6D,
        "num_add": 0x6B,
        "num_dec": 0x6E,
        "num_enter": 0x0D,
    }
)

CHAR_KEY_IDS = (
    {str(i) for i in range(10)}
    | {chr(ord("a") + i) for i in range(26)}
    | {
        "grave",
        "minus",
        "equal",
        "lbracket",
        "rbracket",
        "backslash",
        "semicolon",
        "quote",
        "comma",
        "period",
        "slash",
    }
)

GENERIC_TO_KEYS = {
    "shift": ("lshift", "rshift"),
    "ctrl": ("lctrl", "rctrl"),
    "alt": ("lalt", "ralt"),
}

CURSORS = {
    "nw": "size_nw_se",
    "se": "size_nw_se",
    "ne": "size_ne_sw",
    "sw": "size_ne_sw",
    "n": "sb_v_double_arrow",
    "s": "sb_v_double_arrow",
    "e": "sb_h_double_arrow",
    "w": "sb_h_double_arrow",
    "move": "fleur",
}

user32 = ctypes.windll.user32
user32.ToUnicodeEx.argtypes = [
    wintypes.UINT,
    wintypes.UINT,
    ctypes.POINTER(ctypes.c_ubyte),
    wintypes.LPWSTR,
    ctypes.c_int,
    wintypes.UINT,
    ctypes.c_void_p,
]
user32.ToUnicodeEx.restype = ctypes.c_int
user32.MapVirtualKeyExW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p]
user32.MapVirtualKeyExW.restype = wintypes.UINT
user32.GetKeyboardLayout.argtypes = [wintypes.DWORD]
user32.GetKeyboardLayout.restype = ctypes.c_void_p
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD


def message(text: str, title: str = "Экранная клавиатура") -> None:
    try:
        ctypes.windll.user32.MessageBoxW(0, text, title, 0x40)
    except Exception:
        pass


def load_settings() -> dict:
    data = dict(DEFAULTS)
    if SETTINGS_PATH.exists():
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
        for key, value in raw.items():
            if not str(key).startswith("_"):
                data[key] = value
    return data


def save_geometry(x: int, y: int, width: int, height: int) -> None:
    if not SETTINGS_PATH.exists():
        return
    raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    raw["pos_x"] = int(x)
    raw["pos_y"] = int(y)
    raw["window_width"] = int(width)
    raw["window_height"] = int(height)
    SETTINGS_PATH.write_text(
        json.dumps(raw, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def acquire_singleton() -> socket.socket | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", SINGLETON_PORT))
        sock.listen(1)
        return sock
    except OSError:
        sock.close()
        return None


def physical_id(vk: int, scan: int, flags: int) -> str | None:
    extended = bool(flags & LLKHF_EXTENDED)
    if extended and scan in SCAN_EXTENDED:
        return SCAN_EXTENDED[scan]
    if not extended and scan in SCAN_NUMPAD:
        if scan == 0x45 and vk == 0x13:
            return "pause"
        return SCAN_NUMPAD[scan]
    return VK_TO_ID.get(vk)


def foreground_layout() -> int:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return int(user32.GetKeyboardLayout(0) or 0)
    tid = user32.GetWindowThreadProcessId(hwnd, None)
    return int(user32.GetKeyboardLayout(tid) or 0)


def character_for_vk(vk: int, hkl: int) -> str | None:
    if not vk or not hkl:
        return None
    scan = user32.MapVirtualKeyExW(vk, 0, hkl)
    state = (ctypes.c_ubyte * 256)()
    buf = ctypes.create_unicode_buffer(16)
    count = user32.ToUnicodeEx(vk, scan, state, buf, 16, 4, hkl)
    if count <= 0:
        return None
    char = buf.value
    if not char or char in {"\x00", "\t", "\n", "\r"}:
        return None
    if len(char) == 1 and char.isalpha():
        return char.upper()
    return char


def layout_label(key: dict, hkl: int, follow: bool) -> str:
    base = key["label"]
    if not follow or key["id"] not in CHAR_KEY_IDS:
        return base
    vk = ID_TO_VK.get(key["id"])
    mapped = character_for_vk(vk, hkl) if vk else None
    return mapped or base


def build_layout(
    show_function_row: bool,
    show_arrows: bool,
    show_nav: bool,
    show_numpad: bool,
) -> list[dict]:
    keys: list[dict] = []

    def add(kid: str, label: str, x: float, y: float, w: float = 1.0, h: float = 1.0) -> None:
        keys.append({"id": kid, "label": label, "x": x, "y": y, "w": w, "h": h})

    def add_row(y: float, items: list[tuple[str, str, float]], x: float = 0.0) -> float:
        for kid, label, width in items:
            add(kid, label, x, y, width, 1.0)
            x += width
        return x

    y = 0.0
    if show_function_row:
        add_row(
            y,
            [
                ("esc", "Esc", 1.4),
                ("f1", "F1", 1.0),
                ("f2", "F2", 1.0),
                ("f3", "F3", 1.0),
                ("f4", "F4", 1.0),
                ("f5", "F5", 1.0),
                ("f6", "F6", 1.0),
                ("f7", "F7", 1.0),
                ("f8", "F8", 1.0),
                ("f9", "F9", 1.0),
                ("f10", "F10", 1.0),
                ("f11", "F11", 1.0),
                ("f12", "F12", 1.0),
            ],
        )
        y += 1.0

    y_num = y
    add_row(
        y_num,
        [
            ("grave", "`", 1.0),
            ("1", "1", 1.0),
            ("2", "2", 1.0),
            ("3", "3", 1.0),
            ("4", "4", 1.0),
            ("5", "5", 1.0),
            ("6", "6", 1.0),
            ("7", "7", 1.0),
            ("8", "8", 1.0),
            ("9", "9", 1.0),
            ("0", "0", 1.0),
            ("minus", "-", 1.0),
            ("equal", "=", 1.0),
            ("backspace", "Back", 2.12),
        ],
    )
    y_tab = y_num + 1.0
    add_row(
        y_tab,
        [
            ("tab", "Tab", 1.55),
            ("q", "Q", 1.0),
            ("w", "W", 1.0),
            ("e", "E", 1.0),
            ("r", "R", 1.0),
            ("t", "T", 1.0),
            ("y", "Y", 1.0),
            ("u", "U", 1.0),
            ("i", "I", 1.0),
            ("o", "O", 1.0),
            ("p", "P", 1.0),
            ("lbracket", "[", 1.0),
            ("rbracket", "]", 1.0),
            ("backslash", "\\", 1.57),
        ],
    )
    y_caps = y_tab + 1.0
    add_row(
        y_caps,
        [
            ("caps", "Caps", 1.85),
            ("a", "A", 1.0),
            ("s", "S", 1.0),
            ("d", "D", 1.0),
            ("f", "F", 1.0),
            ("g", "G", 1.0),
            ("h", "H", 1.0),
            ("j", "J", 1.0),
            ("k", "K", 1.0),
            ("l", "L", 1.0),
            ("semicolon", ";", 1.0),
            ("quote", "'", 1.0),
            ("enter", "Enter", 2.27),
        ],
    )
    y_shift = y_caps + 1.0
    add_row(
        y_shift,
        [
            ("lshift", "Shift", 2.4),
            ("z", "Z", 1.0),
            ("x", "X", 1.0),
            ("c", "C", 1.0),
            ("v", "V", 1.0),
            ("b", "B", 1.0),
            ("n", "N", 1.0),
            ("m", "M", 1.0),
            ("comma", ",", 1.0),
            ("period", ".", 1.0),
            ("slash", "/", 1.0),
            ("rshift", "Shift", 2.72),
        ],
    )
    y_space = y_shift + 1.0
    add_row(
        y_space,
        [
            ("lctrl", "Ctrl", 1.55),
            ("lwin", "Win", 1.25),
            ("lalt", "Alt", 1.25),
            ("space", "Space", 5.77),
            ("ralt", "Alt", 1.25),
            ("rwin", "Win", 1.25),
            ("menu", "Menu", 1.25),
            ("rctrl", "Ctrl", 1.55),
        ],
    )

    main_w = max(k["x"] + k["w"] for k in keys)
    cursor = main_w

    if show_nav:
        nx = cursor + 0.4
        add("insert", "Ins", nx, y_num)
        add("home", "Home", nx + 1.0, y_num)
        add("pageup", "PgUp", nx + 2.0, y_num)
        add("delete", "Del", nx, y_tab)
        add("end", "End", nx + 1.0, y_tab)
        add("pagedown", "PgDn", nx + 2.0, y_tab)
        add("up", "↑", nx + 1.0, y_shift)
        add("left", "←", nx, y_space)
        add("down", "↓", nx + 1.0, y_space)
        add("right", "→", nx + 2.0, y_space)
        cursor = nx + 3.0
    elif show_arrows:
        ax = cursor + 0.35
        add("up", "↑", ax + 1.0, y_shift)
        add("left", "←", ax, y_space)
        add("down", "↓", ax + 1.0, y_space)
        add("right", "→", ax + 2.0, y_space)
        cursor = ax + 3.0

    if show_numpad:
        nx = cursor + 0.4
        add("numlock", "Num", nx, y_num)
        add("num_div", "/", nx + 1.0, y_num)
        add("num_mul", "*", nx + 2.0, y_num)
        add("num_sub", "-", nx + 3.0, y_num)
        add("num_7", "7", nx, y_tab)
        add("num_8", "8", nx + 1.0, y_tab)
        add("num_9", "9", nx + 2.0, y_tab)
        add("num_add", "+", nx + 3.0, y_tab, 1.0, 2.0)
        add("num_4", "4", nx, y_caps)
        add("num_5", "5", nx + 1.0, y_caps)
        add("num_6", "6", nx + 2.0, y_caps)
        add("num_1", "1", nx, y_shift)
        add("num_2", "2", nx + 1.0, y_shift)
        add("num_3", "3", nx + 2.0, y_shift)
        add("num_enter", "Ent", nx + 3.0, y_shift, 1.0, 2.0)
        add("num_0", "0", nx, y_space, 2.0, 1.0)
        add("num_dec", ".", nx + 2.0, y_space)

    return keys


def set_dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def win_hwnd(root) -> int:
    hwnd = int(root.winfo_id())
    ancestor = user32.GetAncestor(hwnd, 2)
    return int(ancestor or hwnd)


def apply_window_styles(root, click_through: bool, always_on_top: bool) -> None:
    hwnd = win_hwnd(root)
    if ctypes.sizeof(ctypes.c_void_p) == 8:
        get_long = user32.GetWindowLongPtrW
        set_long = user32.SetWindowLongPtrW
    else:
        get_long = user32.GetWindowLongW
        set_long = user32.SetWindowLongW
    style = get_long(hwnd, GWL_EXSTYLE)
    style |= WS_EX_LAYERED | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
    if click_through:
        style |= WS_EX_TRANSPARENT
    else:
        style &= ~WS_EX_TRANSPARENT
    set_long(hwnd, GWL_EXSTYLE, style)
    user32.SetWindowPos(
        hwnd,
        HWND_TOPMOST if always_on_top else HWND_NOTOPMOST,
        0,
        0,
        0,
        0,
        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED,
    )


def make_tray_icon():
    from PIL import Image, ImageDraw

    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((6, 14, 58, 50), radius=8, fill=(18, 28, 48, 255), outline=(124, 58, 237, 255), width=3)
    for i, x in enumerate((14, 26, 38, 50)):
        color = (196, 181, 253, 255) if i == 1 else (90, 110, 140, 255)
        draw.rectangle((x, 26, x + 8, 36), fill=color)
    return img


class KeyOverlay:
    def __init__(self, settings: dict) -> None:
        import tkinter as tk

        self.settings = settings
        self.click_through = bool(settings["click_through"])
        self.pressed: set[str] = set()
        self.lock = threading.Lock()
        self.shown: set[str] = set()
        self.items: dict[str, tuple[int, int]] = {}
        self.listener = None
        self.icon = None
        self._drag = None
        self._layout_hkl = 0
        self._frame_id = None
        self._last_size = (0, 0)
        self.off_x = 10.0
        self.off_y = 10.0

        scale = float(settings["scale"])
        self.gap = max(1.0, float(settings["gap"]) * scale)
        self.pad = max(8.0, 10.0 * scale)
        self.layout = build_layout(
            bool(settings["show_function_row"]),
            bool(settings["show_arrows"]),
            bool(settings["show_nav_cluster"]),
            bool(settings["show_numpad"]),
        )
        unit = max(16.0, float(settings["key_size"]) * scale)
        self.unit = unit
        self.font = ("Segoe UI", max(8, int(11 * scale)), "bold")
        width, height = self._size_for_unit(unit)
        saved_w = int(settings.get("window_width") or 0)
        saved_h = int(settings.get("window_height") or 0)
        if saved_w >= MIN_WIDTH and saved_h >= MIN_HEIGHT:
            width, height = saved_w, saved_h

        self.root = tk.Tk()
        self.root.title("Экранная клавиатура")
        self.root.geometry(f"{width}x{height}+{int(settings['pos_x'])}+{int(settings['pos_y'])}")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", bool(settings["always_on_top"]))
        self.root.attributes("-alpha", max(0.35, min(1.0, float(settings["opacity"]))))
        self.root.configure(bg=settings["color_background"])
        self.root.minsize(MIN_WIDTH, MIN_HEIGHT)

        self.canvas = tk.Canvas(
            self.root,
            width=width,
            height=height,
            bg=settings["color_background"],
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self._fit_to_window(width, height)
        self._draw_all()

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<ButtonPress-1>", self._on_button_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_button_release)
        self.root.bind("<Configure>", self._on_configure)
        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    def _size_for_unit(self, unit: float) -> tuple[int, int]:
        max_x = max(k["x"] + k["w"] for k in self.layout)
        max_y = max(k["y"] + k["h"] for k in self.layout)
        width = int(self.pad * 2 + max_x * unit + max(0.0, max_x - 1.0) * self.gap)
        height = int(self.pad * 2 + max_y * unit + max(0.0, max_y - 1.0) * self.gap)
        return width, height

    def _fit_to_window(self, width: int, height: int) -> None:
        max_x = max(k["x"] + k["w"] for k in self.layout)
        max_y = max(k["y"] + k["h"] for k in self.layout)
        usable_w = max(1.0, width - 2 * self.pad)
        usable_h = max(1.0, height - 2 * self.pad)
        unit_w = (usable_w - max(0.0, max_x - 1.0) * self.gap) / max_x
        unit_h = (usable_h - max(0.0, max_y - 1.0) * self.gap) / max_y
        self.unit = max(12.0, min(unit_w, unit_h))
        used_w = max_x * self.unit + max(0.0, max_x - 1.0) * self.gap
        used_h = max_y * self.unit + max(0.0, max_y - 1.0) * self.gap
        self.off_x = (width - used_w) / 2
        self.off_y = (height - used_h) / 2
        self.font = ("Segoe UI", max(7, int(self.unit * 0.32)), "bold")

    def _rect(self, key: dict) -> tuple[float, float, float, float]:
        x1 = self.off_x + key["x"] * (self.unit + self.gap)
        y1 = self.off_y + key["y"] * (self.unit + self.gap)
        x2 = x1 + key["w"] * self.unit + max(0.0, key["w"] - 1.0) * self.gap
        y2 = y1 + key["h"] * self.unit + max(0.0, key["h"] - 1.0) * self.gap
        return x1, y1, x2, y2

    def _draw_all(self) -> None:
        self.canvas.delete("all")
        self.items.clear()
        self.shown.clear()
        s = self.settings
        hkl = self._layout_hkl or foreground_layout()
        follow = bool(s.get("follow_layout", True))
        for key in self.layout:
            x1, y1, x2, y2 = self._rect(key)
            rect = self.canvas.create_rectangle(
                x1,
                y1,
                x2,
                y2,
                fill=s["color_idle"],
                outline=s["color_idle_border"],
                width=2,
            )
            text = self.canvas.create_text(
                (x1 + x2) / 2,
                (y1 + y2) / 2,
                text=layout_label(key, hkl, follow),
                fill=s["color_idle_text"],
                font=self.font,
            )
            self.items[key["id"]] = (rect, text)
        self._draw_interactive_frame()
        with self.lock:
            snapshot = set(self.pressed)
        self._apply_state(snapshot)

    def _draw_interactive_frame(self) -> None:
        self._frame_id = None
        if self.click_through:
            return
        w = self.canvas.winfo_width() or self.root.winfo_width()
        h = self.canvas.winfo_height() or self.root.winfo_height()
        self._frame_id = self.canvas.create_rectangle(
            2,
            2,
            max(3, w - 2),
            max(3, h - 2),
            outline=self.settings["color_pressed"],
            width=2,
        )

    def _refresh_labels(self, hkl: int) -> None:
        follow = bool(self.settings.get("follow_layout", True))
        for key in self.layout:
            pair = self.items.get(key["id"])
            if not pair:
                continue
            self.canvas.itemconfigure(pair[1], text=layout_label(key, hkl, follow))

    def _is_active(self, kid: str, pressed: set[str]) -> bool:
        if kid in pressed:
            return True
        for generic, group in GENERIC_TO_KEYS.items():
            if generic in pressed and kid in group:
                specifics = [item for item in group if item in pressed]
                if specifics:
                    return kid in specifics
                return True
        return False

    def _apply_state(self, pressed: set[str]) -> None:
        s = self.settings
        for kid, (rect, text) in self.items.items():
            active = self._is_active(kid, pressed)
            was = kid in self.shown
            if active == was:
                continue
            if active:
                self.shown.add(kid)
                self.canvas.itemconfigure(
                    rect,
                    fill=s["color_pressed"],
                    outline=s["color_pressed_border"],
                )
                self.canvas.itemconfigure(text, fill=s["color_pressed_text"])
            else:
                self.shown.discard(kid)
                self.canvas.itemconfigure(
                    rect,
                    fill=s["color_idle"],
                    outline=s["color_idle_border"],
                )
                self.canvas.itemconfigure(text, fill=s["color_idle_text"])

    def _hit_zone(self, x: int, y: int) -> str:
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        left = x <= RESIZE_BORDER
        right = x >= w - RESIZE_BORDER
        top = y <= RESIZE_BORDER
        bottom = y >= h - RESIZE_BORDER
        if top and left:
            return "nw"
        if top and right:
            return "ne"
        if bottom and left:
            return "sw"
        if bottom and right:
            return "se"
        if left:
            return "w"
        if right:
            return "e"
        if top:
            return "n"
        if bottom:
            return "s"
        return "move"

    def _on_motion(self, event) -> None:
        if self.click_through or self._drag is not None:
            return
        zone = self._hit_zone(event.x, event.y)
        self.canvas.configure(cursor=CURSORS.get(zone, "fleur"))

    def _on_button_press(self, event) -> None:
        if self.click_through:
            return
        zone = self._hit_zone(event.x, event.y)
        self._drag = {
            "zone": zone,
            "mx": event.x_root,
            "my": event.y_root,
            "x": self.root.winfo_x(),
            "y": self.root.winfo_y(),
            "w": self.root.winfo_width(),
            "h": self.root.winfo_height(),
        }

    def _on_drag(self, event) -> None:
        if self.click_through or self._drag is None:
            return
        info = self._drag
        dx = event.x_root - info["mx"]
        dy = event.y_root - info["my"]
        zone = info["zone"]
        x, y, w, h = info["x"], info["y"], info["w"], info["h"]
        if zone == "move":
            self.root.geometry(f"+{x + dx}+{y + dy}")
            return
        if "e" in zone:
            w = info["w"] + dx
        if "s" in zone:
            h = info["h"] + dy
        if "w" in zone:
            w = info["w"] - dx
            x = info["x"] + dx
        if "n" in zone:
            h = info["h"] - dy
            y = info["y"] + dy
        if w < MIN_WIDTH:
            if "w" in zone:
                x -= MIN_WIDTH - w
            w = MIN_WIDTH
        if h < MIN_HEIGHT:
            if "n" in zone:
                y -= MIN_HEIGHT - h
            h = MIN_HEIGHT
        self.root.geometry(f"{int(w)}x{int(h)}+{int(x)}+{int(y)}")

    def _on_button_release(self, event) -> None:
        self._drag = None

    def _on_configure(self, event) -> None:
        if event.widget is not self.root:
            return
        size = (event.width, event.height)
        if size[0] < 50 or size[1] < 50 or size == self._last_size:
            return
        self._last_size = size
        self.canvas.config(width=event.width, height=event.height)
        self._fit_to_window(event.width, event.height)
        self._draw_all()

    def set_click_through(self, enabled: bool) -> None:
        self.click_through = enabled
        if enabled:
            self.canvas.configure(cursor="")
            self._drag = None
        apply_window_styles(self.root, enabled, bool(self.settings["always_on_top"]))
        self._draw_all()
        if self.icon is not None:
            self.icon.update_menu()

    def tick(self) -> None:
        with self.lock:
            snapshot = set(self.pressed)
        self._apply_state(snapshot)
        if self.settings.get("follow_layout", True):
            hkl = foreground_layout()
            if hkl and hkl != self._layout_hkl:
                self._layout_hkl = hkl
                self._refresh_labels(hkl)
        if self.settings["always_on_top"]:
            self.root.attributes("-topmost", True)
        self.root.after(16, self.tick)

    def keep_topmost(self) -> None:
        if self.settings["always_on_top"]:
            apply_window_styles(self.root, self.click_through, True)
        self.root.after(1200, self.keep_topmost)

    def _release_id(self, kid: str) -> None:
        self.pressed.discard(kid)
        if kid in GENERIC_TO_KEYS:
            self.pressed.difference_update(GENERIC_TO_KEYS[kid])
        for generic, group in GENERIC_TO_KEYS.items():
            if kid in group:
                others = [item for item in group if item != kid and item in self.pressed]
                if not others:
                    self.pressed.discard(generic)

    def _ll_filter(self, msg, data) -> bool:
        try:
            kid = physical_id(int(data.vkCode), int(data.scanCode), int(data.flags))
            if kid:
                with self.lock:
                    if msg in (WM_KEYDOWN, WM_SYSKEYDOWN):
                        self.pressed.add(kid)
                    elif msg in (WM_KEYUP, WM_SYSKEYUP):
                        self._release_id(kid)
        except Exception:
            pass
        return True

    def start_listener(self) -> None:
        from pynput.keyboard import Listener

        self.listener = Listener(
            on_press=lambda *args: None,
            on_release=lambda *args: None,
            win32_event_filter=self._ll_filter,
        )
        self.listener.daemon = True
        self.listener.start()

    def start_tray(self) -> None:
        import pystray
        from pystray import MenuItem as Item

        def click_label(item=None) -> str:
            state = "вкл" if self.click_through else "выкл"
            return f"Клики проходят сквозь окно: {state}"

        def toggle_click(icon=None, item=None) -> None:
            self.root.after(0, lambda: self.set_click_through(not self.click_through))

        def open_folder(icon=None, item=None) -> None:
            os.startfile(ROOT)

        def quit_from_tray(icon=None, item=None) -> None:
            self.root.after(0, self.quit)

        self.icon = pystray.Icon(
            "screen_keyboard",
            make_tray_icon(),
            "Экранная клавиатура",
            pystray.Menu(
                Item(click_label, toggle_click),
                Item("Открыть папку настроек", open_folder),
                Item("Выход", quit_from_tray),
            ),
        )
        threading.Thread(target=self.icon.run, name="tray", daemon=True).start()

    def quit(self) -> None:
        try:
            save_geometry(
                self.root.winfo_x(),
                self.root.winfo_y(),
                self.root.winfo_width(),
                self.root.winfo_height(),
            )
        except Exception:
            pass
        if self.listener is not None:
            try:
                self.listener.stop()
            except Exception:
                pass
        if self.icon is not None:
            try:
                self.icon.stop()
            except Exception:
                pass
        self.root.destroy()

    def run(self) -> None:
        self.root.update_idletasks()
        apply_window_styles(
            self.root,
            self.click_through,
            bool(self.settings["always_on_top"]),
        )
        self._layout_hkl = foreground_layout()
        self._refresh_labels(self._layout_hkl)
        self.start_listener()
        self.start_tray()
        self.tick()
        self.keep_topmost()
        self.root.mainloop()


def main() -> int:
    set_dpi_aware()
    lock = acquire_singleton()
    if lock is None:
        message("Клавиатура уже запущена.\nИщите оверлей и иконку в трее.")
        return 0
    try:
        overlay = KeyOverlay(load_settings())
        overlay.run()
    finally:
        lock.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
