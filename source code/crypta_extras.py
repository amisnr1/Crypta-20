"""One-time setup of language tools, and memory of each file's language."""
import hashlib, io, json, os, platform, shutil, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path

BASE = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "CRYPTA"
HOME, MEMORY = BASE / "runtimes", BASE / "languages.json"
NAMES = {"py": "Python", "js": "Node.js", "rs": "Rust"}
SIZES = {"py": "about 15 MB", "js": "about 40 MB", "rs": "several hundred MB"}


def _memory():
    try:
        return json.loads(MEMORY.read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def language(path):
    return _memory().get(str(path))


def remember(path, lang):
    if lang in NAMES:
        try:
            BASE.mkdir(parents=True, exist_ok=True)
            MEMORY.write_text(json.dumps({**_memory(), str(path): lang}), "utf-8")
        except OSError:
            pass    # only the icon depends on this


def find(lang):
    """(program, extra environment), or None if it still has to be set up."""
    frozen = getattr(sys, "frozen", False)
    if lang == "py" and not frozen:
        exe = Path(sys.executable)
        return str(exe.with_name(exe.name.replace("pythonw", "python"))), {}
    inside = {"py": "python/python.exe", "js": "node/node.exe", "rs": "cargo/bin/rustc.exe"}[lang]
    for root in (Path(sys.executable).parent / "runtimes", HOME):     # carried with the app, then downloaded
        if (root / inside).is_file():
            return str(root / inside), _rust_env(root) if lang == "rs" else {}
    system = None if lang == "py" else shutil.which("node" if lang == "js" else "rustc")
    return (system, {}) if system else None


def _rust_env(root=None):
    root = root or HOME
    return {"RUSTUP_HOME": str(root / "rustup"), "CARGO_HOME": str(root / "cargo")}


def fetch(url, say, expected=None):
    say(f"Downloading {url.rsplit('/', 1)[1]}\n")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CRYPTA"}), timeout=60) as response:
        total, data, shown = int(response.headers.get("Content-Length") or 0), bytearray(), 0
        while chunk := response.read(1 << 16):
            data += chunk
            if total > 1_000_000 and len(data) * 4 // total > shown:
                shown = len(data) * 4 // total
                say(f"  {shown * 25}%\n")
    if expected and hashlib.sha256(data).hexdigest() != expected.lower():
        raise RuntimeError("The download is damaged (checksum mismatch). Try again.")
    return bytes(data)


def install(lang, say):
    if sys.platform != "win32" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError(f"Automatic setup needs 64-bit Windows. Install {NAMES[lang]} yourself.")
    HOME.mkdir(parents=True, exist_ok=True)
    if lang == "js":
        releases = json.loads(fetch("https://nodejs.org/dist/index.json", say))
        version = next(r["version"] for r in releases if r["lts"] and "win-x64-zip" in r["files"])
        folder, site = f"node-{version}-win-x64", f"https://nodejs.org/dist/{version}"
        sums = fetch(f"{site}/SHASUMS256.txt", say).decode()
        expected = next(l.split()[0] for l in sums.splitlines() if l.endswith(folder + ".zip"))
        archive = zipfile.ZipFile(io.BytesIO(fetch(f"{site}/{folder}.zip", say, expected)))
        (HOME / "node").mkdir(exist_ok=True)
        part = HOME / "node" / "node.part"
        part.write_bytes(archive.read(f"{folder}/node.exe"))
        part.replace(HOME / "node" / "node.exe")
    elif lang == "py":      # same version as the app; protected by HTTPS
        v = platform.python_version()
        data = fetch(f"https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip", say)
        scratch = Path(tempfile.mkdtemp(dir=HOME))
        zipfile.ZipFile(io.BytesIO(data)).extractall(scratch)
        shutil.rmtree(HOME / "python", ignore_errors=True)
        scratch.rename(HOME / "python")
    else:                   # the GNU toolchain brings its own linker: no Visual C++ needed
        url = "https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-gnu/rustup-init.exe"
        expected = fetch(url + ".sha256", say).split()[0].decode()
        setup = HOME / "rustup-init.exe"
        setup.write_bytes(fetch(url, say, expected))
        process = subprocess.Popen(
            [str(setup), "-y", "--no-modify-path", "--profile", "minimal", "--default-host", "x86_64-pc-windows-gnu"],
            env={**os.environ, **_rust_env(), "RUSTUP_INIT_SKIP_PATH_CHECK": "yes"}, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW)
        for line in process.stdout:
            say(line)
        if process.wait():
            shutil.rmtree(HOME / "cargo", ignore_errors=True)
            raise RuntimeError("Rust setup failed. See the messages above.")
        setup.unlink()


ENDINGS = {"cr20": ".cr20", "py": ".pycr20", "js": ".jscr20", "rs": ".rscr20"}
CLASSES = "Software\\Classes\\"


def register_types(icons, command):
    """Tell Windows, for this user only, the icon and program for each file ending."""
    import ctypes, winreg

    def put(key, value):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, CLASSES + key) as handle:
            winreg.SetValueEx(handle, "", 0, winreg.REG_SZ, value)

    folder = BASE / "icons"
    folder.mkdir(parents=True, exist_ok=True)
    for lang, data in icons.items():
        icon = folder / f"{lang}.ico"
        icon.write_bytes(data)
        put(ENDINGS[lang], f"CRYPTA.{lang}")
        put(f"CRYPTA.{lang}", f"CRYPTA {NAMES.get(lang, 'encrypted')} file")
        put(f"CRYPTA.{lang}\\DefaultIcon", str(icon))
        put(f"CRYPTA.{lang}\\shell\\open\\command", command)
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)     # refresh Explorer


def unregister_types():
    import winreg
    for lang, ending in ENDINGS.items():
        name = f"CRYPTA.{lang}"
        for key in (name + "\\shell\\open\\command", name + "\\shell\\open", name + "\\shell",
                    name + "\\DefaultIcon", name, ending):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, CLASSES + key)
            except OSError:
                pass


LOGOS = {"python.png": "https://www.python.org/static/opengraph-icon-200x200.png",
         "javascript.png": "https://raw.githubusercontent.com/voodootikigod/logo.js/master/js.png",
         "rust.png": "https://www.rust-lang.org/logos/rust-logo-512x512.png"}


def fetch_logos(say):
    folder = BASE / "logos"
    folder.mkdir(parents=True, exist_ok=True)
    for name, url in LOGOS.items():
        if not (folder / name).is_file():
            try:
                (folder / name).write_bytes(fetch(url, say))
            except OSError as error:
                say(f"Could not get {name}: {error}\n")


if __name__ == "__main__":      # used by build_app.bat: put the tools inside the app folder
    HOME = Path(sys.argv[1]).resolve() / "runtimes"
    for tool in NAMES:
        install(tool, lambda text: print(text, end="", flush=True))
