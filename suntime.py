# SUN TIME 3.0.1 - Windows desktop wallpaper + local weather widget
# Copyright (c) 2026. Weather source: Open-Meteo (no API key).
from __future__ import annotations
import os, sys, json, math, time, random, threading, ctypes, urllib.request, urllib.parse
from datetime import datetime, timezone
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

APP_NAME = "SUN TIME"
ROOT = Path(os.environ.get("APPDATA", str(Path.home()))) / "SUN_TIME"
if getattr(sys, "frozen", False):
    RESOURCE = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
else:
    RESOURCE = Path(__file__).resolve().parent
ROOT.mkdir(parents=True, exist_ok=True)
CFG = ROOT / "config.json"
BASE_CANDIDATES = [RESOURCE / "landscape_base.jpg", RESOURCE / "landscape_8k.jpg", RESOURCE / "landscape_8k.png"]
BASE = next((p for p in BASE_CANDIDATES if p.exists()), None)
OUT = ROOT / "current_wallpaper.jpg"
API = "https://api.open-meteo.com/v1/forecast"

DEFAULTS = {
    "location_name": "Minh Hóa, Quảng Trị", "latitude": 17.59, "longitude": 105.93,
    "timezone": "Asia/Ho_Chi_Minh", "refresh_seconds": 300, "weather_refresh_seconds": 1800,
    "show_weather_widget": True, "widget_x": -20, "widget_y": 25, "widget_alpha": 0.93,
    "widget_width": 390, "widget_height": 210, "widget_font_size": 10,
    "start_with_windows": False, "wallpaper_enabled": True, "season_effects": True,
    "weather_effects": True,
    "season_months": {"Mùa khô": [2, 3, 4], "Mùa nắng nóng": [5, 6, 7, 8], "Mùa mưa": [9, 10, 11, 12, 1]}
}
WMO = {
    0: ("Trời quang", "☀"), 1: ("Ít mây", "🌤"), 2: ("Có mây từng phần", "⛅"),
    3: ("Nhiều mây", "☁"), 45: ("Sương mù", "🌫"), 48: ("Sương mù dày", "🌫"),
    51: ("Mưa phùn nhẹ", "🌦"), 53: ("Mưa phùn", "🌦"), 55: ("Mưa phùn dày", "🌧"),
    61: ("Mưa nhẹ", "🌦"), 63: ("Mưa vừa", "🌧"), 65: ("Mưa to", "🌧"),
    80: ("Mưa rào nhẹ", "🌦"), 81: ("Mưa rào", "🌧"), 82: ("Mưa rào mạnh", "⛈"),
    95: ("Dông", "⛈"), 96: ("Dông, mưa đá", "⛈"), 99: ("Dông mạnh", "⛈")
}

