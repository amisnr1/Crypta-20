#!/usr/bin/env python3
"""CRYPTA-20 shell. Keep next to crypta20.py, then run: python crypta.py"""
import getpass, io, os, re, secrets, shlex, sys, tarfile, tempfile, time, traceback, unicodedata
from pathlib import Path

import crypta20 as c20
from crypta20 import CryptaError

APP = "CRYPTA-20 v0.5"
LIMIT = 1024 ** 3
META = b"CRPL1"
SIGNATURE = re.compile(r"^;CRYPTA\s+(.+?\.(?:py|js|rs)?cr20)\s+-;20$")
TYPES = {".py": "py", ".js": "js", ".rs": "rs"}
COLOR = bool(sys.stdout and sys.stdout.isatty() and "NO_COLOR" not in os.environ)


def paint(text, code):
    return f"\033[{code}m{text}\033[0m" if COLOR else text


def ok(text):
    print(paint("✔ " + text, "32"))


# ---------- keys and files ----------
def find_key(target: Path, given=None, label="") -> bytes:
    """Given path, CRYPTA_KEYFILE, <name>.key, any .key nearby, else ask."""
    if given:
        return c20.read_keyfile(Path(given))
    if not label:
        env = os.environ.get("CRYPTA_KEYFILE")
        if env:
            return c20.read_keyfile(Path(env))
        beside = target.with_suffix(".key")
        if beside.is_file():
            print(f"Key file found: {beside.name}")
            return c20.read_keyfile(beside)
    found = sorted({p.resolve() for d in (target.parent, Path.cwd()) for p in d.glob("*.key")})
    for number, path in enumerate(found, 1):
        print(f"  [{number}] {path}")
    if not found:
        print("No .key file found.")
    answer = getpass.getpass(f"{label}Key: number, file path, or 64-character hex key (hidden): ").strip().strip('"')
    if answer.isdigit() and 1 <= int(answer) <= len(found):
        return c20.read_keyfile(found[int(answer) - 1])
    if re.fullmatch(r"[0-9a-fA-F]{64}", answer):
        return bytes.fromhex(answer)
    return c20.read_keyfile(Path(answer))


def check_password(first, second):
    if first != second:
        raise CryptaError("Passwords do not match.")
    if len(first) < 12:
        raise CryptaError("Use at least 12 characters. A few random words works well.")
    return unicodedata.normalize("NFC", first)


def new_password(label=""):
    return check_password(getpass.getpass(f"{label}Password: "), getpass.getpass("Confirm password: "))


def save(path: Path, data: bytes):
    """Create a new owner-only file; never overwrite."""
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
    except FileExistsError:
        raise CryptaError(f"Output already exists: {path}")
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)


def load(path: Path) -> bytes:
    if path.stat().st_size > LIMIT:
        raise CryptaError("File is over the 1 GiB limit.")
    return path.read_bytes()


def seal(kind: str, data: bytes, password: str, key: bytes) -> bytes:
    blob = c20.encrypt_bytes(META + bytes([len(kind)]) + kind.encode() + data, password, key)
    if len(blob) > LIMIT:
        raise CryptaError("Too large: the encrypted file would exceed 1 GiB.")
    return blob


def unseal(path, keyfile=None):
    target = Path(path)
    blob = load(target)
    c20.parse_header(blob)
    key = find_key(target, keyfile)
    return open_sealed(blob, getpass.getpass("Password: "), key)


def open_sealed(blob, typed, key):
    try:
        plain = c20.decrypt_bytes(blob, unicodedata.normalize("NFC", typed), key)
    except CryptaError:
        if typed == unicodedata.normalize("NFC", typed):
            raise
        plain = c20.decrypt_bytes(blob, typed, key)   # older files
    if not plain.startswith(META):
        return "py", plain          # v0.1 files have no type; treat as Python
    end = 6 + plain[5] if len(plain) > 5 else 0
    kind = plain[6:end]
    if end > len(plain) or kind not in (b"py", b"js", b"rs", b"dir", b"bin"):
        raise CryptaError("Damaged or unsupported payload type.")
    return kind.decode(), plain[end:]


