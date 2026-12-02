# -*- coding: utf-8 -*-
"""Окно «Отдача». Папки только те, что человек выбрал у себя."""
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

VERSION = "5"
PORT = 8788
VERSION_URL = "https://raw.githubusercontent.com/lolnecrt/CandyCo/main/VERSION"
SETUP_URL = "https://raw.githubusercontent.com/lolnecrt/CandyCo/main/Setup.exe"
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
    base = Path(os.environ.get("APPDATA", str(Path.home()))) / "Отдача"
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


def forget_root():
    file = config_file()
    try:
        file.unlink()
    except OSError:
        pass


def clean_name(name: str) -> str:
    name = " ".join(name.split()).strip().rstrip(".")
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "")
    return name[:80]


def desktop_dir() -> str:
    import ctypes
    buffer = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 0, None, 0, buffer) == 0 and buffer.value:
        return buffer.value
    return str(Path.home() / "Desktop")


def pick_directory(title: str) -> str:
    import tkinter as tk
    from tkinter import filedialog

    window = tk.Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    chosen = filedialog.askdirectory(title=title, initialdir=desktop_dir(), mustexist=True)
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
        dirnames[:] = [name for name in dirnames if not name.startswith(".") and name != "версии"]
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


def read_note(folder: Path, name: str) -> str:
    file = folder / name
    if not file.is_file():
        return ""
    return file.read_text(encoding="utf-8", errors="replace").strip()


def version_numbers(folder: Path) -> list[int]:
    root = folder / "версии"
    if not root.is_dir():
        return []
    numbers = []
    for item in root.iterdir():
        if item.is_dir() and item.name.isdigit():
            numbers.append(int(item.name))
    return sorted(numbers)


def version_title(folder: Path, number: int) -> str:
    text = read_note(folder / "версии" / str(number), "текст.txt")
    line = text.split("\n", 1)[0].strip()
    return line[:48] if line else f"Чекпоинт {number}"


def project_row(folder: Path):
    counts = kind_counts(folder)
    text = note_text(folder)
    shots = []
    for path in sorted(walk_files(folder), key=lambda item: item.name.lower()):
        if path.suffix.lower() not in IMAGES:
            continue
        rel = path.relative_to(folder).as_posix()
        shots.append({"file": rel, "caption": path.stem})
        if len(shots) == 12:
            break
    stamp = folder.stat().st_mtime
    checks = [
        {"n": number, "title": version_title(folder, number)}
        for number in version_numbers(folder)
    ]
    return {
        "id": folder.name,
        "title": folder.name,
        "about": text or summary(counts),
        "hasAbout": bool(text),
        "now": read_note(folder, "сейчас.txt"),
        "next": read_note(folder, "дальше.txt"),
        "checks": checks,
        "scheme": f"/scheme/{quote(folder.name)}",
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


def checkpoint_dir(folder: Path, number: int) -> Path | None:
    if number < 1:
        return None
    path = (folder / "версии" / str(number)).resolve()
    try:
        path.relative_to(folder.resolve())
    except ValueError:
        return None
    if not path.is_dir():
        return None
    return path


def checkpoint_payload(folder: Path, number: int):
    path = checkpoint_dir(folder, number)
    if path is None:
        return None
    files = []
    for item in sorted(path.iterdir(), key=lambda entry: entry.name.lower()):
        if not item.is_file() or item.name == "текст.txt":
            continue
        files.append({
            "name": item.name,
            "url": f"/version/{quote(folder.name)}/{number}/{quote(item.name)}",
        })
    return {"n": number, "text": read_note(path, "текст.txt"), "files": files}


def save_checkpoint(folder: Path, text: str, sources: list[str]) -> int:
    number = (version_numbers(folder)[-1] + 1) if version_numbers(folder) else 1
    dest = folder / "версии" / str(number)
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "текст.txt").write_text(text.strip(), encoding="utf-8")
    for raw in sources:
        src = Path(raw)
        if src.is_file():
            shutil.copy2(src, dest / src.name)
    return number