def load_cfg():
    cfg = DEFAULTS.copy()
    if CFG.exists():
        try:
            saved = json.loads(CFG.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                cfg.update(saved)
                # Migrate settings created by earlier SUN TIME prototypes.
                if "season_months" not in saved and isinstance(saved.get("local_seasons"), dict):
                    cfg["season_months"] = saved["local_seasons"]
                if isinstance(saved.get("widget_position"), dict):
                    pos = saved["widget_position"]
                    cfg["widget_x"] = pos.get("x", cfg["widget_x"])
                    cfg["widget_y"] = pos.get("y", cfg["widget_y"])
        except Exception:
            pass
    return cfg

CFG_DATA = load_cfg()
CFG_LOCK = threading.Lock()
WEATHER = None
WEATHER_LOCK = threading.Lock()
STOP = threading.Event()

def save_cfg():
    with CFG_LOCK:
        CFG.write_text(json.dumps(CFG_DATA, ensure_ascii=False, indent=2), encoding="utf-8")

def local_now():
    try:
        return datetime.now().astimezone()
    except Exception:
        return datetime.now()

def solar_position(dt):
    """Approximate solar altitude and azimuth from date, time, and local coordinates."""
    lat, lon = float(CFG_DATA["latitude"]), float(CFG_DATA["longitude"])
    utc = dt.astimezone(timezone.utc)
    n = utc.timetuple().tm_yday
    hour = utc.hour + utc.minute / 60 + utc.second / 3600
    gamma = 2 * math.pi / 365 * (n - 1 + (hour - 12) / 24)
    eq = 229.18 * (
        0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
        - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma)
    )
    dec = (
        0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma)
        - 0.006758 * math.cos(2 * gamma) + 0.000907 * math.sin(2 * gamma)
        - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma)
    )
    utc_offset = dt.utcoffset()
    offset_hours = utc_offset.total_seconds() / 3600 if utc_offset else 7.0
    offset = eq + 4 * lon - 60 * offset_hours
    tst = (dt.hour * 60 + dt.minute + dt.second / 60 + offset) % 1440
    ha = math.radians(tst / 4 - 180)
    lr = math.radians(lat)
    cz = math.sin(lr) * math.sin(dec) + math.cos(lr) * math.cos(dec) * math.cos(ha)
    alt = 90 - math.degrees(math.acos(max(-1, min(1, cz))))
    az = (math.degrees(math.atan2(
        math.sin(ha), math.cos(ha) * math.sin(lr) - math.tan(dec) * math.cos(lr)
    )) + 180) % 360
    return alt, az

def season_name(dt):
    months = CFG_DATA.get("season_months", DEFAULTS["season_months"])
    for name, vals in months.items():
        if dt.month in vals:
            return name
    return "Mùa chuyển tiếp"

def fetch_weather():
    params = {
        "latitude": CFG_DATA["latitude"], "longitude": CFG_DATA["longitude"],
        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,rain,showers,weather_code,cloud_cover,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "forecast_days": 3, "timezone": CFG_DATA.get("timezone", "Asia/Ho_Chi_Minh")
    }
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params), headers={"User-Agent": "SUN-TIME/3.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8"))
    with WEATHER_LOCK:
        globals()["WEATHER"] = {"data": data, "fetched": time.time()}
    return data

def weather_loop():
    while not STOP.is_set():
        try:
            fetch_weather()
        except Exception as e:
            print("Weather:", e)
        STOP.wait(max(300, int(CFG_DATA.get("weather_refresh_seconds", 1800))))