# ---------- running ----------
def execute(name, kind, data):
    if kind != "py":
        raise CryptaError(f"Only Python files can be run (this is {kind}).")
    old_argv, old_path = sys.argv, sys.path[:]
    sys.argv = [name]
    sys.path.insert(0, str(Path(name).resolve().parent))
    try:
        exec(compile(data, f"<crypta:{name}>", "exec"), {"__name__": "__main__", "__file__": name})
    except SystemExit as exc:
        if exc.code not in (None, 0):
            print(f"Program exited: {exc.code}")
    except Exception:
        traceback.print_exc()
    finally:
        sys.argv, sys.path[:] = old_argv, old_path


# ---------- commands ----------
def encrypt(source, output, keyfile=None):
    src = Path(source)
    data = load(src)
    key = find_key(src, keyfile)
    save(Path(output), seal(TYPES.get(src.suffix.lower(), "bin"), data, new_password(), key))
    ok(f"Encrypted to {output}")


def decrypt(source, output, keyfile=None):
    kind, data = unseal(source, keyfile)
    if kind == "dir":
        raise CryptaError("This is a folder package. Use decrypt-dir.")
    save(Path(output), data)
    ok(f"Decrypted to {output}")


def keygen(path):
    save(Path(path), secrets.token_bytes(c20.KEYFILE_SIZE))
    ok(f"Key created: {path}. Back it up; it cannot be recreated.")


def pack(root):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        def keep(member):
            if member.name.endswith(".key"):
                return None
            if not (member.isfile() or member.isdir()):
                raise CryptaError(f"Links and special files are not supported: {member.name}")
            return member
        tar.add(root, arcname=".", filter=keep)
    return buffer.getvalue()


def unpack(data, folder):
    final = Path(folder)
    if final.exists():
        raise CryptaError(f"Output already exists: {final}")
    # Extract to a scratch folder first, so a failure leaves nothing behind.
    with tempfile.TemporaryDirectory(dir=final.resolve().parent) as scratch:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            tar.extractall(Path(scratch) / "out", filter="data")
        (Path(scratch) / "out").rename(final)


def encrypt_dir(folder, output, keyfile=None):
    root = Path(folder)
    if not root.is_dir():
        raise CryptaError("Not a folder.")
    if root.resolve() in Path(output).resolve().parents:
        raise CryptaError("Save the package outside the folder.")
    data = pack(root)
    key = find_key(Path(output), keyfile)
    save(Path(output), seal("dir", data, new_password(), key))
    ok(f"Folder encrypted to {output} (.key files left out)")


def decrypt_dir(source, folder, keyfile=None):
    if not hasattr(tarfile, "data_filter"):
        raise CryptaError("Update Python (3.12+) for safe folder extraction.")
    kind, data = unseal(source, keyfile)
    if kind != "dir":
        raise CryptaError("Not a folder package.")
    unpack(data, folder)
    ok(f"Folder restored to {folder}")


def run(source, keyfile=None):
    kind, data = unseal(source, keyfile)
    ok("Verified. Running...")
    execute(source, kind, data)


def info(source):
    blob = load(Path(source))
    c20.parse_header(blob)
    print(f"  Format version  {blob[4]}\n  Layers          {c20.LAYER_COUNT}\n  Size            {len(blob)} bytes\n"
          f"  Header          {c20.HEADER_SIZE} bytes\n  Payload type    hidden until verified")


def verify(source, keyfile=None):
    kind, _ = unseal(source, keyfile)
    ok(f"All 20 layers verified. Payload type: {kind}")


def keycheck(path):
    c20.read_keyfile(Path(path))
    ok("Valid format (32 bytes). Use verify to test it against a file.")


def keyinfo(path):
    stat = Path(path).stat()
    print(f"  Size      {stat.st_size} bytes\n  Modified  {time.ctime(stat.st_mtime)}\n  Mode      {stat.st_mode & 0o777:o}")