def pick_files() -> list[str]:
    import tkinter as tk
    from tkinter import filedialog

    window = tk.Tk()
    window.withdraw()
    window.attributes("-topmost", True)
    chosen = filedialog.askopenfilenames(title="Файлы чекпоинта")
    window.destroy()
    return list(chosen)


def local_version() -> int:
    file = HERE / "VERSION"
    try:
        return int(file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


UPDATE = {"phase": "idle", "received": 0, "total": 0}
UPDATE_LOCK = threading.Lock()


def update_snapshot() -> dict:
    with UPDATE_LOCK:
        return dict(UPDATE)


def update_status() -> dict:
    local = local_version()
    snap = update_snapshot()
    remote = None
    if snap["phase"] not in ("download", "install"):
        try:
            with urllib.request.urlopen(VERSION_URL, timeout=4) as response:
                remote = int(response.read().decode("utf-8").strip())
        except (OSError, ValueError):
            remote = None
    busy = snap["phase"] in ("download", "install", "error")
    return {
        "local": local,
        "remote": remote if remote is not None else local,
        "update": busy or (remote is not None and remote > local),
        "phase": snap["phase"],
        "received": snap["received"],
        "total": snap["total"],
    }


def ps_quote(path: Path) -> str:
    return str(path).replace("'", "''")


def download_update():
    dest = Path(os.environ.get("TEMP", ".")) / "Otdacha-Setup.exe"

    def hook(count, block, total):
        received = count * block
        with UPDATE_LOCK:
            UPDATE["received"] = received
            UPDATE["total"] = total if total and total > 0 else 0

    try:
        urllib.request.urlretrieve(SETUP_URL, dest, reporthook=hook)
    except OSError:
        with UPDATE_LOCK:
            UPDATE["phase"] = "error"
            UPDATE["received"] = 0
            UPDATE["total"] = 0
        return
    app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "Отдача" / "Отдача.exe"
    command = (
        "Start-Sleep -Seconds 2; "
        f"Start-Process -FilePath '{ps_quote(dest)}' -ArgumentList '/SILENT' -Wait; "
        f"Start-Process -FilePath '{ps_quote(app)}'"
    )
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", command],
            creationflags=flags,
        )
    except OSError:
        with UPDATE_LOCK:
            UPDATE["phase"] = "error"
        return
    with UPDATE_LOCK:
        UPDATE["phase"] = "install"
    threading.Timer(1.2, lambda: os._exit(0)).start()


def launch_update():
    with UPDATE_LOCK:
        if UPDATE["phase"] in ("download", "install"):
            return
        UPDATE["phase"] = "download"
        UPDATE["received"] = 0
        UPDATE["total"] = 0
    threading.Thread(target=download_update, daemon=True).start()