def render_wallpaper(dt):
    if not BASE:
        raise FileNotFoundError("Không tìm thấy ảnh phong cảnh nền.")
    im = Image.open(BASE).convert("RGB")
    w, h = im.size
    alt, az = solar_position(dt)
    season = season_name(dt)
    if alt < -6:
        bright, tint = 0.48, (0.68, 0.72, 0.92)
    elif alt < 8:
        t = (alt + 6) / 14
        bright = 0.50 + 0.47 * t
        tint = (0.76 + 0.24 * t, 0.68 + 0.30 * t, 0.90 + 0.10 * t)
    else:
        bright = min(1.08, 0.97 + max(0, alt - 8) / 90 * 0.11)
        tint = (1, 1, 1)

    if CFG_DATA.get("season_effects", True):
        grading = CFG_DATA.get("season_grading", {})
        defaults = {
            "Mùa mưa": {"brightness": 0.94, "saturation": 0.92},
            "Mùa khô": {"brightness": 1.00, "saturation": 1.04},
            "Mùa nắng nóng": {"brightness": 1.02, "saturation": 1.06},
            "Mùa chuyển tiếp": {"brightness": 1.00, "saturation": 1.00}
        }
        grade = {**defaults.get(season, defaults["Mùa chuyển tiếp"]), **grading.get(season, {})}
        bright *= max(0.5, min(1.5, float(grade.get("brightness", 1.0))))
        im = ImageEnhance.Color(im).enhance(max(0.0, min(2.0, float(grade.get("saturation", 1.0)))))
    im = ImageEnhance.Brightness(im).enhance(bright)
    r, g, b = im.split()
    im = Image.merge("RGB", (
        ImageEnhance.Brightness(r).enhance(tint[0]),
        ImageEnhance.Brightness(g).enhance(tint[1]),
        ImageEnhance.Brightness(b).enhance(tint[2])
    ))

    with WEATHER_LOCK:
        snap = WEATHER
    cur = (snap or {}).get("data", {}).get("current", {})
    code = int(cur.get("weather_code", 0) or 0)
    clouds = float(cur.get("cloud_cover", 0) or 0)
    rain = float(cur.get("precipitation", 0) or 0) + float(cur.get("showers", 0) or 0)
    if CFG_DATA.get("weather_effects", True):
        if code in (45, 48) or (clouds > 85 and rain < 0.2):
            im = Image.blend(im, Image.new("RGB", (w, h), (125, 139, 151)), 0.19)
        elif clouds > 55:
            im = Image.blend(im, Image.new("RGB", (w, h), (155, 164, 171)), min(0.19, clouds / 600))
        if rain > 0.1 or code in [51, 53, 55, 61, 63, 65, 80, 81, 82, 95, 96, 99]:
            layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(layer)
            random.seed(dt.strftime("%Y%m%d%H"))
            for _ in range(min(1600, max(300, w * h // 30000))):
                x = random.randrange(w)
                y = random.randrange(h)
                ln = random.randrange(10, 28)
                d.line((x, y, x - 4, y + ln), fill=(210, 225, 240, random.randrange(22, 58)), width=max(1, w // 5000))
            im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")

    if -6 < alt < 12:
        glow = max(0, 1 - abs(alt - 2) / 10) * 0.12
        im = Image.blend(im, Image.new("RGB", (w, h), (255, 145, 80)), glow)

    # Subtle sun glow; azimuth and altitude come from astronomical calculations.
    if alt > -1:
        progress = max(0, min(1, (az - 60) / 240))
        x = int(w * (0.12 + 0.76 * progress))
        y = int(h * (0.43 - 0.31 * max(0, min(1, alt / 75))))
        radius = max(14, int(w * 0.006))
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for rr, aa in [(radius * 5, 12), (radius * 3, 24), (radius * 2, 40), (radius, 155)]:
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(255, 194, 105, aa))
        layer = layer.filter(ImageFilter.GaussianBlur(max(5, radius // 2)))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")

    if alt < -8:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        random.seed(22)
        for _ in range(180):
            x = random.randrange(w)
            y = random.randrange(int(h * 0.45))
            rr = random.choice([1, 2, 3])
            d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=(235, 240, 255, random.randint(35, 100)))
        im = Image.alpha_composite(im.convert("RGBA"), layer).convert("RGB")

    im.save(OUT, "JPEG", quality=94, subsampling=0, optimize=True)
    return alt, az, season, code

def set_wallpaper(path):
    if sys.platform == "win32":
        # SPI_SETDESKWALLPAPER; pass a wide-character pointer explicitly.
        return bool(ctypes.windll.user32.SystemParametersInfoW(20, 0, ctypes.c_wchar_p(str(path)), 1 | 2))
    return False

def wallpaper_loop(status_callback=None):
    while not STOP.is_set():
        if CFG_DATA.get("wallpaper_enabled", True):
            try:
                now = local_now()
                alt, az, season, code = render_wallpaper(now)
                set_wallpaper(OUT)
                if status_callback:
                    status_callback(f"{now:%H:%M} · Mặt Trời {alt:.1f}° · {season}")
            except Exception as e:
                print("Wallpaper:", e)
        STOP.wait(max(60, int(CFG_DATA.get("refresh_seconds", 300))))

def weather_snapshot():
    with WEATHER_LOCK:
        snap = WEATHER
    if not snap:
        return None
    d = snap["data"]
    c = d.get("current", {})
    daily = d.get("daily", {})
    code = int(c.get("weather_code", 0) or 0)
    desc, ico = WMO.get(code, ("Thời tiết thay đổi", "🌤"))
    days = []
    for i, date in enumerate(daily.get("time", [])[:3]):
        co = int((daily.get("weather_code") or [0] * 3)[i] or 0)
        de, ic = WMO.get(co, ("Thời tiết thay đổi", "🌤"))
        days.append({
            "date": date, "desc": de, "icon": ic,
            "max": (daily.get("temperature_2m_max") or ["-"] * 3)[i],
            "min": (daily.get("temperature_2m_min") or ["-"] * 3)[i],
            "rain": (daily.get("precipitation_probability_max") or ["-"] * 3)[i]
        })
    return {
        "temp": c.get("temperature_2m", "--"), "feels": c.get("apparent_temperature", "--"),
        "humidity": c.get("relative_humidity_2m", "--"), "wind": c.get("wind_speed_10m", "--"),
        "desc": desc, "icon": ico, "days": days,
        "updated": datetime.fromtimestamp(snap["fetched"]).strftime("%H:%M")
    }

class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("SUN TIME – Hình nền thông minh")
        self.root.geometry("760x610")
        self.root.minsize(700, 560)
        self.root.configure(bg="#101d2b")
        self.root.protocol("WM_DELETE_WINDOW", self.hide_main)
        self.widget = None
        self.status = tk.StringVar(value="Đang khởi tạo…")
        self.build_ui()
        threading.Thread(target=weather_loop, daemon=True).start()
        threading.Thread(target=wallpaper_loop, daemon=True).start()
        self.root.after(1800, self.refresh_dashboard)
        if CFG_DATA.get("show_weather_widget", True):
            self.root.after(2200, self.show_widget)

    def build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#101d2b", borderwidth=0)
        style.configure("TNotebook.Tab", padding=(15, 9), background="#20364b", foreground="white")
        style.map("TNotebook.Tab", background=[("selected", "#31516d")])
        top = tk.Frame(self.root, bg="#14283b", padx=22, pady=18)
        top.pack(fill="x")
        tk.Label(top, text="☀  SUN TIME", font=("Segoe UI", 23, "bold"), fg="#f5c66a", bg="#14283b").pack(anchor="w")
        tk.Label(top, text="Hành trình Mặt Trời · Thời tiết địa phương · Minh Hóa, Quảng Trị",
                 font=("Segoe UI", 10), fg="#d6e3ef", bg="#14283b").pack(anchor="w", pady=(3, 0))
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=18, pady=16)
        self.tab_home = tk.Frame(self.nb, bg="#101d2b")
        self.tab_wall = tk.Frame(self.nb, bg="#101d2b")
        self.tab_weather = tk.Frame(self.nb, bg="#101d2b")
        self.tab_widget = tk.Frame(self.nb, bg="#101d2b")
        self.nb.add(self.tab_home, text="Tổng quan")
        self.nb.add(self.tab_wall, text="Hình nền")
        self.nb.add(self.tab_weather, text="Thời tiết & địa phương")
        self.nb.add(self.tab_widget, text="Widget")
        self.build_home()
        self.build_wall()
        self.build_weather()
        self.build_widget_settings()
        foot = tk.Frame(self.root, bg="#14283b", padx=18, pady=9)
        foot.pack(fill="x")
        tk.Label(foot, textvariable=self.status, fg="#b9c9d8", bg="#14283b", font=("Segoe UI", 9)).pack(side="left")
        tk.Button(foot, text="Mở widget", command=self.show_widget, bg="#e7b957", fg="#14283b",
                  relief="flat", padx=12).pack(side="right")

    def section(self, parent, title, subtitle=None):
        tk.Label(parent, text=title, bg="#101d2b", fg="white", font=("Segoe UI", 15, "bold")).pack(
            anchor="w", padx=20, pady=(18, 4))
        if subtitle:
            tk.Label(parent, text=subtitle, bg="#101d2b", fg="#aebfd0", font=("Segoe UI", 9),
                     wraplength=650, justify="left").pack(anchor="w", padx=20, pady=(0, 10))

    def field(self, parent, label, value):
        row = tk.Frame(parent, bg="#101d2b")
        row.pack(fill="x", padx=20, pady=5)
        tk.Label(row, text=label, bg="#101d2b", fg="#d8e4ef", width=24, anchor="w").pack(side="left")
        ent = tk.Entry(row, bg="#20364b", fg="white", insertbackground="white", relief="flat")
        ent.insert(0, str(value))
        ent.pack(side="left", fill="x", expand=True, ipady=7)
        return ent

    def check(self, parent, label, key):
        v = tk.BooleanVar(value=bool(CFG_DATA.get(key, False)))
        tk.Checkbutton(parent, text=label, variable=v, bg="#101d2b", fg="#e4edf5",
                       selectcolor="#20364b", activebackground="#101d2b",
                       activeforeground="white").pack(anchor="w", padx=22, pady=4)
        return v

    def build_home(self):
        self.section(self.tab_home, "Chào mừng đến với SUN TIME",
                     "Ứng dụng tự điều chỉnh hình nền theo vị trí Mặt Trời, mùa và thời tiết thực tế. Mọi thao tác đều thực hiện tại đây.")
        self.weather_card = tk.Label(self.tab_home, text="Đang lấy dữ liệu thời tiết…", bg="#20364b",
                                     fg="white", font=("Segoe UI", 15), justify="left", anchor="w",
                                     padx=18, pady=18)
        self.weather_card.pack(fill="x", padx=20, pady=12)
        tk.Label(self.tab_home, text="Tính năng", bg="#101d2b", fg="#f5c66a",
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=20, pady=(12, 4))
        for item in [
            "• Hình nền thay đổi theo giờ Mặt Trời và điều kiện thời tiết.",
            "• Widget dự báo 3 ngày có thể kéo, đổi kích thước và độ trong suốt.",
            "• Tự động lưu tùy chỉnh và có thể khởi động cùng Windows."
        ]:
            tk.Label(self.tab_home, text=item, bg="#101d2b", fg="#d7e3ed", font=("Segoe UI", 10)).pack(
                anchor="w", padx=24, pady=3)

    def build_wall(self):
        self.section(self.tab_wall, "Tùy chỉnh hình nền", "Chọn cách SUN TIME cập nhật hình nền máy tính.")
        self.v_wall = self.check(self.tab_wall, "Bật tự động thay đổi hình nền", "wallpaper_enabled")
        self.v_season = self.check(self.tab_wall, "Áp dụng sắc độ theo mùa địa phương", "season_effects")
        self.v_weather = self.check(self.tab_wall, "Điều chỉnh ánh sáng theo thời tiết thực tế", "weather_effects")
        self.e_refresh = self.field(self.tab_wall, "Chu kỳ cập nhật (giây)", CFG_DATA["refresh_seconds"])
        tk.Button(self.tab_wall, text="Lưu thiết lập hình nền", command=self.save_wall,
                  bg="#e7b957", fg="#14283b", relief="flat", padx=16, pady=8).pack(anchor="e", padx=20, pady=18)

    def build_weather(self):
        self.section(self.tab_weather, "Địa phương & thời tiết",
                     "Dữ liệu dự báo lấy từ Open-Meteo, cần kết nối Internet và không yêu cầu API key.")
        self.e_location = self.field(self.tab_weather, "Tên địa phương", CFG_DATA["location_name"])
        self.e_lat = self.field(self.tab_weather, "Vĩ độ", CFG_DATA["latitude"])
        self.e_lon = self.field(self.tab_weather, "Kinh độ", CFG_DATA["longitude"])
        self.e_weather_refresh = self.field(self.tab_weather, "Làm mới thời tiết (giây)", CFG_DATA["weather_refresh_seconds"])
        tk.Label(self.tab_weather,
                 text="Phân mùa hiệu ứng tham khảo tại Minh Hóa: mùa khô (tháng 2–4), mùa nắng nóng (tháng 5–8), mùa mưa (tháng 9–1). Có thể tinh chỉnh theo thực tế địa phương.",
                 bg="#101d2b", fg="#aebfd0", wraplength=650, justify="left").pack(anchor="w", padx=20, pady=12)
        tk.Button(self.tab_weather, text="Lưu địa phương & cập nhật thời tiết", command=self.save_weather,
                  bg="#e7b957", fg="#14283b", relief="flat", padx=16, pady=8).pack(anchor="e", padx=20, pady=12)

    def build_widget_settings(self):
        self.section(self.tab_widget, "Widget dự báo thời tiết",
                     "Widget nổi trên màn hình, kéo thanh tiêu đề để di chuyển. Kéo góc dưới bên phải để đổi kích thước.")
        self.v_show = self.check(self.tab_widget, "Hiển thị widget khi khởi động", "show_weather_widget")
        self.v_startup = self.check(self.tab_widget, "Tự khởi động SUN TIME cùng Windows", "start_with_windows")
        self.e_width = self.field(self.tab_widget, "Chiều rộng (pixel)", CFG_DATA["widget_width"])
        self.e_font = self.field(self.tab_widget, "Cỡ chữ", CFG_DATA["widget_font_size"])
        row = tk.Frame(self.tab_widget, bg="#101d2b")
        row.pack(fill="x", padx=20, pady=8)
        tk.Label(row, text="Độ trong suốt", bg="#101d2b", fg="#d8e4ef", width=24, anchor="w").pack(side="left")
        self.alpha = tk.DoubleVar(value=float(CFG_DATA["widget_alpha"]))
        tk.Scale(row, from_=0.55, to=1.0, resolution=0.05, orient="horizontal", variable=self.alpha,
                 bg="#101d2b", fg="white", highlightthickness=0, length=280).pack(side="left")
        tk.Button(self.tab_widget, text="Lưu & áp dụng widget", command=self.save_widget,
                  bg="#e7b957", fg="#14283b", relief="flat", padx=16, pady=8).pack(anchor="e", padx=20, pady=18)

    def refresh_dashboard(self):
        s = weather_snapshot()
        if s:
            days = "   |   ".join([
                f"{datetime.fromisoformat(d['date']).strftime('%d/%m')} {d['icon']} {d['max']}°/{d['min']}° · mưa {d['rain']}%"
                for d in s["days"]
            ])
            self.weather_card.config(text=(
                f"{s['icon']}  {s['temp']}°C  ·  {s['desc']}\n"
                f"Cảm giác {s['feels']}°C  |  Ẩm {s['humidity']}%  |  Gió {s['wind']} km/h\n\n"
                f"DỰ BÁO 3 NGÀY\n{days}"
            ))
        else:
            self.weather_card.config(text="Chưa có dữ liệu thời tiết. SUN TIME sẽ tự thử kết nối lại.")
        now = local_now()
        alt, _ = solar_position(now)
        self.status.set(f"{now:%d/%m/%Y %H:%M} · Độ cao Mặt Trời {alt:.1f}° · {season_name(now)}")
        self.root.after(60000, self.refresh_dashboard)

    def save_wall(self):
        try:
            CFG_DATA.update({
                "wallpaper_enabled": self.v_wall.get(), "season_effects": self.v_season.get(),
                "weather_effects": self.v_weather.get(), "refresh_seconds": max(60, int(self.e_refresh.get()))
            })
            save_cfg()
            messagebox.showinfo(APP_NAME, "Đã lưu thiết lập hình nền.")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Giá trị chưa hợp lệ: {e}")

    def save_weather(self):
        try:
            lat = float(self.e_lat.get())
            lon = float(self.e_lon.get())
            interval = max(300, int(self.e_weather_refresh.get()))
            if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                raise ValueError("Tọa độ ngoài phạm vi hợp lệ.")
            CFG_DATA.update({
                "location_name": self.e_location.get().strip() or "Địa phương",
                "latitude": lat, "longitude": lon, "weather_refresh_seconds": interval
            })
            save_cfg()
            threading.Thread(target=self.safe_fetch, daemon=True).start()
            messagebox.showinfo(APP_NAME, "Đã lưu địa phương. Dữ liệu thời tiết đang được cập nhật.")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Không thể lưu: {e}")

    def safe_fetch(self):
        try:
            fetch_weather()
        except Exception as e:
            print(e)

    def save_widget(self):
        try:
            CFG_DATA.update({
                "show_weather_widget": self.v_show.get(),
                "start_with_windows": self.v_startup.get(),
                "widget_width": max(280, int(self.e_width.get())),
                "widget_font_size": max(8, min(16, int(self.e_font.get()))),
                "widget_alpha": float(self.alpha.get())
            })
            save_cfg()
            set_startup(self.v_startup.get())
            self.show_widget()
            messagebox.showinfo(APP_NAME, "Đã lưu thiết lập widget.")
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Giá trị chưa hợp lệ: {e}")

    def show_widget(self):
        if not CFG_DATA.get("show_weather_widget", True):
            if self.widget:
                self.widget.win.withdraw()
            return
        if self.widget:
            self.widget.win.destroy()
        self.widget = WeatherWidget(self.root)

    def hide_main(self):
        self.root.iconify()

class WeatherWidget:
    def __init__(self, root):
        self.root = root
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.attributes("-alpha", float(CFG_DATA.get("widget_alpha", 0.93)))
        self.bg = "#142538"
        self.fg = "#F3F7FC"
        self.muted = "#B7C7D8"
        self.width = int(CFG_DATA.get("widget_width", 390))
        self.font = int(CFG_DATA.get("widget_font_size", 10))
        self.frame = tk.Frame(self.win, bg=self.bg, highlightthickness=1, highlightbackground="#49647D")
        self.frame.pack(fill="both", expand=True)
        self.header = tk.Frame(self.frame, bg="#203B55")
        self.header.pack(fill="x")
        self.title = tk.Label(
            self.header, text=f"☀  SUN TIME  |  {CFG_DATA['location_name'].upper()}",
            bg="#203B55", fg=self.fg, font=("Segoe UI", self.font, "bold"), padx=10, pady=7
        )
        self.title.pack(side="left")
        self.btn = tk.Label(self.header, text="⚙", bg="#203B55", fg=self.muted,
                            font=("Segoe UI", 12), padx=8, cursor="hand2")
        self.btn.pack(side="right")
        self.btn.bind("<Button-1>", lambda e: self.root.deiconify())
        self.close = tk.Label(self.header, text="×", bg="#203B55", fg=self.muted,
                              font=("Segoe UI", 14, "bold"), padx=9, cursor="hand2")
        self.close.pack(side="right")
        self.close.bind("<Button-1>", lambda e: self.win.withdraw())
        self.body = tk.Frame(self.frame, bg=self.bg, padx=12, pady=9)
        self.body.pack(fill="both", expand=True)
        self.current = tk.Label(self.body, text="Đang tải thời tiết…", bg=self.bg, fg=self.fg,
                                font=("Segoe UI", self.font + 4, "bold"), justify="left", anchor="w")
        self.current.pack(fill="x")
        self.details = tk.Label(self.body, text="", bg=self.bg, fg=self.muted,
                                font=("Segoe UI", self.font - 1), justify="left", anchor="w")
        self.details.pack(fill="x", pady=(4, 7))
        tk.Frame(self.body, bg="#49647D", height=1).pack(fill="x", pady=3)
        self.days = tk.Label(self.body, text="", bg=self.bg, fg=self.fg,
                             font=("Segoe UI", self.font - 1), justify="left", anchor="w")
        self.days.pack(fill="x")
        self.foot = tk.Label(self.body, text="Nguồn Open-Meteo · Tự động cập nhật",
                             bg=self.bg, fg=self.muted, font=("Segoe UI", 8), anchor="w")
        self.foot.pack(fill="x", pady=(6, 0))
        self.grip = tk.Label(self.frame, text="◢", bg=self.bg, fg="#91A9BE", cursor="size_nw_se")
        self.grip.pack(anchor="se", padx=3, pady=1)
        self.grip.bind("<B1-Motion>", self.resize)
        for widget in (self.header, self.title):
            widget.bind("<Button-1>", self.start_drag)
            widget.bind("<B1-Motion>", self.drag)
            widget.bind("<ButtonRelease-1>", self.finish_drag)
        self.drag_offset = (0, 0)
        posx = CFG_DATA.get("widget_x", -20)
        posy = CFG_DATA.get("widget_y", 25)
        self.win.update_idletasks()
        sw = self.win.winfo_screenwidth()
        x = sw - self.width - 20 if int(posx) < 0 else int(posx)
        height = int(CFG_DATA.get("widget_height", 210))
        self.win.geometry(f"{self.width}x{height}+{x}+{int(posy)}")
        self.refresh_ui()

    def start_drag(self, e):
        self.drag_offset = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def drag(self, e):
        x = max(0, e.x_root - self.drag_offset[0])
        y = max(0, e.y_root - self.drag_offset[1])
        self.win.geometry(f"+{x}+{y}")

    def finish_drag(self, e):
        CFG_DATA.update({"widget_x": self.win.winfo_x(), "widget_y": self.win.winfo_y()})
        save_cfg()

    def resize(self, e):
        w = max(280, e.x_root - self.win.winfo_rootx())
        h = max(170, e.y_root - self.win.winfo_rooty())
        self.win.geometry(f"{w}x{h}")
        CFG_DATA["widget_width"] = w
        CFG_DATA["widget_height"] = h
        save_cfg()

    def refresh_ui(self):
        s = weather_snapshot()
        if s:
            self.current.config(text=f"{s['icon']}  {s['temp']}°C  |  {s['desc']}\nCảm giác như {s['feels']}°C")
            self.details.config(text=f"Độ ẩm {s['humidity']}%     Gió {s['wind']} km/h")
            lines = ["DỰ BÁO 3 NGÀY TỚI"]
            for d in s["days"]:
                day = datetime.fromisoformat(d["date"]).strftime("%d/%m")
                lines.append(f"{day}  {d['icon']} {d['max']}° / {d['min']}°   Mưa {d['rain']}%")
            self.days.config(text="\n".join(lines))
            self.foot.config(text=f"Open-Meteo · Cập nhật {s['updated']}")
        else:
            self.current.config(text="Đang chờ dữ liệu thời tiết…")
            self.details.config(text="Kiểm tra kết nối Internet nếu kéo dài.")
        self.win.after(60000, self.refresh_ui)

def set_startup(enabled):
    if sys.platform != "win32":
        return
    import winreg
    key = winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        r"Software\Microsoft\Windows\CurrentVersion\Run",
        0, winreg.KEY_SET_VALUE
    )
    if enabled:
        exe = f'"{Path(sys.executable).resolve()}"' if getattr(sys, "frozen", False) else f'"{sys.executable}" "{Path(__file__).resolve()}"'
        winreg.SetValueEx(key, "SUN_TIME", 0, winreg.REG_SZ, exe)
    else:
        try:
            winreg.DeleteValue(key, "SUN_TIME")
        except FileNotFoundError:
            pass
    winreg.CloseKey(key)

def main():
    if sys.platform != "win32":
        print("SUN TIME dành cho Windows 10/11")
        return
    try:
        set_startup(bool(CFG_DATA.get("start_with_windows", False)))
    except Exception:
        pass
    App().root.mainloop()

if __name__ == "__main__":
    main()