def rotate(source, output):
    kind, data = unseal(source)
    print("Now choose the NEW credentials.")
    key = find_key(Path(output), label="New ")
    save(Path(output), seal(kind, data, new_password("New "), key))
    ok(f"Re-encrypted to {output}. The old file is unchanged.")


def version():
    print(APP)


# name: (function, required arguments, description)
COMMANDS = {
    "run": (run, ["file.cr20"], "Run encrypted code"),
    "encrypt": (encrypt, ["input", "output.cr20"], "Encrypt a file"),
    "decrypt": (decrypt, ["file.cr20", "output"], "Decrypt a file"),
    "encrypt-dir": (encrypt_dir, ["folder", "output.cr20"], "Encrypt a folder"),
    "decrypt-dir": (decrypt_dir, ["file.cr20", "new-folder"], "Restore a folder"),
    "verify": (verify, ["file.cr20"], "Check credentials and integrity"),
    "info": (info, ["file.cr20"], "Show file information"),
    "rotate": (rotate, ["file.cr20", "output.cr20"], "Change key and password"),
    "keygen": (keygen, ["new.key"], "Create a key file"),
    "keycheck": (keycheck, ["file.key"], "Validate a key file"),
    "keyinfo": (keyinfo, ["file.key"], "Show key metadata"),
    "version": (version, [], "Show version"),
}


def menu():
    print(paint(f"\n╔{'═' * 58}╗\n║{APP:^58}║\n╚{'═' * 58}╝", "36"))
    for number, (name, (_, args, text)) in enumerate(COMMANDS.items(), 1):
        print(f" {number:>2}  {paint(f'{name:12}', '1')} {text}")
    print(paint("\n Type a number or command. Also: ls, cd, clear, help, exit", "2"))
    print(paint(" Run shortcut: ;CRYPTA file.cr20 -;20\n", "33"))


def dispatch(line):
    match = SIGNATURE.match(line)
    if match:
        return run(match.group(1).strip('"'))
    lexer = shlex.shlex(line, posix=True)
    lexer.whitespace_split, lexer.escape, lexer.commenters = True, "", ""
    name, *args = list(lexer)
    if name.isdigit() and 1 <= int(name) <= len(COMMANDS):
        name = list(COMMANDS)[int(name) - 1]
    if name == "help":
        return menu()
    if name == "clear":
        return print("\033[2J\033[H", end="")
    if name == "ls":
        return print("  ".join(sorted(p.name + ("/" if p.is_dir() else "") for p in Path().iterdir())))
    if name == "cd":
        return os.chdir(args[0] if args else Path.home())
    if name not in COMMANDS:
        raise CryptaError("Unknown command. Type help.")
    function, required, _ = COMMANDS[name]
    keyfile = None
    if "--keyfile" in args:
        at = args.index("--keyfile")
        if at + 1 >= len(args):
            raise CryptaError("--keyfile needs a path.")
        keyfile = args[at + 1]
        del args[at:at + 2]
    for label in required[len(args):]:
        args.append(input(f"  {label}: ").strip().strip('"'))
        if not args[-1]:
            raise CryptaError("Cancelled.")
    if len(args) != len(required):
        raise CryptaError(f"Usage: {name} {' '.join(required)}")
    if keyfile:
        if name in ("rotate", "keygen", "keycheck", "keyinfo", "info", "version"):
            raise CryptaError(f"{name} does not take --keyfile.")
        args.append(keyfile)
    function(*args)


def main():
    os.system("")                      # enables colors on Windows
    menu()
    while True:
        try:
            line = input(paint("crypta> ", "36")).strip()
            if line in ("exit", "quit"):
                return
            if line:
                dispatch(line)
        except KeyboardInterrupt:
            print("\nCancelled.")
        except EOFError:
            return
        except (CryptaError, OSError, ValueError, SyntaxError, tarfile.TarError) as exc:
            print(paint(f"✘ {exc}", "31"))


if __name__ == "__main__":
    main()