def scheme_svg(folder: Path) -> bytes:
    counts = kind_counts(folder)
    ink = "#1C2026"
    parts = [
        f'<path d="M40 48h180" fill="none" stroke="{ink}" stroke-width="1.4"/>',
        f'<path d="M48 78c28-16 40 16 68 0s40 16 68 0 36-14 56 0" fill="none" stroke="{ink}" stroke-width="1.5"/>',
    ]
    if counts["text"]:
        parts.append(f'<path d="M46 112h70M46 126h54M46 140h62" fill="none" stroke="{ink}" stroke-width="1.3"/>')
    if counts["image"]:
        parts.append(f'<rect x="150" y="108" width="62" height="40" fill="none" stroke="{ink}" stroke-width="1.4"/>')
    if counts["audio"]:
        parts.append(f'<circle cx="70" cy="176" r="16" fill="none" stroke="{ink}" stroke-width="1.4"/>')
    if counts["video"]:
        parts.append(f'<path d="M150 164h48v28h-48zM198 172l22 8v-16z" fill="none" stroke="{ink}" stroke-width="1.3"/>')
    body = "\n".join(parts)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 210">{body}</svg>'.encode("utf-8")
    counts = kind_counts(folder)
    ink = "#1C2026"
    parts = [
        f'<path d="M40 48h180" fill="none" stroke="{ink}" stroke-width="1.4"/>',
        f'<path d="M48 78c28-16 40 16 68 0s40 16 68 0 36-14 56 0" fill="none" stroke="{ink}" stroke-width="1.5"/>',
    ]
    if counts["text"]:
        parts.append(f'<path d="M46 112h70M46 126h54M46 140h62" fill="none" stroke="{ink}" stroke-width="1.3"/>')
    if counts["image"]:
        parts.append(f'<rect x="150" y="108" width="62" height="40" fill="none" stroke="{ink}" stroke-width="1.4"/>')
    if counts["audio"]:
        parts.append(f'<circle cx="70" cy="176" r="16" fill="none" stroke="{ink}" stroke-width="1.4"/>')
    if counts["video"]:
        parts.append(f'<path d="M150 164h48v28h-48zM198 172l22 8v-16z" fill="none" stroke="{ink}" stroke-width="1.3"/>')
    body = "\n".join(parts)
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 260 210">{body}</svg>'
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
        if path == "/api/update":
            self.send_json(update_status())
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
        if path.startswith("/checkpoint/"):
            rest = path[len("/checkpoint/"):]
            if "/" not in rest:
                self.send_error(404)
                return
            name, number = rest.split("/", 1)
            folder = safe_child(name)
            payload = checkpoint_payload(folder, int(number)) if folder and number.isdigit() else None
            if payload is None:
                self.send_error(404)
                return
            self.send_json(payload)
            return
        if path.startswith("/version/"):
            rest = path[len("/version/"):]
            bits = rest.split("/", 2)
            if len(bits) != 3 or not bits[1].isdigit():
                self.send_error(404)
                return
            folder = safe_child(bits[0])
            version = checkpoint_dir(folder, int(bits[1])) if folder else None
            file = safe_named(version, bits[2]) if version else None
            if file is None:
                self.send_error(404)
                return
            self.send_bytes(file.read_bytes(), "application/octet-stream")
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
            if action == "reset":
                forget_root()
                self.send_json({"ok": True})
                return
            if action == "pick":
                chosen = pick_directory("Выбери большую папку")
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
                parent = pick_directory("Куда положить папку")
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
        if route == "/api/update":
            if not update_status()["update"]:
                self.send_json({"ok": False})
                return
            try:
                launch_update()
            except OSError:
                self.send_json({"ok": False}, 400)
                return
            self.send_json({"ok": True})
            return
        if route == "/api/open":
            folder = safe_child(str(payload.get("id", "")))
            if folder is None:
                self.send_json({"ok": False}, 400)
                return
            os.startfile(folder)
            self.send_json({"ok": True})
            return
        if route == "/api/about":
            folder = safe_child(str(payload.get("id", "")))
            text = str(payload.get("text", "")).strip()
            if folder is None or not text:
                self.send_json({"ok": False}, 400)
                return
            (folder / "о.txt").write_text(text, encoding="utf-8")
            self.send_json({"ok": True})
            return
        if route == "/api/notes":
            folder = safe_child(str(payload.get("id", "")))
            if folder is None:
                self.send_json({"ok": False}, 400)
                return
            (folder / "сейчас.txt").write_text(str(payload.get("now", "")).strip(), encoding="utf-8")
            (folder / "дальше.txt").write_text(str(payload.get("next", "")).strip(), encoding="utf-8")
            self.send_json({"ok": True})
            return
        if route == "/api/checkpoint":
            folder = safe_child(str(payload.get("id", "")))
            text = str(payload.get("text", "")).strip()
            if folder is None or not text:
                self.send_json({"ok": False}, 400)
                return
            number = save_checkpoint(folder, text, pick_files())
            self.send_json({"ok": True, "n": number})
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


def safe_named(folder: Path, name: str) -> Path | None:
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
        ctypes.windll.user32.MessageBoxW(0, text, "Отдача", 0x10)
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
            title="Отдача",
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
