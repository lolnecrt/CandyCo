# -*- coding: utf-8 -*-
"""Окно «Моё наследие». Папки только те, что человек выбрал у себя."""
import json
import os
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

VERSION = "2"
PORT = 8788
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
TEXTS = {".txt", ".md"}
AUDIO = {".mp3", ".wav", ".ogg", ".flac"}
VIDEO = {".mp4", ".mov", ".webm", ".mkv"}
NOTES = ("о.txt", "readme.txt", "README.txt", "описание.txt", "readme.md", "README.md")


def resource_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parent


HERE = resource_dir()
ICON = HERE / "иконка.ico"


def config_file() -> Path:
    base = Path(os.environ.get("APPDATA", str(Path.home()))) / "Моё наследие"
    base.mkdir(parents=True, exist_ok=True)
    return base / "корень.txt"


def load_root() -> Path | None:
    file = config_file()
    if not file.is_file():
        return None
    raw = file.read_text(encoding="utf-8").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_dir():
        return None
    return path


def save_root(path: Path):
    config_file().write_text(str(path.resolve()), encoding="utf-8")


def clean_name(name: str) -> str:
    name = " ".join(name.split()).strip().rstrip(".")
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "")
    return name[:80]


def pick_directory() -> str:
    import tkinter as tk
    from tkinter import filedialog

    window = tk.Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    chosen = filedialog.askdirectory(title="Папка «Моё наследие»")
    window.destroy()
    return chosen or ""


def safe_child(name: str) -> Path | None:
    root = load_root()
    if root is None or not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    folder = (root / name).resolve()
    try:
        folder.relative_to(root.resolve())
    except ValueError:
        return None
    if not folder.is_dir():
        return None
    return folder


def walk_files(folder: Path):
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [name for name in dirnames if not name.startswith(".")]
        for name in filenames:
            if name.startswith("."):
                continue
            yield Path(dirpath) / name


def kind_counts(folder: Path):
    counts = {"image": 0, "text": 0, "audio": 0, "video": 0, "other": 0}
    for path in walk_files(folder):
        ext = path.suffix.lower()
        if ext in IMAGES:
            counts["image"] += 1
        elif ext in TEXTS:
            counts["text"] += 1
        elif ext in AUDIO:
            counts["audio"] += 1
        elif ext in VIDEO:
            counts["video"] += 1
        else:
            counts["other"] += 1
    return counts


def first_image(folder: Path) -> Path | None:
    found = [path for path in walk_files(folder) if path.suffix.lower() in IMAGES]
    found.sort(key=lambda path: path.name.lower())
    return found[0] if found else None


def note_text(folder: Path) -> str:
    for name in NOTES:
        file = folder / name
        if not file.is_file():
            continue
        text = file.read_text(encoding="utf-8", errors="replace").strip()
        if not text:
            continue
        paragraph = text.split("\n\n", 1)[0].replace("\n", " ").strip()
        return paragraph[:280]
    return ""


def summary(counts: dict) -> str:
    parts = []
    names = (
        ("image", "картинки"),
        ("text", "тексты"),
        ("audio", "звук"),
        ("video", "видео"),
        ("other", "другие файлы"),
    )
    for key, label in names:
        if counts[key]:
            parts.append(f"{counts[key]} {label}")
    if not parts:
        return "Папка пока пустая."
    return "Внутри: " + ", ".join(parts) + "."


def project_row(folder: Path):
    counts = kind_counts(folder)
    image = first_image(folder)
    text = note_text(folder) or summary(counts)
    shots = []
    for path in sorted(walk_files(folder), key=lambda item: item.name.lower()):
        if path.suffix.lower() not in IMAGES:
            continue
        rel = path.relative_to(folder).as_posix()
        shots.append({"file": rel, "caption": path.stem})
        if len(shots) == 12:
            break
    stamp = folder.stat().st_mtime
    return {
        "id": folder.name,
        "title": folder.name,
        "about": text,
        "picture": f"/media/{quote(folder.name)}" if image else "",
        "scheme": "" if image else f"/scheme/{quote(folder.name)}",
        "shots": [
            {"file": f"/shot/{quote(folder.name)}/{quote(shot['file'])}", "caption": shot["caption"]}
            for shot in shots
        ],
        "when": datetime.fromtimestamp(stamp).strftime("%d.%m.%Y %H:%M"),
        "stamp": int(stamp),
    }


def snapshot():
    root = load_root()
    if root is None:
        return {"needRoot": True, "when": "", "token": 0, "projects": []}
    rows = []
    for item in sorted(root.iterdir(), key=lambda path: path.name.lower()):
        if item.is_dir() and not item.name.startswith("."):
            rows.append(project_row(item))
    token = max((row["stamp"] for row in rows), default=0)
    return {
        "needRoot": False,
        "root": str(root),
        "when": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "token": token,
        "projects": rows,
    }


