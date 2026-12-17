from __future__ import annotations

import ctypes
import json
import math
import os
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageDraw, ImageEnhance, ImageTk

APP_NAME = "SUN TIME"
APP_VERSION = "3.2.0"

# Data stays in the user's profile, not beside the installed executable.
DATA_DIR = Path(os.environ.get("APPDATA", str(Path.home()))) / "SUN_TIME"
DATA_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_PATH = DATA_DIR / "config.json"
USER_WALLPAPER_DIR = DATA_DIR / "wallpapers"
USER_WALLPAPER_DIR.mkdir(parents=True, exist_ok=True)

if getattr(sys, "frozen", False):
    RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    RESOURCE_DIR = Path(__file__).resolve().parent

DEFAULT_IMAGE_CANDIDATES = [
    RESOURCE_DIR / "wallpapers" / "landscape_8k.webp",
    RESOURCE_DIR / "wallpapers" / "landscape_8k.jpg",
    RESOURCE_DIR / "landscape_8k.webp",
    RESOURCE_DIR / "landscape_8k.jpg",
]
DEFAULT_IMAGE = next((p for p in DEFAULT_IMAGE_CANDIDATES if p.is_file()), None)
OUTPUT_IMAGE = DATA_DIR / "current_wallpaper.jpg"

DEFAULTS = {
    "location_name": "Minh Hóa, Quảng Trị",
    "latitude": 17.59,
    "longitude": 105.93,
    "timezone": "Asia/Ho_Chi_Minh",
    "wallpaper_enabled": True,
    "refresh_seconds": 900,
    "weather_effects": False,
    "phase_mode": "subtle",
    "night_dim": 0.64,
    "phase_images": {"dawn": "", "day": "", "sunset": "", "night": ""},
    "show_widget": True,
    "widget_topmost": True,
    "widget_x": -20,
    "widget_y": 28,
    "widget_width": 390,
    "widget_height": 228,
    "widget_alpha": 0.94,
    "start_with_windows": False,
    "weather_refresh_seconds": 1800,
    "minimize_on_close": True,
}

WMO = {
    0: ("Trời quang", "NẮNG"), 1: ("Ít mây", "NẮNG"),
    2: ("Có mây từng phần", "MÂY"), 3: ("Nhiều mây", "MÂY"),
    45: ("Sương mù", "SƯƠNG"), 48: ("Sương mù dày", "SƯƠNG"),
    51: ("Mưa phùn nhẹ", "MƯA"), 53: ("Mưa phùn", "MƯA"), 55: ("Mưa phùn dày", "MƯA"),
    61: ("Mưa nhẹ", "MƯA"), 63: ("Mưa vừa", "MƯA"), 65: ("Mưa to", "MƯA"),
    80: ("Mưa rào nhẹ", "MƯA"), 81: ("Mưa rào", "MƯA"), 82: ("Mưa rào mạnh", "DÔNG"),
    95: ("Dông", "DÔNG"), 96: ("Dông, mưa đá", "DÔNG"), 99: ("Dông mạnh", "DÔNG"),
}

WEATHER_LOCK = threading.Lock()
WEATHER: dict | None = None
STOP_EVENT = threading.Event()


def load_config() -> dict:
    cfg = DEFAULTS.copy()
    cfg["phase_images"] = DEFAULTS["phase_images"].copy()
    try:
        if CONFIG_PATH.exists():
            saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
                phases = DEFAULTS["phase_images"].copy()
                if isinstance(saved.get("phase_images"), dict):
                    phases.update(saved["phase_images"])
                cfg["phase_images"] = phases
                # Migrate older 3.0/3.1 setting names without discarding user preferences.
                if "show_widget" not in saved and "show_weather_widget" in saved:
                    cfg["show_widget"] = bool(saved["show_weather_widget"])
                if "phase_mode" not in saved:
                    cfg["phase_mode"] = "subtle"
    except Exception:
        pass
    return cfg


CFG = load_config()


def save_config() -> None:
    tmp = CONFIG_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(CFG, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_PATH)


def solar_position(local_dt: datetime) -> tuple[float, float]:
    """NOAA fractional-year approximation. Return altitude and azimuth (degrees)."""
    utc_dt = local_dt.astimezone(timezone.utc)
    day = utc_dt.timetuple().tm_yday
    hour = utc_dt.hour + utc_dt.minute / 60 + utc_dt.second / 3600
    gamma = 2 * math.pi / 365 * (day - 1 + (hour - 12) / 24)
    equation = 229.18 * (
        0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma)
    )
    declination = (
        0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    )
    offset = local_dt.utcoffset()
    offset_hours = offset.total_seconds() / 3600 if offset else 7.0
    true_solar_minutes = (
        local_dt.hour * 60 + local_dt.minute + local_dt.second / 60
        + equation + 4 * float(CFG["longitude"]) - 60 * offset_hours
    ) % 1440
    hour_angle = math.radians(true_solar_minutes / 4 - 180)
    latitude = math.radians(float(CFG["latitude"]))
    cos_zenith = (
        math.sin(latitude) * math.sin(declination)
        + math.cos(latitude) * math.cos(declination) * math.cos(hour_angle)
    )
    altitude = 90 - math.degrees(math.acos(max(-1.0, min(1.0, cos_zenith))))
    azimuth = (
        math.degrees(math.atan2(
            math.sin(hour_angle),
            math.cos(hour_angle) * math.sin(latitude) - math.tan(declination) * math.cos(latitude),
        )) + 180
    ) % 360
    return altitude, azimuth