def scheme_svg(folder: Path) -> bytes:
    counts = kind_counts(folder)
    marks = [
        ("image", counts["image"], "80,70"),
        ("text", counts["text"], "180,70"),
        ("audio", counts["audio"], "80,150"),
        ("video", counts["video"], "180,150"),
    ]
    circles = []
    for _key, count, center in marks:
        x, y = center.split(",")
        radius = 8 + min(count, 8) * 3
        opacity = 0.35 if count == 0 else 0.9
        circles.append(
            f'<circle cx="{x}" cy="{y}" r="{radius}" fill="none" stroke="#E7EBF0" '
            f'stroke-width="1.6" stroke-opacity="{opacity}"/>'
        )
        if count:
            circles.append(
                f'<text x="{x}" y="{int(y) + 4}" text-anchor="middle" '
                f'font-family="Cormorant, serif" font-size="12" fill="#E7EBF0">{count}</text>'
            )
    body = "\n".join(circles)
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 220">'
        f"{body}</svg>"
    )
    return svg.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def send_bytes(self, body: bytes, content_type: str, code=200):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, payload, code=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_bytes(body, "application/json; charset=utf-8", code)

    def do_GET(self):
        path = unquote(urlparse(self.path).path)
        if path == "/api/root":
            root = load_root()
            self.send_json({"path": "" if root is None else str(root), "name": "" if root is None else root.name})
            return
        if path == "/api/projects":
            self.send_json(snapshot())
            return
        if path.startswith("/scheme/"):
            folder = safe_child(path[len("/scheme/"):])
            if folder is None:
                self.send_error(404)
                return
            self.send_bytes(scheme_svg(folder), "image/svg+xml")
            return
        if path.startswith("/media/"):
            folder = safe_child(path[len("/media/"):])
            image = None if folder is None else first_image(folder)
            if image is None:
                self.send_error(404)
                return
            self.send_bytes(image.read_bytes(), image_type(image))
            return
        if path.startswith("/shot/"):
            rest = path[len("/shot/"):]
            if "/" not in rest:
                self.send_error(404)
                return
            name, rel = rest.split("/", 1)
            folder = safe_child(name)
            file = safe_image(folder, rel) if folder else None
            if file is None:
                self.send_error(404)
                return
            self.send_bytes(file.read_bytes(), image_type(file))
            return
        if path in ("/", "/index.html"):
            self.send_bytes((HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if path == "/фон-сталь.jpg":
            self.send_bytes((HERE / "фон-сталь.jpg").read_bytes(), "image/jpeg")
            return
        if path.startswith("/icons/"):
            file = safe_static(HERE / "icons", path[len("/icons/"):])
            if file and file.suffix == ".png":
                self.send_bytes(file.read_bytes(), "image/png")
                return
        if path.startswith("/fonts/"):
            file = safe_static(HERE / "fonts", path[len("/fonts/"):])
            if file:
                self.send_bytes(file.read_bytes(), "font/woff2")
                return
        self.send_error(404)

    def do_POST(self):
        route = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0") or 0)
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self.send_json({"ok": False}, 400)
            return
        if route == "/api/root":
            action = str(payload.get("action", ""))
            if action == "pick":
                chosen = pick_directory()
                if not chosen:
                    self.send_json({"ok": False, "cancel": True})
                    return
                path = Path(chosen)
                if not path.is_dir():
                    self.send_json({"ok": False}, 400)
                    return
                save_root(path)
                self.send_json({"ok": True, "path": str(path), "name": path.name})
                return
            if action == "create":
                name = clean_name(str(payload.get("name", "")))
                if not name:
                    self.send_json({"ok": False, "error": "нужно имя"}, 400)
                    return
                parent = pick_directory()
                if not parent:
                    self.send_json({"ok": False, "cancel": True})
                    return
                path = Path(parent) / name
                path.mkdir(parents=True, exist_ok=True)
                save_root(path)
                self.send_json({"ok": True, "path": str(path), "name": path.name})
                return
            self.send_json({"ok": False}, 400)
            return
        if route == "/api/open":
            folder = safe_child(str(payload.get("id", "")))
            if folder is None:
                self.send_json({"ok": False}, 400)
                return
            os.startfile(folder)
            self.send_json({"ok": True})
            return
        self.send_error(404)


def image_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".png":
        return "image/png"
    if ext == ".gif":
        return "image/gif"
    if ext == ".webp":
        return "image/webp"
    if ext == ".svg":
        return "image/svg+xml"
    return "image/jpeg"


def safe_image(folder: Path, rel: str) -> Path | None:
    if not rel or rel.startswith("/") or ".." in rel.replace("\\", "/").split("/"):
        return None
    path = (folder / rel).resolve()
    try:
        path.relative_to(folder.resolve())
    except ValueError:
        return None
    if not path.is_file() or path.suffix.lower() not in IMAGES:
        return None
    return path


def safe_static(folder: Path, name: str):
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    path = (folder / name).resolve()
    try:
        path.relative_to(folder.resolve())
    except ValueError:
        return None
    if not path.is_file():
        return None
    return path


def _fail(text: str):
    folder = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    try:
        (folder / "ошибка.txt").write_text(text, encoding="utf-8")
    except OSError:
        pass
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "Моё наследие", 0x10)
    except Exception:
        print(text)


def main():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        _fail("Программа уже открыта. Закрой прежнее окно и запусти ещё раз.")
        return
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{PORT}/"
    try:
        import webview
        window_kwargs = dict(
            title="Моё наследие",
            url=url,
            width=1180,
            height=840,
            min_size=(900, 640),
            background_color="#C6CACD",
        )
        webview.create_window(**window_kwargs)
        webview.start(gui="edgechromium")
    except Exception as error:
        _fail(str(error))
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