def get_phase(altitude: float, azimuth: float) -> tuple[str, str]:
    """Map actual solar position to a display phase. East is morning, west is evening."""
    if altitude < -6:
        return "night", "Ban đêm"
    if altitude < 8:
        return ("dawn", "Bình minh") if azimuth < 180 else ("sunset", "Hoàng hôn")
    if altitude < 18:
        return ("dawn", "Buổi sáng") if azimuth < 180 else ("sunset", "Buổi chiều")
    return "day", "Ban ngày"


def weather_fetch() -> None:
    params = {
        "latitude": CFG["latitude"],
        "longitude": CFG["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,cloud_cover,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": 3,
        "timezone": CFG.get("timezone", "Asia/Ho_Chi_Minh"),
    }
    url = "https://api.open-meteo.com/v1/forecast?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "SUN-TIME-MINH-HOA/3.2"})
    with urllib.request.urlopen(request, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    if "current" not in data or "daily" not in data:
        raise ValueError("Phản hồi thời tiết không đầy đủ.")
    with WEATHER_LOCK:
        global WEATHER
        WEATHER = {"data": data, "fetched": time.time()}


def weather_worker() -> None:
    while not STOP_EVENT.is_set():
        try:
            weather_fetch()
        except Exception as exc:
            print("Open-Meteo:", exc)
        STOP_EVENT.wait(max(300, int(CFG.get("weather_refresh_seconds", 1800))))


def weather_snapshot() -> dict | None:
    with WEATHER_LOCK:
        snap = WEATHER
    if not snap:
        return None
    current = snap["data"].get("current", {})
    daily = snap["data"].get("daily", {})
    code = int(current.get("weather_code", 0) or 0)
    desc, label = WMO.get(code, ("Thời tiết thay đổi", "THỜI TIẾT"))
    days = []
    for i, date_text in enumerate(daily.get("time", [])[:3]):
        day_code = int((daily.get("weather_code") or [0, 0, 0])[i] or 0)
        day_desc, day_label = WMO.get(day_code, ("Thời tiết thay đổi", "THỜI TIẾT"))
        days.append({
            "date": date_text,
            "desc": day_desc,
            "label": day_label,
            "max": (daily.get("temperature_2m_max") or ["–"] * 3)[i],
            "min": (daily.get("temperature_2m_min") or ["–"] * 3)[i],
            "rain": (daily.get("precipitation_probability_max") or ["–"] * 3)[i],
        })
    return {
        "temperature": current.get("temperature_2m", "–"),
        "feels_like": current.get("apparent_temperature", "–"),
        "humidity": current.get("relative_humidity_2m", "–"),
        "wind": current.get("wind_speed_10m", "–"),
        "cloud": current.get("cloud_cover", 0),
        "rain": current.get("precipitation", 0),
        "code": code,
        "desc": desc,
        "label": label,
        "days": days,
        "updated": datetime.fromtimestamp(snap["fetched"]).strftime("%H:%M"),
    }


def selected_image_path(phase: str) -> tuple[Path, bool]:
    phase_map = CFG.get("phase_images", {})
    path_text = str(phase_map.get(phase, "")).strip()
    if path_text and Path(path_text).is_file():
        return Path(path_text), True
    # Keep compatibility with a custom daytime wallpaper from the earlier 3.1 build.
    legacy_day = str(CFG.get("wallpaper_path", "")).strip()
    if phase == "day" and legacy_day and Path(legacy_day).is_file():
        return Path(legacy_day), True
    if DEFAULT_IMAGE and DEFAULT_IMAGE.is_file():
        return DEFAULT_IMAGE, False
    raise FileNotFoundError("Không tìm thấy ảnh phong cảnh 8K mặc định.")


def sky_overlay(image: Image.Image, color: tuple[int, int, int], strength: float, sky_end: float = 0.49) -> Image.Image:
    """Apply a very light vertical color grade to the upper sky only."""
    if strength <= 0:
        return image
    width, height = image.size
    rgba = image.convert("RGBA")
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    end_y = max(1, int(height * sky_end))
    # Render a low-resolution mask, then upscale smoothly to avoid 8K Python loops.
    # Keep the gradient confined to the sky; the area below the horizon remains transparent.
    mask = Image.new("L", (1, height), 0)
    md = ImageDraw.Draw(mask)
    for y in range(end_y):
        t = y / max(1, end_y - 1)
        md.point((0, y), fill=int(255 * strength * ((1 - t) ** 1.6)))
    mask = mask.resize((width, height), Image.Resampling.BICUBIC)
    color_layer = Image.new("RGBA", (width, height), (*color, 255))
    color_layer.putalpha(mask)
    return Image.alpha_composite(rgba, color_layer).convert("RGB")


def render_wallpaper(now: datetime | None = None) -> tuple[Path, float, float, str]:
    """Use the supplied 8K photograph as the master; never move its baked-in sun."""
    now = now or datetime.now().astimezone()
    altitude, azimuth = solar_position(now)
    phase, phase_label = get_phase(altitude, azimuth)
    image_path, is_phase_photo = selected_image_path(phase)

    with Image.open(image_path) as opened:
        image = opened.convert("RGB")

    # Dedicated dawn/day/sunset/night photographs are used as-is: no additional fake lighting.
    if not is_phase_photo:
        mode = CFG.get("phase_mode", "subtle")
        if mode == "subtle":
            if phase == "dawn":
                image = sky_overlay(image, (255, 172, 118), 0.075, 0.50)
                image = ImageEnhance.Brightness(image).enhance(0.985)
            elif phase == "sunset":
                image = sky_overlay(image, (241, 133, 92), 0.095, 0.50)
                image = ImageEnhance.Brightness(image).enhance(0.96)
            elif phase == "night":
                factor = max(0.50, min(0.90, float(CFG.get("night_dim", 0.64))))
                image = ImageEnhance.Brightness(image).enhance(factor)
                image = ImageEnhance.Color(image).enhance(0.90)
                image = sky_overlay(image, (26, 46, 82), 0.12, 0.50)
            # Daytime is intentionally left pixel-faithful to the supplied image.

    # Weather tint is opt-in and restrained. No artificial rain streaks, clouds or lightning.
    snap = weather_snapshot()
    if CFG.get("weather_effects", False) and snap:
        cloud = float(snap.get("cloud", 0) or 0)
        rain = float(snap.get("rain", 0) or 0)
        code = int(snap.get("code", 0) or 0)
        if cloud >= 70 or rain > 0.1 or code in (45, 48, 51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99):
            strength = min(0.055, 0.012 + cloud / 3000 + min(rain, 2) * 0.008)
            image = Image.blend(image, Image.new("RGB", image.size, (127, 143, 153)), strength)

    image.save(OUTPUT_IMAGE, "JPEG", quality=95, subsampling=0, optimize=True)
    return OUTPUT_IMAGE, altitude, azimuth, phase_label


def set_desktop_wallpaper(path: Path) -> None:
    if sys.platform != "win32":
        return
    ok = ctypes.windll.user32.SystemParametersInfoW(20, 0, ctypes.c_wchar_p(str(path)), 1 | 2)
    if not ok:
        raise OSError("Windows không chấp nhận thay đổi hình nền.")


def wallpaper_worker(callback=None) -> None:
    while not STOP_EVENT.is_set():
        if CFG.get("wallpaper_enabled", True):
            try:
                path, altitude, azimuth, phase = render_wallpaper()
                set_desktop_wallpaper(path)
                if callback:
                    callback(f"{phase} · Mặt Trời {altitude:.1f}° · Đã cập nhật {datetime.now():%H:%M}")
            except Exception as exc:
                print("SUN TIME wallpaper:", exc)
                if callback:
                    callback(f"Không thể cập nhật hình nền: {exc}")
        STOP_EVENT.wait(max(120, int(CFG.get("refresh_seconds", 900))))


def set_startup(enabled: bool) -> None:
    if sys.platform != "win32":
        return
    import winreg
    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0,
        winreg.KEY_SET_VALUE,
    )
    try:
        if enabled:
            if getattr(sys, "frozen", False):
                command = f'"{Path(sys.executable).resolve()}"'
            else:
                command = f'"{sys.executable}" "{Path(__file__).resolve()}"'
            winreg.SetValueEx(key, "SUN_TIME", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "SUN_TIME")
            except FileNotFoundError:
                pass
    finally:
        winreg.CloseKey(key)


def safe_copy_photo(source: str, phase: str) -> str:
    source_path = Path(source)
    with Image.open(source_path) as im:
        if im.width < 1280 or im.height < 720:
            raise ValueError("Ảnh cần có kích thước tối thiểu 1280 × 720 pixel.")
        if im.width / im.height < 1.45 or im.width / im.height > 2.5:
            raise ValueError("Nên chọn ảnh phong cảnh ngang, tỷ lệ gần 16:9.")
    extension = source_path.suffix.lower()
    if extension not in (".jpg", ".jpeg", ".png", ".webp"):
        raise ValueError("Định dạng hỗ trợ: JPG, PNG hoặc WEBP.")
    destination = USER_WALLPAPER_DIR / f"{phase}{extension}"
    shutil.copy2(source_path, destination)
    return str(destination)


class WeatherWidget:
    def __init__(self, app):
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.overrideredirect(True)
        self.window.configure(bg="#10293a")
        self.width = max(320, int(CFG.get("widget_width", 390)))
        self.height = max(190, int(CFG.get("widget_height", 228)))
        self.window.attributes("-topmost", bool(CFG.get("widget_topmost", True)))
        self.window.attributes("-alpha", float(CFG.get("widget_alpha", 0.94)))

        self.outer = tk.Frame(self.window, bg="#10293a", highlightthickness=1, highlightbackground="#52718a")
        self.outer.pack(fill="both", expand=True)
        self.header = tk.Frame(self.outer, bg="#1b4058")
        self.header.pack(fill="x")
        self.title = tk.Label(
            self.header, text=f"SUN TIME  ·  {CFG['location_name'].upper()}",
            bg="#1b4058", fg="#f4d18a", font=("Segoe UI", 9, "bold"), padx=12, pady=8,
        )
        self.title.pack(side="left", fill="x", expand=True)
        tk.Button(self.header, text="⚙", command=app.show_main, bg="#1b4058", fg="white", bd=0,
                  activebackground="#315a72", activeforeground="white", padx=8).pack(side="right")
        tk.Button(self.header, text="×", command=self.window.withdraw, bg="#1b4058", fg="white", bd=0,
                  activebackground="#315a72", activeforeground="white", padx=9).pack(side="right")
        self.body = tk.Frame(self.outer, bg="#10293a", padx=13, pady=10)
        self.body.pack(fill="both", expand=True)
        self.current = tk.Label(self.body, text="Đang kết nối thời tiết…", bg="#10293a", fg="white",
                                font=("Segoe UI", 15, "bold"), justify="left", anchor="w")
        self.current.pack(fill="x")
        self.details = tk.Label(self.body, text="", bg="#10293a", fg="#c4d4e0",
                                font=("Segoe UI", 9), justify="left", anchor="w")
        self.details.pack(fill="x", pady=(4, 7))
        tk.Frame(self.body, bg="#3e6076", height=1).pack(fill="x", pady=3)
        self.forecast = tk.Label(self.body, text="", bg="#10293a", fg="#eff5fa",
                                 font=("Segoe UI", 9), justify="left", anchor="w")
        self.forecast.pack(fill="x")
        self.footer = tk.Label(self.body, text="Nguồn dữ liệu: Open-Meteo", bg="#10293a", fg="#91aabd",
                               font=("Segoe UI", 8), anchor="w")
        self.footer.pack(fill="x", pady=(5, 0))
        self.grip = tk.Label(self.outer, text="◢", bg="#10293a", fg="#8daabe", cursor="size_nw_se")
        self.grip.pack(anchor="se", padx=4, pady=1)
        self.grip.bind("<B1-Motion>", self.resize)
        self.grip.bind("<ButtonRelease-1>", self.finish_resize)

        self.drag_offset = (0, 0)
        for widget in (self.header, self.title):
            widget.bind("<Button-1>", self.start_drag)
            widget.bind("<B1-Motion>", self.drag)
            widget.bind("<ButtonRelease-1>", self.finish_drag)
        self.place()
        self.refresh()

    def place(self):
        self.window.update_idletasks()
        x = int(CFG.get("widget_x", -20))
        y = max(0, int(CFG.get("widget_y", 28)))
        if x < 0:
            x = max(0, self.window.winfo_screenwidth() - self.width - abs(x))
        self.window.geometry(f"{self.width}x{self.height}+{x}+{y}")

    def start_drag(self, event):
        self.drag_offset = (event.x_root - self.window.winfo_x(), event.y_root - self.window.winfo_y())

    def drag(self, event):
        x = max(0, event.x_root - self.drag_offset[0])
        y = max(0, event.y_root - self.drag_offset[1])
        self.window.geometry(f"+{x}+{y}")

    def finish_drag(self, _event):
        CFG.update(widget_x=self.window.winfo_x(), widget_y=self.window.winfo_y())
        save_config()

    def resize(self, event):
        width = max(320, event.x_root - self.window.winfo_rootx())
        height = max(190, event.y_root - self.window.winfo_rooty())
        self.window.geometry(f"{width}x{height}")
        # Persist once on release, not on every mouse-move event.

    def finish_resize(self, _event):
        CFG.update(widget_width=self.window.winfo_width(), widget_height=self.window.winfo_height())
        save_config()

    def refresh(self):
        snapshot = weather_snapshot()
        self.title.config(text=f"SUN TIME  ·  {CFG['location_name'].upper()}")
        if snapshot:
            self.current.config(text=f"{snapshot['temperature']}°C  ·  {snapshot['desc']}")
            self.details.config(
                text=f"Cảm giác {snapshot['feels_like']}°C     Độ ẩm {snapshot['humidity']}%     Gió {snapshot['wind']} km/h"
            )
            rows = ["DỰ BÁO 3 NGÀY"]
            for item in snapshot["days"]:
                day = f"{item['date'][8:10]}/{item['date'][5:7]}"
                rows.append(f"{day}  {item['max']}° / {item['min']}°   ·   Mưa {item['rain']}%")
            self.forecast.config(text="\n".join(rows))
            self.footer.config(text=f"Open-Meteo · Cập nhật {snapshot['updated']}")
        else:
            self.current.config(text="Chưa có dữ liệu thời tiết")
            self.details.config(text="Ứng dụng sẽ thử kết nối lại khi có Internet.")
            self.forecast.config(text="Dự báo 3 ngày sẽ xuất hiện sau khi tải dữ liệu.")
        try:
            self.window.after(60000, self.refresh)
        except tk.TclError:
            pass


class SunTimeApp:
    BG = "#0d1e2b"
    HEADER = "#142b3b"
    PANEL = "#1e394c"
    TEXT = "#e8f0f6"
    MUTED = "#a9bccb"
    GOLD = "#e9c47a"

    def __init__(self):
        self.root = tk.Tk()
        self.root.title(f"SUN TIME {APP_VERSION} · Hình nền thiên nhiên 8K")
        self.root.geometry("850x690")
        self.root.minsize(780, 620)
        self.root.configure(bg=self.BG)
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.widget: WeatherWidget | None = None
        self.status = tk.StringVar(value="Đang khởi động SUN TIME…")
        self.preview_photo = None
        self.build_ui()
        threading.Thread(target=weather_worker, daemon=True).start()
        threading.Thread(target=wallpaper_worker, args=(self.set_status,), daemon=True).start()
        self.root.after(1800, self.refresh_view)
        if CFG.get("show_widget", True):
            self.root.after(2300, self.show_widget)

    def set_status(self, text: str):
        try:
            self.root.after(0, lambda: self.status.set(text))
        except tk.TclError:
            pass

    def build_ui(self):
        header = tk.Frame(self.root, bg=self.HEADER, padx=23, pady=18)
        header.pack(fill="x")
        tk.Label(header, text="☀  SUN TIME", bg=self.HEADER, fg=self.GOLD,
                 font=("Segoe UI", 23, "bold")).pack(anchor="w")
        tk.Label(header, text="HÌNH NỀN THIÊN NHIÊN 8K  ·  ÁNH SÁNG THEO HÀNH TRÌNH MẶT TRỜI",
                 bg=self.HEADER, fg="#c9d8e3", font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 0))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background=self.BG, borderwidth=0)
        style.configure("TNotebook.Tab", padding=(16, 10), background="#203b50", foreground="white")
        style.map("TNotebook.Tab", background=[("selected", "#31546b")])
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=17, pady=15)
        self.tabs = []
        for title in ("Tổng quan", "Hình nền", "Địa phương", "Widget"):
            tab = tk.Frame(self.notebook, bg=self.BG)
            self.notebook.add(tab, text=title)
            self.tabs.append(tab)
        self.build_overview()
        self.build_wallpaper_tab()
        self.build_location_tab()
        self.build_widget_tab()

        footer = tk.Frame(self.root, bg=self.HEADER, padx=16, pady=9)
        footer.pack(fill="x")
        tk.Label(footer, textvariable=self.status, bg=self.HEADER, fg="#c0ced9",
                 font=("Segoe UI", 9)).pack(side="left", fill="x", expand=True)
        tk.Button(footer, text="Hiện widget", command=self.show_widget, bg=self.GOLD, fg="#142b3b",
                  relief="flat", padx=13, pady=5).pack(side="right")

    def section_title(self, parent, title, subtitle=""):
        tk.Label(parent, text=title, bg=self.BG, fg="white", font=("Segoe UI", 15, "bold")).pack(
            anchor="w", padx=21, pady=(17, 4)
        )
        if subtitle:
            tk.Label(parent, text=subtitle, bg=self.BG, fg=self.MUTED, font=("Segoe UI", 9),
                     wraplength=720, justify="left").pack(anchor="w", padx=21, pady=(0, 10))

    def field(self, parent, label, value):
        row = tk.Frame(parent, bg=self.BG)
        row.pack(fill="x", padx=21, pady=5)
        tk.Label(row, text=label, bg=self.BG, fg=self.TEXT, width=27, anchor="w",
                 font=("Segoe UI", 9)).pack(side="left")
        entry = tk.Entry(row, bg=self.PANEL, fg="white", insertbackground="white", relief="flat",
                         font=("Segoe UI", 9))
        entry.insert(0, str(value))
        entry.pack(side="left", fill="x", expand=True, ipady=7)
        return entry

    def checkbox(self, parent, label, key):
        variable = tk.BooleanVar(value=bool(CFG.get(key, False)))
        tk.Checkbutton(parent, text=label, variable=variable, bg=self.BG, fg=self.TEXT,
                       selectcolor=self.PANEL, activebackground=self.BG, activeforeground="white",
                       font=("Segoe UI", 9)).pack(anchor="w", padx=23, pady=4)
        return variable

    def action_button(self, parent, label, command, align="e"):
        tk.Button(parent, text=label, command=command, bg=self.GOLD, fg="#142b3b", relief="flat",
                  padx=15, pady=8, font=("Segoe UI", 9, "bold")).pack(anchor=align, padx=21, pady=13)

    def build_overview(self):
        tab = self.tabs[0]
        self.section_title(
            tab, "Không gian thiên nhiên của bạn",
            "SUN TIME sử dụng trực tiếp ảnh phong cảnh 8K bạn cung cấp. Ảnh gốc được giữ nguyên trong thời điểm ban ngày; không vẽ mặt trời, mây, mưa hoặc sao giả lên ảnh.",
        )
        preview_frame = tk.Frame(tab, bg=self.PANEL, padx=12, pady=12)
        preview_frame.pack(fill="x", padx=21, pady=9)
        self.preview_label = tk.Label(preview_frame, bg=self.PANEL)
        self.preview_label.pack(side="left", padx=(0, 14))
        info = tk.Frame(preview_frame, bg=self.PANEL)
        info.pack(side="left", fill="both", expand=True)
        tk.Label(info, text="ẢNH PHONG CẢNH MẶC ĐỊNH", bg=self.PANEL, fg=self.GOLD,
                 font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(4, 8))
        tk.Label(info, text="7680 × 4320 pixel · Ảnh nguồn người dùng cung cấp",
                 bg=self.PANEL, fg=self.TEXT, font=("Segoe UI", 9)).pack(anchor="w", pady=2)
        tk.Label(info, text="Giữ nguyên màu và chi tiết vào ban ngày",
                 bg=self.PANEL, fg=self.TEXT, font=("Segoe UI", 9)).pack(anchor="w", pady=2)
        self.wx_card = tk.Label(tab, text="Đang lấy dữ liệu thời tiết…", bg="#203b50", fg="white",
                                font=("Segoe UI", 12), justify="left", anchor="w", padx=17, pady=15)
        self.wx_card.pack(fill="x", padx=21, pady=10)
        self.solar_label = tk.Label(tab, text="", bg=self.BG, fg=self.GOLD, font=("Segoe UI", 10, "bold"))
        self.solar_label.pack(anchor="w", padx=23, pady=8)
        self.action_button(tab, "Cập nhật hình nền ngay", self.apply_now)
        self.load_preview()

    def load_preview(self):
        if not DEFAULT_IMAGE or not DEFAULT_IMAGE.is_file():
            self.preview_label.config(text="Không tìm thấy ảnh mặc định", fg="white")
            return
        try:
            custom_day = str(CFG.get("phase_images", {}).get("day", "")).strip()
            preview_path = Path(custom_day) if custom_day and Path(custom_day).is_file() else DEFAULT_IMAGE
            with Image.open(preview_path) as im:
                im.thumbnail((300, 169), Image.Resampling.LANCZOS)
                self.preview_photo = ImageTk.PhotoImage(im.copy())
            self.preview_label.config(image=self.preview_photo)
        except Exception as exc:
            self.preview_label.config(text=f"Không xem trước được ảnh: {exc}", fg="white")

    def build_wallpaper_tab(self):
        tab = self.tabs[1]
        self.section_title(
            tab, "Quản lý bộ ảnh nền theo thời điểm",
            "Bộ q45–q92 bạn gửi là các bản JPEG nén ở chất lượng khác nhau của cùng một ảnh ban ngày, không phải 11 cảnh ánh sáng khác nhau. SUN TIME dùng ảnh gốc 8K chất lượng cao nhất làm ảnh ban ngày; không dùng các bản nén thấp để thay đổi giờ vì sẽ làm giảm chi tiết mà không tạo ra chuyển cảnh.",
        )
        self.v_wallpaper = self.checkbox(tab, "Tự động thay đổi hình nền theo vị trí Mặt Trời", "wallpaper_enabled")
        self.v_weather = self.checkbox(tab, "Điều chỉnh sắc độ rất nhẹ theo tình trạng mây/mưa (tùy chọn)", "weather_effects")
        self.phase_labels = {}
        self.phase_buttons = {}
        labels = [("dawn", "Bình minh"), ("day", "Ban ngày"), ("sunset", "Hoàng hôn"), ("night", "Ban đêm")]
        for key, label in labels:
            row = tk.Frame(tab, bg=self.BG)
            row.pack(fill="x", padx=21, pady=4)
            tk.Label(row, text=label, bg=self.BG, fg=self.TEXT, width=19, anchor="w",
                     font=("Segoe UI", 9)).pack(side="left")
            name = tk.Label(row, text=self.phase_photo_name(key), bg=self.BG, fg=self.MUTED,
                            anchor="w", font=("Segoe UI", 9))
            name.pack(side="left", fill="x", expand=True)
            self.phase_labels[key] = name
            btn = tk.Button(row, text="Chọn ảnh…", command=lambda k=key: self.choose_phase_photo(k),
                            bg="#31546b", fg="white", relief="flat", padx=10, pady=5)
            btn.pack(side="right")
            self.phase_buttons[key] = btn
        self.e_refresh = self.field(tab, "Chu kỳ cập nhật hình nền (giây)", CFG["refresh_seconds"])
        self.e_night = self.field(tab, "Độ sáng ban đêm (0,50–0,90)", CFG["night_dim"])
        tip = (
            "Khi chưa chọn ảnh riêng cho bình minh/hoàng hôn/ban đêm, ứng dụng chỉ áp dụng hiệu ứng ánh sáng nhẹ trên ảnh gốc. "
            "Vì ảnh gốc có mặt trời và phản chiếu cố định, hiệu ứng này không thể tạo ra cảnh đêm chân thực. "
            "Muốn chuyển cảnh thật, hãy chọn ảnh riêng có cùng bố cục cho từng thời điểm."
        )
        tk.Label(tab, text=tip, bg=self.BG, fg=self.MUTED, wraplength=720, justify="left",
                 font=("Segoe UI", 9)).pack(anchor="w", padx=21, pady=10)
        self.action_button(tab, "Lưu & áp dụng hình nền", self.save_wallpaper_settings)

    def phase_photo_name(self, key):
        path_text = str(CFG.get("phase_images", {}).get(key, "")).strip()
        if path_text and Path(path_text).is_file():
            return Path(path_text).name
        if key == "day":
            return "Ảnh gốc 8K do bạn cung cấp"
        return "Chưa có · Dùng ảnh gốc với hiệu ứng nhẹ"

    def choose_phase_photo(self, key):
        path = filedialog.askopenfilename(
            title="Chọn ảnh phong cảnh cho " + key,
            filetypes=[("Ảnh phong cảnh", "*.jpg *.jpeg *.png *.webp"), ("Tất cả tệp", "*.*")],
        )
        if not path:
            return
        try:
            saved = safe_copy_photo(path, key)
            CFG.setdefault("phase_images", {})[key] = saved
            save_config()
            self.phase_labels[key].config(text=self.phase_photo_name(key))
            if key == "day":
                self.load_preview()
            messagebox.showinfo(APP_NAME, f"Đã lưu ảnh cho mục {key}.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Không thể dùng ảnh này: {exc}")

    def build_location_tab(self):
        tab = self.tabs[2]
        self.section_title(tab, "Địa phương & dự báo thời tiết",
                           "Dữ liệu lấy từ Open-Meteo, không cần API key nhưng cần Internet. Tọa độ mặc định là điểm đại diện gần đúng khu vực Minh Hóa.")
        self.e_name = self.field(tab, "Tên địa phương", CFG["location_name"])
        self.e_lat = self.field(tab, "Vĩ độ", CFG["latitude"])
        self.e_lon = self.field(tab, "Kinh độ", CFG["longitude"])
        self.e_weather_refresh = self.field(tab, "Chu kỳ làm mới thời tiết (giây)", CFG["weather_refresh_seconds"])
        self.action_button(tab, "Lưu địa phương & cập nhật", self.save_location)

    def build_widget_tab(self):
        tab = self.tabs[3]
        self.section_title(tab, "Widget thời tiết trên màn hình",
                           "Kéo thanh tiêu đề để di chuyển widget; kéo góc dưới bên phải để thay đổi kích thước. Vị trí và kích thước được tự động lưu.")
        self.v_show_widget = self.checkbox(tab, "Hiển thị widget thời tiết", "show_widget")
        self.v_topmost = self.checkbox(tab, "Luôn hiển thị trên cửa sổ khác", "widget_topmost")
        self.v_startup = self.checkbox(tab, "Khởi động SUN TIME cùng Windows", "start_with_windows")
        self.e_widget_width = self.field(tab, "Chiều rộng (pixel)", CFG["widget_width"])
        self.e_widget_height = self.field(tab, "Chiều cao (pixel)", CFG["widget_height"])
        row = tk.Frame(tab, bg=self.BG)
        row.pack(fill="x", padx=21, pady=6)
        tk.Label(row, text="Độ trong suốt", bg=self.BG, fg=self.TEXT, width=27, anchor="w",
                 font=("Segoe UI", 9)).pack(side="left")
        self.widget_alpha = tk.DoubleVar(value=float(CFG["widget_alpha"]))
        tk.Scale(row, from_=0.55, to=1.0, resolution=0.05, orient="horizontal", variable=self.widget_alpha,
                 bg=self.BG, fg="white", troughcolor="#38566b", highlightthickness=0, length=310).pack(side="left")
        self.action_button(tab, "Lưu & áp dụng widget", self.save_widget_settings)

    def save_wallpaper_settings(self):
        try:
            refresh = max(120, int(self.e_refresh.get()))
            night_dim = float(self.e_night.get().replace(",", "."))
            if not 0.50 <= night_dim <= 0.90:
                raise ValueError("Độ sáng ban đêm phải nằm trong khoảng 0,50 đến 0,90.")
            CFG.update(
                wallpaper_enabled=self.v_wallpaper.get(),
                weather_effects=self.v_weather.get(),
                refresh_seconds=refresh,
                night_dim=night_dim,
            )
            save_config()
            if CFG["wallpaper_enabled"]:
                self.apply_now()
            messagebox.showinfo(APP_NAME, "Đã lưu thiết lập hình nền.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Thông số chưa hợp lệ: {exc}")

    def save_location(self):
        try:
            latitude = float(self.e_lat.get().replace(",", "."))
            longitude = float(self.e_lon.get().replace(",", "."))
            interval = max(300, int(self.e_weather_refresh.get()))
            if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
                raise ValueError("Tọa độ nằm ngoài giới hạn hợp lệ.")
            CFG.update(
                location_name=self.e_name.get().strip() or "Địa phương",
                latitude=latitude,
                longitude=longitude,
                weather_refresh_seconds=interval,
            )
            save_config()
            threading.Thread(target=self.safe_fetch_weather, daemon=True).start()
            messagebox.showinfo(APP_NAME, "Đã lưu địa phương. Thời tiết đang được cập nhật.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Không thể lưu: {exc}")

    def save_widget_settings(self):
        try:
            width = max(320, int(self.e_widget_width.get()))
            height = max(190, int(self.e_widget_height.get()))
            CFG.update(
                show_widget=self.v_show_widget.get(),
                widget_topmost=self.v_topmost.get(),
                start_with_windows=self.v_startup.get(),
                widget_width=width,
                widget_height=height,
                widget_alpha=float(self.widget_alpha.get()),
            )
            save_config()
            set_startup(CFG["start_with_windows"])
            if CFG["show_widget"]:
                self.show_widget()
            elif self.widget:
                self.widget.window.withdraw()
            messagebox.showinfo(APP_NAME, "Đã lưu thiết lập widget.")
        except Exception as exc:
            messagebox.showerror(APP_NAME, f"Không thể lưu: {exc}")

    def safe_fetch_weather(self):
        try:
            weather_fetch()
        except Exception as exc:
            self.set_status(f"Chưa tải được thời tiết: {exc}")

    def apply_now(self):
        self.set_status("Đang xử lý ảnh nền 8K…")
        def work():
            try:
                path, altitude, _azimuth, phase = render_wallpaper()
                set_desktop_wallpaper(path)
                self.set_status(f"{phase} · Mặt Trời {altitude:.1f}° · Đã áp dụng")
            except Exception as exc:
                self.set_status(f"Lỗi hình nền: {exc}")
        threading.Thread(target=work, daemon=True).start()

    def refresh_view(self):
        snapshot = weather_snapshot()
        if snapshot:
            forecast = "   |   ".join(
                f"{item['date'][8:10]}/{item['date'][5:7]}  {item['max']}°/{item['min']}°  ·  mưa {item['rain']}%"
                for item in snapshot["days"]
            )
            self.wx_card.config(text=(
                f"{snapshot['temperature']}°C  ·  {snapshot['desc']}\n"
                f"Cảm giác {snapshot['feels_like']}°C   |   Độ ẩm {snapshot['humidity']}%   |   Gió {snapshot['wind']} km/h\n\n"
                f"DỰ BÁO 3 NGÀY\n{forecast}"
            ))
        else:
            self.wx_card.config(text="Chưa có dữ liệu thời tiết. Kiểm tra Internet hoặc chờ lần cập nhật tiếp theo.")
        now = datetime.now().astimezone()
        altitude, azimuth = solar_position(now)
        phase, label = get_phase(altitude, azimuth)
        self.solar_label.config(text=f"{label}  ·  Độ cao Mặt Trời {altitude:.1f}°  ·  Phương vị {azimuth:.1f}°")
        try:
            self.root.after(60000, self.refresh_view)
        except tk.TclError:
            pass

    def show_widget(self):
        if not CFG.get("show_widget", True):
            if self.widget:
                self.widget.window.withdraw()
            return
        if self.widget:
            try:
                self.widget.window.destroy()
            except tk.TclError:
                pass
        self.widget = WeatherWidget(self)

    def show_main(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def on_close(self):
        # Keep background wallpaper automation running; user can restore via widget's gear.
        self.root.iconify()

    def run(self):
        self.root.mainloop()


def main():
    if sys.platform != "win32":
        print("SUN TIME được thiết kế cho Windows 10/11.")
        return
    try:
        set_startup(bool(CFG.get("start_with_windows", False)))
    except Exception:
        pass
    try:
        SunTimeApp().run()
    finally:
        STOP_EVENT.set()


if __name__ == "__main__":
    main()