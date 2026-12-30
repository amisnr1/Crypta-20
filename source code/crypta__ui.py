#!/usr/bin/env python3
"""CRYPTA desktop app. Keep next to crypta.py and crypta20.py, then run: python crypta__ui.py"""
import struct
import codecs, html, math, os, re, secrets, shutil, sys, tempfile, threading, unicodedata
from pathlib import Path

from PySide6.QtCore import (QByteArray, QEasingCurve, QEvent, QProcess, QProcessEnvironment, QRectF, QSize, Qt,
                            QTimer, QVariantAnimation, Signal)
from PySide6.QtGui import (QColor, QFont, QIcon, QKeySequence, QPainter, QPen, QPixmap, QShortcut,
                           QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextFormat)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtCore import QElapsedTimer, QPointF
from PySide6.QtGui import QBrush, QConicalGradient, QLinearGradient, QPainterPath, QRadialGradient
from PySide6.QtWidgets import (QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QPushButton, QSplitter,
                               QStackedWidget, QTextEdit, QVBoxLayout, QWidget)

import crypta
import crypta20 as c20
from PySide6.QtCore import QBuffer, QIODevice
import crypta_extras as extras

ACCENT, MUTED, GOOD, BAD, INK = "#ffbe55", "#74819b", "#5ee6c4", "#ff6b81", "#0b0e14"
COMMAND = re.compile(r"^;CRYPTA\s+(?:(py|js|rs)\s+)?(.+?\.(?:py|js|rs)?cr20)\s+-;20$")
SEALED = (".cr20", ".pycr20", ".jscr20", ".rscr20")
IDLE = "Type ;CRYPTA file.cr20 -;20 or help, then press Enter"
STYLE = """
QWidget { background:#0b0e14; color:#dbe2f1; font-size:13px; }
QLabel, QWidget#clear { background:transparent; }
QLabel#muted { color:#74819b; }
QLabel#big { font-size:20px; font-weight:600; }
QLabel#hero { font-size:28px; font-weight:700; color:#ffbe55; font-family:"Cascadia Code","JetBrains Mono",Consolas,monospace; }
QLabel#tab { background:#0b0e14; border-top:2px solid #ffbe55; padding:7px 16px; }
QFrame#rail { background:#07090e; border-right:1px solid #1c2333; }
QFrame#panel { background:#0f131d; border-right:1px solid #1c2333; }
QFrame#tabs { background:#0f131d; border-bottom:1px solid #1c2333; }
QFrame#card { background:#111624; border:1px solid #222b3f; border-radius:18px; }
QLineEdit { background:#0b0f19; border:1px solid #232c41; border-radius:9px; padding:10px 12px; }
QLineEdit:focus { border-color:#ffbe55; }
QPushButton { background:#1a2133; border:1px solid #27314a; border-radius:8px; padding:8px 12px; }
QPushButton:hover { background:#26304a; border-color:#3b4a6e; }
QPushButton:pressed { background:#161c2b; }
QPushButton:disabled { color:#55607a; }
QPushButton#primary { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ffbe55,stop:1 #ff8f6b); color:#1a1206; font-weight:700; border:none; }
QPushButton#primary:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #ffd084,stop:1 #ffa488); }
QPushButton#run { background:#12322c; color:#5ee6c4; border-color:#1f5c4f; }
QPushButton#link { background:transparent; border:none; color:#74819b; }
QPushButton#link:hover { color:#dbe2f1; }
QPushButton#view { background:transparent; border:none; border-bottom:2px solid transparent; border-radius:0; color:#74819b; }
QPushButton#view:checked { color:#dbe2f1; border-bottom-color:#ffbe55; }
QPushButton#rail { background:transparent; border:none; border-left:2px solid transparent; border-radius:0; padding:12px 4px; }
QPushButton#rail:hover { background:#151b2a; border-left-color:#ffbe55; }
QListWidget { background:transparent; border:none; outline:0; }
QListWidget::item { padding:6px; border-radius:6px; }
QListWidget::item:hover { background:#171e2e; }
QListWidget::item:selected { background:#222c45; color:white; }
QPlainTextEdit, QTextEdit { background:#0b0e14; border:none; selection-background-color:#2d3b5e; }
QFrame#term { background:#06080c; border-top:1px solid #1c2333; }
QFrame#term QPlainTextEdit, QFrame#term QLineEdit { background:transparent; border:none; }
QFrame#bar QLabel { color:#14100a; font-weight:600; }
QScrollBar:vertical { width:10px; background:transparent; }
QScrollBar:horizontal { height:10px; background:transparent; }
QScrollBar::handle { background:#27314a; border-radius:4px; min-height:30px; min-width:30px; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; }
"""

CHILD = ("import os,sys;n=int(sys.stdin.buffer.readline());s=sys.stdin.buffer.read(n);"
         "f=sys.argv[1];sys.argv=[f];sys.path.insert(0,os.path.dirname(f));"
         "exec(compile(s,'<crypta>','exec'),{'__name__':'__main__','__file__':f})")


ICONS = {
    "lock": "M6 11h12v9H6z M9 11V8a3 3 0 0 1 6 0v3",
    "file": "M7 3h7l4 4v14H7z M14 3v4h4",
    "folder": "M3 6h6l2 2h10v11H3z",
    "eye": "M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12z M12 9.5a2.5 2.5 0 1 0 .01 0z",
}


def mono():
    font = QFont()
    font.setFamilies(["JetBrains Mono", "Cascadia Code", "Consolas", "Menlo", "DejaVu Sans Mono"])
    font.setStyleHint(QFont.Monospace)
    return font


def rules(words, extra=()):
    return [(re.compile(p), c) for p, c in ((rf"\b(?:{words})\b", "#c792ea"), (r"\b\d[\w.]*", "#f78c6c"),
                                            (r"\b\w+(?=!?\()", "#82aaff"), *extra)]


STRING = r'''"(?:\\.|[^"\\])*"?'''


LANGS = {
    ".py": ("Python", rules("False|None|True|and|as|assert|async|await|break|class|continue|def|del|elif|else|except|finally|for|from|global|if|import|in|is|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield",
                            ((r"\bself\b", "#f07178"), (r"@[\w.]+", "#89ddff"))),
            re.compile(r'''("{3}|'{3})|(#.*)|(''' + STRING + r'''|'(?:\\.|[^'\\])*'?)''')),
    ".js": ("JavaScript", rules("async|await|break|case|catch|class|const|continue|default|delete|else|export|extends|false|finally|for|from|function|if|import|in|instanceof|let|new|null|of|return|static|switch|this|throw|true|try|typeof|undefined|var|while|yield"),
            re.compile(r'''(/\*|`)|(//.*)|(''' + STRING + r'''|'(?:\\.|[^'\\])*'?)''')),
    ".rs": ("Rust", rules("as|async|await|break|const|continue|crate|dyn|else|enum|false|fn|for|if|impl|in|let|loop|match|mod|move|mut|pub|ref|return|self|Self|static|struct|super|trait|true|type|unsafe|use|where|while",
                          ((r"\b(?:[iu](?:8|16|32|64|128|size)|f32|f64|bool|char|str|String|Vec|Option|Result)\b", "#ffcb6b"),)),
            re.compile(r'''(/\*)|(//.*)|(''' + STRING + r'''|'(?:\\.|[^'\\])')''')),
}


LANGS[".mjs"] = LANGS[".cjs"] = LANGS[".js"]


class Colors(QSyntaxHighlighter):
    lang = ".py"

    def highlightBlock(self, text):
        def paint(a, b, color):
            self.setFormat(a, b - a, QColor(color))
        _, patterns, token = LANGS[self.lang]
        for rule, color in patterns:
            for found in rule.finditer(text):
                paint(found.start(), found.end(), color)
        closers = ['"' * 3, "'" * 3, "*/", "`"]
        state, start, at = max(self.previousBlockState(), 0), 0, 0
        while True:
            if state:
                closer = closers[state - 1]
                color = "#697098" if closer == "*/" else "#c3e88d"
                end = text.find(closer, at)
                if end < 0:
                    paint(start, len(text), color)
                    break
                at, state = end + len(closer), 0
                paint(start, at, color)
                continue
            found = token.search(text, at)
            if not found:
                break
            start, at = found.span()
            if found[1]:
                state = closers.index("*/" if found[1] == "/*" else found[1]) + 1
            else:
                paint(start, at, "#697098" if found[2] else "#c3e88d")
        self.setCurrentBlockState(state)


class CodeEditor(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setFont(mono())
        self.setAcceptDrops(False)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.margin = 48
        self.gutter = QWidget(self)
        self.gutter.installEventFilter(self)
        self.blockCountChanged.connect(lambda _: self.fit())
        self.updateRequest.connect(lambda *_: self.gutter.update())
        self.cursorPositionChanged.connect(self.mark)
        self.fit()

    def fit(self):
        self.margin = 24 + self.fontMetrics().horizontalAdvance("9") * max(3, len(str(self.blockCount())))
        self.setViewportMargins(self.margin, 0, 0, 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        area = self.contentsRect()
        self.gutter.setGeometry(area.left(), area.top(), self.margin, area.height())

    def eventFilter(self, watched, event):
        if watched is not getattr(self, "gutter", None) or event.type() != QEvent.Paint:
            return super().eventFilter(watched, event)
        painter = QPainter(self.gutter)
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        while block.isValid() and top < self.gutter.height():
            height = self.blockBoundingRect(block).height()
            current = block.blockNumber() == self.textCursor().blockNumber()
            painter.setPen(QColor(ACCENT if current else "#4b5263"))
            painter.drawText(0, int(top), self.margin - 12, int(height), Qt.AlignRight, str(block.blockNumber() + 1))
            block, top = block.next(), top + height
        painter.end()
        return True

    def mark(self):
        line = QTextEdit.ExtraSelection()
        line.format.setBackground(QColor("#1a1f2b"))
        line.format.setProperty(QTextFormat.FullWidthSelection, True)
        line.cursor = self.textCursor()
        line.cursor.clearSelection()
        self.setExtraSelections([line])
        self.gutter.update()

    def keyPressEvent(self, event):
        step = "\t" if "\n\t" in self.toPlainText() else "    "
        if not self.isReadOnly() and event.key() in (Qt.Key_Return, Qt.Key_Enter):
            line = self.textCursor().block().text()[:self.textCursor().positionInBlock()]
            indent = line[:len(line) - len(line.lstrip())]
            return self.insertPlainText("\n" + indent + (step if line.rstrip().endswith(":") else ""))
        if not self.isReadOnly() and event.key() == Qt.Key_Tab:
            return self.insertPlainText(step)
        super().keyPressEvent(event)


def hex_dump(blob, limit=4096):
    marks = [(4, "#e8b04b"), (5, "#f07178"), (21, "#82aaff"), (c20.HEADER_SIZE, "#c792ea"), (limit, "#7fdbb6")]
    rows = ["<span style='color:#e8b04b'>magic</span>  <span style='color:#f07178'>version</span>  "
            "<span style='color:#82aaff'>salt</span>  <span style='color:#c792ea'>20 nonces</span>  "
            "<span style='color:#7fdbb6'>encrypted data</span>", ""]
    for at in range(0, min(len(blob), limit), 16):
        chunk, cells, chars = blob[at:at + 16], "", ""
        for index, byte in enumerate(chunk, at):
            color = next(c for end, c in marks if index < end)
            cells += f"<span style='color:{color}'>{byte:02x}</span> "
            chars += html.escape(chr(byte)) if 32 <= byte < 127 else "·"
        rows.append(f"<span style='color:#4b5263'>{at:06x}</span>  {cells}{'   ' * (16 - len(chunk))} {chars}")
    if len(blob) > limit:
        rows.append(f"\nFirst {limit:,} of {len(blob):,} bytes shown.")
    return "<pre style=\"font-family:'JetBrains Mono',Consolas,Menlo,monospace\">" + "\n".join(rows) + "</pre>"


def pixmap(name, color, size):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="{ICONS[name]}"/></svg>')
    image = QPixmap(size * 2, size * 2)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    image.setDevicePixelRatio(2)
    return image


def app_icon():
    # A keyhole inside a ring of 20 segments: one per layer.
    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
           b'<rect width="64" height="64" rx="15" fill="#1c1f27"/>'
           b'<circle cx="32" cy="32" r="22" fill="none" stroke="#e8b04b" stroke-width="6" '
           b'stroke-dasharray="4.6 2.31"/>'
           b'<path fill="#eef0f4" d="M32 20a8 8 0 0 1 4 15l3 10H25l3-10a8 8 0 0 1 4-15z"/></svg>')
    icon = QIcon()
    for size in (16, 32, 48, 64, 128, 256):
        image = QPixmap(size, size)
        image.fill(Qt.transparent)
        painter = QPainter(image)
        QSvgRenderer(QByteArray(svg)).render(painter)
        painter.end()
        icon.addPixmap(image)
    return icon


def button(text, slot, name=""):
    widget = QPushButton(text, objectName=name)
    widget.setFocusPolicy(Qt.TabFocus)
    widget.setCursor(Qt.PointingHandCursor)
    widget.clicked.connect(lambda: slot())
    return widget


def secret(placeholder):
    edit = QLineEdit(placeholderText=placeholder)
    edit.setEchoMode(QLineEdit.Password)
    edit.setAcceptDrops(False)
    eye = edit.addAction(QIcon(pixmap("eye", MUTED, 18)), QLineEdit.TrailingPosition)
    eye.triggered.connect(lambda: edit.setEchoMode(
        QLineEdit.Normal if edit.echoMode() == QLineEdit.Password else QLineEdit.Password))
    return edit


def free(path):
    # Number before the real extension: photo.png.cr20 -> photo-2.png.cr20
    tail = path.suffix if path.suffix.lower() in SEALED else ""
    inner = Path(path.name[:len(path.name) - len(tail)])
    candidate, number = path, 1
    while candidate.exists():
        number += 1
        candidate = path.with_name(f"{inner.stem}-{number}{inner.suffix}{tail}")
    return candidate


def replace_file(path, data):
    """Swap in new contents in one step, so a failed save keeps the old file."""
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.remove(temp)


def need(edit, message):
    if not edit.text():
        raise c20.CryptaError(message)
    return edit.text()


def tint(name, alpha):
    color = QColor(name)
    color.setAlphaF(max(0.0, min(1.0, alpha)))
    return color


JS_CHILD = r"""
const fs=require('fs'),path=require('path'),Module=require('module');
const read=n=>{const b=Buffer.alloc(n);let at=0;while(at<n){try{const got=fs.readSync(0,b,at,n-at,null);if(!got)process.exit(1);at+=got}catch(e){if(e.code!=='EAGAIN')throw e}}return b};
let size='',c;while((c=read(1).toString())!=='\n')size+=c;
const code=read(+size).toString('utf8'),file=process.argv[1],main=new Module('.',null);
main.filename=file;main.paths=Module._nodeModulePaths(path.dirname(file));process.mainModule=main;
main._compile(code,file);
"""


def lang_of(kind, path):
    """Stored in the file; older files are recognised by name, such as app.js.cr20."""
    if kind in ("py", "js", "rs"):
        return kind
    ending = {".pycr20": "py", ".jscr20": "js", ".rscr20": "rs"}.get(path.suffix.lower())
    return ending or {".js": "js", ".cjs": "js", ".rs": "rs"}.get(Path(path.stem).suffix.lower())


BADGES = {"py": "#5ab0ff", "js": "#e9d36c", "rs": "#ff8a65", "cr20": "#ffbe55"}


def own_image(lang):
    """rust.png, python.png or javascript.png placed next to the app, if there is one."""
    here = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    name = {"py": "python.png", "js": "javascript.png", "rs": "rust.png"}.get(lang, "cr20.png")
    for folder in (here, extras.BASE / "logos"):
        picture = QPixmap(str(folder / name))
        if not picture.isNull():
            return picture


def badge(lang, size=44):
    """A page lettered with the language, with a lock in the bottom corner."""
    image = QPixmap(size, size)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.scale(size / 44, size / 44)
    picture = own_image(lang)
    if picture:     # an image file beside the app, on a light tile so dark artwork shows
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#f2f3f5"))
        painter.drawRoundedRect(QRectF(1, 1, 39, 39), 8, 8)
        small = picture.scaled(size * 33 // 44, size * 33 // 44, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap(QRectF(4, 4, 33, 33), small, QRectF(small.rect()))
    else:
        page = QPainterPath(QPointF(5, 2))
        for x, y in ((28, 2), (38, 12), (38, 42), (5, 42)):
            page.lineTo(x, y)
        page.closeSubpath()
        painter.setPen(QPen(QColor(BADGES[lang]), 2.5))
        painter.setBrush(QColor("#151c2c"))
        painter.drawPath(page)
        font = mono()
        font.setPixelSize(17)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(5, 7, 33, 20), Qt.AlignCenter, "" if lang == "cr20" else lang)
    painter.translate(44, 44)     # a small lock in the bottom corner
    painter.scale(0.8, 0.8)
    painter.translate(-44, -44)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor(ACCENT))
    painter.drawEllipse(QRectF(22, 22, 22, 22))
    painter.setBrush(QColor("#1a1206"))
    painter.drawRoundedRect(QRectF(28, 32, 10, 8), 1.5, 1.5)
    painter.setBrush(Qt.NoBrush)
    painter.setPen(QPen(QColor("#1a1206"), 2))
    painter.drawArc(QRectF(29.5, 26, 7, 11), 0, 180 * 16)
    painter.end()
    image.setDevicePixelRatio(2)
    return image


def ico_bytes(lang):
    """A Windows .ico holding the badge at several sizes."""
    sizes, images = (16, 24, 32, 48, 64, 256), []
    for size in sizes:
        store = QByteArray()
        buffer = QBuffer(store)
        buffer.open(QIODevice.WriteOnly)
        badge(lang, size).save(buffer, "PNG")
        images.append(bytes(store.data()))
    table, offset = struct.pack("<3H", 0, 1, len(sizes)), 6 + 16 * len(sizes)
    for size, data in zip(sizes, images):
        table += struct.pack("<4B2H2I", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    return table + b"".join(images)


def register_icons():
    program = Path(sys.executable)
    if getattr(sys, "frozen", False):
        command = f'"{program}" "%1"'
    else:
        quiet = program.with_name("pythonw.exe")
        command = f'"{quiet if quiet.is_file() else program}" "{Path(__file__).resolve()}" "%1"'
    extras.register_types({lang: ico_bytes(lang) for lang in BADGES}, command)


def file_icon(path, icon, color):
    if path.suffix.lower() in SEALED:
        lang = lang_of("bin", path) or extras.language(path)
        if lang in BADGES:
            return badge(lang)
    return pixmap(icon, color, 22)


class Ring(QWidget):
    """The emblem: 20 segments for the 20 layers, a trail of light and a keyhole."""
    def __init__(self, size):
        super().__init__()
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.speed = self.pace = 0.6        # wanted and current speed
        self.angle = self.head = self.age = 0.0
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.turn)

    def showEvent(self, event):
        self.age = 0.0
        self.clock.start()
        self.timer.start(16)

    def hideEvent(self, event):
        self.timer.stop()

    def turn(self):
        step = min(self.clock.restart() / 1000, 0.05)                # real time, so no stutter
        self.pace += (self.speed - self.pace) * min(1.0, step * 4)   # ease between idle and busy
        self.angle = (self.angle + step * self.pace * 40) % 360
        self.head = (self.head + step * (4 + self.pace * 4)) % 20
        self.age += step
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        size, centre = self.width(), QPointF(0, 0)
        painter.translate(size / 2, size / 2)
        big = size > 60
        breath = math.sin(self.age * 2.2)
        radius = size * (0.38 if big else 0.40)

        if big:     # soft glow behind everything
            glow = QRadialGradient(centre, size / 2)
            glow.setColorAt(0.0, tint(ACCENT, 0.20 + 0.07 * breath))
            glow.setColorAt(1.0, tint(ACCENT, 0.0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(centre, size / 2, size / 2)

        painter.setBrush(Qt.NoBrush)
        for i in range(20):
            born = min(1.0, max(0.0, (self.age - i * 0.03) / 0.5))   # assemble on opening
            born = 1 - (1 - born) ** 3
            behind = (self.head - i) % 20
            light = max(max(0.0, 1 - behind / 12) ** 2, behind - 19)  # fades in and out smoothly
            hot = light ** 3
            color = QColor.fromRgbF(1.0, 0.745 + 0.2 * hot, 0.333 + 0.5 * hot, (0.22 + 0.78 * light) * born)
            pen = QPen(color, size * ((0.05 if big else 0.08) + 0.025 * light))
            pen.setCapStyle(Qt.FlatCap)
            painter.setPen(pen)
            r = radius + (1 - born) * size * 0.1
            painter.drawArc(QRectF(-r, -r, 2 * r, 2 * r), int(-(i * 18 + self.angle) * 16), int(-12 * 16 * born))

        painter.setOpacity(min(1.0, self.age / 0.8))
        if big:     # a teal arc turning the other way, and a spark leading the trail
            sweep = QConicalGradient(centre, (self.angle * 3) % 360)
            sweep.setColorAt(0.0, tint(GOOD, 0.0))
            sweep.setColorAt(0.55, tint(GOOD, 0.0))
            sweep.setColorAt(1.0, tint(GOOD, 0.95))
            painter.setPen(QPen(QBrush(sweep), size * 0.016))
            painter.drawEllipse(centre, size * 0.28, size * 0.28)

            turn = math.radians(self.head * 18 + self.angle + 6)
            spot = QPointF(radius * math.cos(turn), radius * math.sin(turn))
            spark = QRadialGradient(spot, size * 0.07)
            spark.setColorAt(0.0, tint("#ffffff", 0.85))
            spark.setColorAt(1.0, tint(ACCENT, 0.0))
            painter.setPen(Qt.NoPen)
            painter.setBrush(spark)
            painter.drawEllipse(spot, size * 0.07, size * 0.07)

        s = size * (0.17 if big else 0.21) * (1 + 0.035 * breath)
        hole, stem = QPainterPath(), QPainterPath()
        hole.addEllipse(QPointF(0, -0.35 * s), 0.55 * s, 0.55 * s)
        stem.moveTo(-0.22 * s, -0.1 * s)
        stem.lineTo(0.22 * s, -0.1 * s)
        stem.lineTo(0.42 * s, 0.95 * s)
        stem.lineTo(-0.42 * s, 0.95 * s)
        stem.closeSubpath()
        fill = QLinearGradient(0, -s, 0, s)
        fill.setColorAt(0.0, QColor("#ffffff"))
        fill.setColorAt(1.0, QColor(ACCENT))
        painter.setPen(Qt.NoPen)
        painter.setBrush(fill)
        painter.drawPath(hole.united(stem))

ICONS["term"] = "M4 5h16v14H4z M7 9l3 3-3 3 M12 15h5"


class Sweep(QWidget):
    """A short transition. With glyphs, cipher text wipes away to reveal the code."""
    def __init__(self, over, glyphs):
        super().__init__(over)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(over.rect())
        self.glyphs, self.at = glyphs, 0.0
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(700 if glyphs else 220)
        self.motion.setStartValue(0.0)
        self.motion.setEndValue(1.0)
        self.motion.valueChanged.connect(self.step)
        self.motion.finished.connect(self.deleteLater)
        self.motion.start()
        self.show()
        self.raise_()

    def step(self, value):
        self.at = value
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        color = QColor(INK)
        if not self.glyphs:
            color.setAlphaF(1.0 - self.at)
            painter.fillRect(self.rect(), color)
            return
        top = int(self.height() * self.at)
        painter.fillRect(0, top, self.width(), self.height() - top, color)
        painter.setFont(mono())
        for y in range(top + 16, self.height(), 20):
            painter.setPen(QColor(ACCENT if y - top < 30 else "#33415f"))
            painter.drawText(16, y, secrets.token_hex(self.width() // 14))


class App(QWidget):
    done = Signal(object, object)
    note = Signal(str)
    ready = Signal(str)
    logos = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("CRYPTA")
        self.resize(1200, 780)
        self.setMinimumSize(920, 660)
        self.setAcceptDrops(True)
        self.source = self.session = self.path = None
        self.mode, self.busy, self.lit, self.language = "", False, True, "Text"
        self.folder = Path.home() if getattr(sys, "frozen", False) else Path.cwd()
        self.asking = self.hint = None
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardOutput.connect(self.read)
        self.proc.finished.connect(self.ended)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        body = QHBoxLayout()
        body.setSpacing(0)
        root.addLayout(body, 1)
        self.build_explorer(body)
        self.build_main(body)
        self.build_bar(root)
        self.done.connect(self.finish)
        self.setting_up, self.pending = False, None
        self.note.connect(lambda text: self.echo(text, MUTED))
        self.ready.connect(self.setup_done)
        self.logos.connect(self.show_logos)
        for keys, slot in (("Ctrl+S", self.save_editor), ("F5", self.run_editor),
                           ("Ctrl+B", self.toggle_explorer), ("Ctrl+O", self.pick_file)):
            QShortcut(QKeySequence(keys), self, slot)
        self.beat = QTimer(self)
        self.beat.timeout.connect(self.pulse)
        self.beat.start(500)
        self.listing(self.folder)
        self.view(3)
        self.say("Ready")

    def showEvent(self, event):
        if sys.platform == "win32":
            import ctypes
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(int(self.winId())), 20, ctypes.byref(on), ctypes.sizeof(on))

    def build_explorer(self, body):
        rail = QFrame(objectName="rail")
        rail.setFixedWidth(56)
        column = QVBoxLayout(rail)
        column.setContentsMargins(0, 12, 0, 12)
        column.addWidget(Ring(44), 0, Qt.AlignHCenter)
        for icon, tip, slot in (("folder", "Explorer (Ctrl+B)", self.toggle_explorer),
                                ("lock", "Encrypted bytes", self.show_bytes),
                                ("term", "Terminal", self.toggle_terminal)):
            item = button("", slot, "rail")
            item.setIcon(QIcon(pixmap(icon, "#aab6d3", 22)))
            item.setIconSize(QSize(22, 22))
            item.setToolTip(tip)
            column.addWidget(item)
        column.addStretch()
        body.addWidget(rail)

        self.panel = QFrame(objectName="panel")
        self.panel.setFixedWidth(260)
        box = QVBoxLayout(self.panel)
        box.setContentsMargins(10, 12, 10, 10)
        row = QHBoxLayout()
        row.addWidget(button("Open file", self.pick_file))
        row.addWidget(button("Open folder", self.pick_folder))
        box.addLayout(row)
        self.place = QLabel(objectName="muted")
        self.files = QListWidget()
        self.files.setIconSize(QSize(22, 22))
        self.files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.files.itemClicked.connect(lambda item: self.choose(Path(item.data(Qt.UserRole)), True))
        box.addWidget(self.place)
        box.addWidget(self.files, 1)
        body.addWidget(self.panel)

    def build_main(self, body):
        main = QWidget()
        box = QVBoxLayout(main)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        bar = QFrame(objectName="tabs")
        row = QHBoxLayout(bar)
        row.setContentsMargins(6, 4, 10, 4)
        self.tab = QLabel(objectName="tab")
        row.addWidget(self.tab)
        row.addWidget(button("✕", self.close_tab, "link"))
        row.addStretch()
        self.code_tab = button("Code", self.show_code, "view")
        self.bytes_tab = button("Encrypted", self.show_bytes, "view")
        self.run_button = button("▶ Run", self.run_editor, "run")
        self.save_button = button("Save", self.save_editor, "primary")
        for widget in (self.code_tab, self.bytes_tab, self.run_button, self.save_button):
            row.addWidget(widget)
        self.code_tab.setCheckable(True)
        self.bytes_tab.setCheckable(True)
        box.addWidget(bar)

        self.split = QSplitter(Qt.Vertical)
        self.views = QStackedWidget()
        self.editor = CodeEditor()
        self.colors = Colors(self.editor.document())
        self.dump = QTextEdit(readOnly=True)
        self.dump.setLineWrapMode(QTextEdit.NoWrap)
        for page in (self.editor, self.dump, self.build_card(), self.build_welcome()):
            self.views.addWidget(page)
        self.split.addWidget(self.views)
        self.split.addWidget(self.build_terminal())
        self.split.setCollapsible(0, False)
        box.addWidget(self.split, 1)
        body.addWidget(main, 1)
        self.editor.modificationChanged.connect(lambda _: self.title_editor())
        self.editor.cursorPositionChanged.connect(self.update_bar)

    def build_card(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        self.form = QFrame(objectName="card")
        self.form.setFixedWidth(420)
        box = QVBoxLayout(self.form)
        box.setContentsMargins(28, 22, 28, 18)
        box.setSpacing(10)
        box.addWidget(Ring(90), 0, Qt.AlignHCenter)
        self.info = QLabel(objectName="big", alignment=Qt.AlignCenter, wordWrap=True)
        box.addWidget(self.info)
        self.password, self.new, self.confirm = secret("Password"), secret(""), secret("Confirm password")
        for edit in (self.password, self.new, self.confirm):
            edit.returnPressed.connect(lambda: self.primary.click())
            box.addWidget(edit)
        self.key, self.key_row = self.key_field()
        self.new_key, self.new_key_row = self.key_field()
        for holder in (self.key_row, self.new_key_row):
            holder.setObjectName("clear")
            box.addWidget(holder)
        self.primary = button("", self.primary_action, "primary")
        box.addWidget(self.primary)
        row = QHBoxLayout()
        self.run = button("▶ Run", lambda: self.act("run"), "run")
        self.decrypt = button("Decrypt", lambda: self.act("decrypt"))
        row.addWidget(self.run)
        row.addWidget(self.decrypt)
        box.addLayout(row)
        self.change = button("Change password", self.toggle_change, "link")
        box.addWidget(self.change)
        outer.addStretch()
        outer.addWidget(self.form, 0, Qt.AlignHCenter)
        outer.addStretch()
        return page

    def build_welcome(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.addStretch()
        box.addWidget(Ring(210), 0, Qt.AlignHCenter)
        self.hero = QLabel(objectName="hero", alignment=Qt.AlignCenter)
        box.addWidget(self.hero)
        box.addWidget(QLabel("Pick a file on the left, or drop one here", objectName="muted", alignment=Qt.AlignCenter))
        box.addStretch()
        self.typed = 0
        self.typer = QTimer(self)
        self.typer.timeout.connect(self.type_hero)
        self.typer.start(50)
        return page

    def type_hero(self):
        self.typed += 1
        cursor = "▌" if self.typed % 16 < 8 else " "
        self.hero.setText("Unlock. Edit. Run. Lock."[:self.typed] + cursor)

    def build_terminal(self):
        self.term = QFrame(objectName="term")
        box = QVBoxLayout(self.term)
        box.setContentsMargins(14, 6, 14, 8)
        head = QHBoxLayout()
        self.state = QLabel("<b>Terminal</b>")
        head.addWidget(self.state, 1)
        self.stop = button("■ Stop", lambda: self.proc.kill(), "link")
        head.addWidget(self.stop)
        head.addWidget(button("Clear", lambda: self.output.clear(), "link"))
        head.addWidget(button("✕", self.close_console, "link"))
        box.addLayout(head)
        self.output = QPlainTextEdit(readOnly=True)
        self.output.setFont(mono())
        self.output.setMaximumBlockCount(5000)
        box.addWidget(self.output, 1)
        line = QHBoxLayout()
        line.addWidget(QLabel(f"<b style='color:{ACCENT}'>❯</b>"))
        self.entry = QLineEdit(placeholderText=IDLE)
        self.entry.setFont(mono())
        self.entry.returnPressed.connect(self.send)
        line.addWidget(self.entry, 1)
        box.addLayout(line)
        self.term.hide()
        return self.term

    def build_bar(self, root):
        self.bar = QFrame(objectName="bar")
        row = QHBoxLayout(self.bar)
        row.setContentsMargins(12, 3, 12, 3)
        self.status, self.position = QLabel(), QLabel()
        row.addWidget(self.status, 1)
        row.addWidget(self.position)
        root.addWidget(self.bar)
        self.flash = QVariantAnimation(self)
        self.flash.setDuration(600)
        self.flash.valueChanged.connect(
            lambda color: self.bar.setStyleSheet("QFrame#bar { background: #0f131d; border-top: 1px solid #1c2333; }"
                                               f"QFrame#bar QLabel {{ color: {color.name()}; }}"))

    def say(self, text, color=None):
        self.status.setText(text)
        self.flash.stop()
        self.flash.setStartValue(QColor("#ffffff"))
        self.flash.setEndValue(QColor(color or ACCENT))
        self.flash.start()

    def listing(self, folder):
        try:
            found = sorted(folder.iterdir(), key=lambda p: (p.is_file(), p.suffix.lower() not in SEALED + (".key",), p.name.lower()))
        except OSError as error:
            return self.say(str(error), BAD)
        self.folder = folder
        self.place.setText(folder.name or str(folder))
        self.files.clear()
        for path in [folder.parent] + [p for p in found if not p.name.startswith((".", "__"))][:500]:
            up = path == folder.parent
            icon, color = (("folder", "#8fa3d1") if up or path.is_dir() else ("lock", ACCENT)
                           if path.suffix.lower() in SEALED else ("file", GOOD if path.suffix == ".key" else MUTED))
            item = QListWidgetItem(QIcon(file_icon(path, icon, color)), ".." if up else self.files.fontMetrics().elidedText(path.name, Qt.ElideMiddle, 185))
            item.setToolTip(str(path))
            item.setData(Qt.UserRole, str(path))
            self.files.addItem(item)
            if path == self.source:
                self.files.setCurrentItem(item)

    def choose(self, path, browsing=False):
        if self.busy:
            return
        if path.suffix == ".key" and self.source and not self.session:
            (self.new_key if self.mode == "change" else self.key).setText(str(path))
            self.say(f"Key file: {path.name}")
        elif browsing and path.is_dir():
            self.listing(path)
        else:
            self.load_path(path)

    def load_path(self, path):
        path = path.resolve()
        sealed = False
        try:
            if path.is_file():
                with path.open("rb") as handle:
                    sealed = handle.read(4) == c20.MAGIC
            elif not path.is_dir():
                return self.say("File not found", BAD)
        except OSError as error:
            return self.say(str(error), BAD)
        if not self.close_editor():
            return
        self.source = path
        self.hint = None
        self.reset_prompt()
        for edit in (self.password, self.new, self.confirm, self.new_key):
            edit.clear()
        beside = path.with_suffix(".key")
        keys = [beside] if beside.is_file() else list(path.parent.glob("*.key"))
        self.key.setText(str(keys[0]) if len(keys) == 1 else "")
        self.info.setText(html.escape(path.name))
        self.set_mode("open" if sealed else "lock")
        self.listing(path if path.is_dir() else path.parent)
        self.view(2)
        self.say("Locked. Enter the password." if sealed else "Choose a password and key to encrypt.")
        (self.password if sealed else self.new).setFocus()

    def set_mode(self, mode):
        self.mode = mode
        opening, locking, changing = mode == "open", mode == "lock", mode == "change"
        self.password.setVisible(not locking)
        self.new.setVisible(not opening)
        self.confirm.setVisible(not opening)
        self.new_key_row.setVisible(changing)
        self.password.setPlaceholderText("Current password" if changing else "Password")
        self.new.setPlaceholderText("Password (12+ characters)" if locking else "New password (12+ characters)")
        self.new_key.setPlaceholderText("New key file (optional)")
        self.primary.setText({"lock": "Encrypt", "open": "Unlock and edit", "change": "Save new password"}[mode])
        self.run.setVisible(opening)
        self.decrypt.setVisible(opening)
        self.change.setVisible(not locking)
        self.change.setText("Cancel" if changing else "Change password")

    def view(self, index, glyphs=False):
        if index == 1:
            try:
                self.dump.setHtml(hex_dump(crypta.load(self.source)))
            except (OSError, c20.CryptaError) as error:
                return self.say(str(error), BAD)
        self.views.setCurrentIndex(index)
        self.code_tab.setVisible(bool(self.source))
        self.bytes_tab.setVisible(self.mode in ("open", "change"))
        self.code_tab.setChecked(index in (0, 2))
        self.bytes_tab.setChecked(index == 1)
        self.save_button.setVisible(bool(self.session))
        self.run_button.setVisible(bool(self.session) and self.runnable())
        self.title_editor()
        self.update_bar()
        Sweep(self.views, glyphs)

    def show_code(self):
        self.view(0 if self.session else 2 if self.source else 3)

    def show_bytes(self):
        if self.source and self.mode in ("open", "change"):
            self.view(1)
        else:
            self.say("Open a .cr20 file to see its encrypted bytes", BAD)

    def title_editor(self):
        if not self.source:
            return self.tab.setText("Welcome")
        dot = "  ●" if self.session and self.editor.document().isModified() else ""
        self.tab.setText(self.source.name + dot)

    def update_bar(self):
        if not self.session:
            return self.position.setText("20 layers of AES-GCM and ChaCha20")
        cursor = self.editor.textCursor()
        ending = "CRLF" if self.session[4] == "\r\n" else "LF"
        self.position.setText(f"Ln {cursor.blockNumber() + 1}, Col {cursor.positionInBlock() + 1}"
                              f"      {self.language}      UTF-8      {ending}")

    def open_editor(self, text, session):
        self.session, self.path = session, session[0]
        lang = self.hint or lang_of(session[3], self.path)
        suffix = "." + lang if lang else Path(self.path.stem).suffix.lower()
        self.language = LANGS[suffix][0] if suffix in LANGS else "Text"
        self.colors.setDocument(None)
        if suffix in LANGS:
            self.colors.lang = suffix
            self.colors.setDocument(self.editor.document())
        self.editor.setPlainText(text.replace("\r\n", "\n"))
        self.view(0, True)
        self.editor.setFocus()
        self.say(f"Unlocked {self.path.name}", GOOD)
        extras.remember(self.path, self.tongue())
        self.listing(self.folder)

    def close_editor(self):
        if not self.session:
            return True
        if self.busy or self.editor.document().isModified() and QMessageBox.question(
                self, "CRYPTA", "Discard unsaved changes?",
                QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Discard:
            return False
        self.close_console()
        self.session = None
        self.editor.clear()
        return True

    def close_tab(self):
        if self.source and not self.busy:
            self.load_path(self.source)

    def act(self, name):
        if self.busy:
            return
        try:
            job = self.prepare(name)
        except Exception as error:
            return self.say(str(error), BAD)
        self.launch(job)

    def set_busy(self, busy):
        self.busy = busy
        self.form.setEnabled(not busy)
        self.save_button.setEnabled(not busy)
        for ring in self.findChildren(Ring):
            ring.speed = 7 if busy else 0.6
        if busy:
            self.say("Working…")
        else:
            self.editor.setReadOnly(False)
            self.listing(self.folder)

    def toggle_explorer(self):
        self.slider = QVariantAnimation(self)
        self.slider.setDuration(260)
        self.slider.setEasingCurve(QEasingCurve.OutCubic)
        self.slider.setStartValue(self.panel.width())
        self.slider.setEndValue(260 if self.panel.width() < 130 else 0)
        self.slider.valueChanged.connect(self.panel.setFixedWidth)
        self.slider.start()

    def toggle_terminal(self):
        if self.term.isHidden():
            self.show_terminal()
        else:
            self.term.hide()

    def dropEvent(self, event):
        local = event.mimeData().urls()[0].toLocalFile()
        if local and self.proc.state() == QProcess.NotRunning:
            self.choose(Path(local))

    def closeEvent(self, event):
        if self.busy or not self.close_editor():
            return event.ignore()
        self.proc.kill()
        self.proc.waitForFinished(1000)
        event.accept()


    def key_field(self):
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(placeholderText="Key file")
        edit.setAcceptDrops(False)
        row.addWidget(edit, 1)
        row.addWidget(button("Browse", lambda: self.browse(edit)))
        row.addWidget(button("New", lambda: self.create_key(edit)))
        return edit, holder

    def toggle_change(self):
        for edit in (self.password, self.new, self.confirm, self.new_key):
            edit.clear()
        self.set_mode("open" if self.mode == "change" else "change")

    def primary_action(self):
        self.act({"lock": "encrypt", "open": "edit", "change": "save"}[self.mode])

    def launch(self, job):
        self.set_busy(True)

        def work():
            try:
                self.done.emit(job(), None)
            except Exception as error:
                self.done.emit(None, error)

        threading.Thread(target=work).start()

    def prepare(self, name):
        source, key = self.source, need(self.key, "Choose a key file, or press New")
        if name == "encrypt":
            password = crypta.check_password(self.new.text(), self.confirm.text())
            ending = crypta.TYPES.get(source.suffix.lower()) if source.is_file() else None
            out = free(source.with_suffix(f".{ending}cr20") if ending else source.with_name(source.name + ".cr20"))

            def encrypt():
                key_bytes = c20.read_keyfile(Path(key))
                if source.is_dir():
                    kind, data = "dir", crypta.pack(source)
                else:
                    kind, data = crypta.TYPES.get(source.suffix.lower(), "bin"), crypta.load(source)
                crypta.save(out, crypta.seal(kind, data, password, key_bytes))
                return lambda: (extras.remember(out, kind), self.saved(out))

            return encrypt

        typed = need(self.password, "Enter the password")
        if name == "save":
            password = crypta.check_password(self.new.text(), self.confirm.text())
            new_key = self.new_key.text() or key

        def unlock():
            key_bytes = c20.read_keyfile(Path(key))
            kind, data = crypta.open_sealed(crypta.load(source), typed, key_bytes)
            if name == "run" and not (self.hint or lang_of(kind, source)):
                raise c20.CryptaError("Unknown language. In the terminal: ;CRYPTA js file.cr20 -;20 (or py, rs)")
            if name in ("edit", "run"):
                if kind == "dir":
                    raise c20.CryptaError("Folder packages can't be edited. Use Decrypt.")
                if b"\0" in data:
                    raise c20.CryptaError("This isn't a text file. Use Decrypt.")
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    raise c20.CryptaError("This isn't UTF-8 text. Use Decrypt.")
                session = (source, unicodedata.normalize("NFC", typed), key_bytes, kind,
                           "\r\n" if "\r\n" in text else "\n")
                return lambda: (self.open_editor(text, session), self.start(data) if name == "run" else None)
            base = source.with_suffix("") if source.suffix.lower() in SEALED else source.with_name(source.name + ".out")
            if name == "save":
                out = free(base.with_name(f"{base.stem}-new{base.suffix}{source.suffix}"))
                crypta.save(out, crypta.seal(kind, data, password, c20.read_keyfile(Path(new_key))))
                return lambda: (extras.remember(out, kind), self.saved(out))
            out = free(base.with_name(f"{base.name}.{kind}") if kind in ("py", "js", "rs") and base.suffix.lower() != "." + kind else base)
            if kind == "dir":
                crypta.unpack(data, out)
            else:
                crypta.save(out, data)
            return lambda: self.say(f"Saved {out.name}", GOOD)

        return unlock

    def saved(self, out):
        self.load_path(out)
        self.say(f"Saved {out.name}", GOOD)

    def finish(self, result, error):
        self.set_busy(False)
        if error:
            self.say(str(error), BAD)
            self.password.selectAll()
            if not self.term.isHidden():
                self.echo(f"✘ {error}\n", BAD)
        else:
            for edit in (self.password, self.new, self.confirm):
                edit.clear()
            result()

    def start(self, data):
        if self.proc.state() != QProcess.NotRunning:
            return self.say("A program is already running", BAD)
        self.say("")
        if self.term.isHidden():
            self.term.show()
            self.grow_terminal()
        self.reset_prompt()
        self.entry.setPlaceholderText("Input for your program, then press Enter")
        self.failed = False
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")
        lang = self.tongue()
        self.rust_dir = self.binary = None
        found = extras.find(lang)
        if not found:
            return self.set_up(lang, data)
        program, extra = found
        env = QProcessEnvironment.systemEnvironment()
        for name, value in {"PYTHONIOENCODING": "utf-8", **extra}.items():
            env.insert(name, value)
        self.proc.setProcessEnvironment(env)
        if lang == 'rs':
            self.rust_dir = Path(tempfile.mkdtemp(prefix="crypta-rs-"))
            self.binary = self.rust_dir / ("program.exe" if sys.platform == "win32" else "program")
            args = ["--edition", "2021", "--crate-name", "program", "-o", str(self.binary), "-"]
        elif lang == 'js':
            args = ["-e", JS_CHILD, "--", str(self.path)]
        else:
            args = ["-u", "-c", CHILD, str(self.path)]
        self.echo(f"$ {'rustc' if self.rust_dir else 'node' if lang == 'js' else 'python'} {self.path.name}\n", MUTED)
        self.state.setText(f"<span style='color:{GOOD}'>●</span>  <b>Terminal</b>  running")
        self.stop.setEnabled(True)
        self.proc.start(program, args)
        if self.rust_dir:     # rustc reads the source from memory until the input closes
            self.proc.write(data)
            self.proc.closeWriteChannel()
        else:
            self.proc.write(f"{len(data)}\n".encode() + data)
        self.entry.setFocus()

    def echo(self, text, color="#d7dae0"):
        cursor = self.output.textCursor()
        cursor.movePosition(QTextCursor.End)
        style = QTextCharFormat()
        style.setForeground(QColor(color))
        cursor.insertText(text, style)
        self.output.setTextCursor(cursor)

    def read(self):
        text = self.decoder.decode(bytes(self.proc.readAllStandardOutput())).replace("\r\n", "\n")
        at = 0 if self.failed else text.find("Traceback (most recent")
        if at < 0:
            return self.echo(text)
        self.failed = True
        self.echo(text[:at])
        self.echo(text[at:], BAD)

    def send(self):
        line = self.entry.text()
        self.entry.clear()
        if self.proc.state() != QProcess.NotRunning:
            self.echo(line + "\n", ACCENT)
            self.proc.write((line + "\n").encode())
        elif self.busy:
            return
        elif self.asking:
            then = self.asking
            self.reset_prompt()
            then(line)
        elif line.strip():
            self.command(line.strip())

    def command(self, line):
        self.echo(f"❯ {line}\n", ACCENT)
        match = COMMAND.match(line)
        word, _, rest = line.partition(" ")
        lang, _, name = rest.partition(" ")
        if match:
            self.run_file(match.group(2), match.group(1))
        elif word == "run" and rest:
            self.run_file(*((name, lang) if lang in ("py", "js", "rs") and name else (rest,)))
        elif line == "clear":
            self.output.clear()
        elif line == "help":
            self.echo(";CRYPTA file.cr20 -;20   unlock and run a file\n"
                      ";CRYPTA js file.cr20 -;20   run it as js (also py, rs)\n"
                      "run file.cr20            the same, shorter\n"
                      "clear                    empty the terminal\n", MUTED)
        else:
            self.echo("Unknown command. Type help.\n", BAD)

    def run_file(self, name, hint=None):
        path = (self.folder / name.strip().strip('"')).resolve()
        if not path.is_file():
            return self.echo(f"File not found: {path}\n", BAD)
        if self.session and self.session[0] == path:
            self.hint = hint or self.hint
            if not self.runnable():
                return self.echo("Only Python, JavaScript and Rust files can be run.\n", BAD)
            return self.run_editor()
        self.load_path(path)
        if self.source != path:
            return
        self.hint = hint
        self.show_terminal()
        if self.mode != "open":
            return self.echo("That is not an encrypted file.\n", BAD)
        if self.key.text():
            self.ask("Password:", self.got_password, hidden=True)
        else:
            self.ask("Key file path:", self.got_key)

    def got_key(self, line):
        if not line.strip():
            return self.echo("Cancelled.\n", MUTED)
        self.key.setText(str(self.folder / line.strip().strip('"')))
        self.ask("Password:", self.got_password, hidden=True)

    def got_password(self, line):
        if not line:
            return self.echo("Cancelled.\n", MUTED)
        self.password.setText(line)
        self.act("run")

    def ask(self, prompt, then, hidden=False):
        self.asking = then
        self.echo(prompt + "\n", MUTED)
        self.entry.setEchoMode(QLineEdit.Password if hidden else QLineEdit.Normal)
        self.entry.setPlaceholderText(prompt + (" (hidden)" if hidden else ""))
        self.entry.setFocus()

    def reset_prompt(self):
        self.asking = None
        self.entry.setEchoMode(QLineEdit.Normal)
        self.entry.setPlaceholderText(IDLE)

    def show_terminal(self):
        if self.term.isHidden():
            self.term.show()
            self.grow_terminal()
        self.entry.setFocus()

    def ended(self, code, status):
        if self.rust_dir:
            if self.binary and status == QProcess.NormalExit and not code:     # compiled: now run it
                binary, self.binary = self.binary, None
                self.echo("Compiled. Running...\n", MUTED)
                return self.proc.start(str(binary), [])
            shutil.rmtree(self.rust_dir, ignore_errors=True)
            self.rust_dir = None
        self.stop.setEnabled(False)
        self.entry.setPlaceholderText(IDLE)
        good = status == QProcess.NormalExit and not code
        note = "finished" if good else "stopped" if status != QProcess.NormalExit else f"exit code {code}"
        color = GOOD if good else BAD
        self.echo(f"\n[{note}]\n", color)
        self.state.setText(f"<span style='color:{color}'>●</span>  <b>Terminal</b>  {note}")

    def close_console(self):
        self.proc.kill()
        self.proc.waitForFinished(1000)
        self.term.hide()

    def grow_terminal(self):
        total = max(sum(self.split.sizes()), self.split.height())
        self.rise = QVariantAnimation(self)
        self.rise.setDuration(320)
        self.rise.setEasingCurve(QEasingCurve.OutCubic)
        self.rise.setStartValue(0)
        self.rise.setEndValue(240)
        self.rise.valueChanged.connect(lambda h: self.split.setSizes([total - h, h]))
        self.rise.start()

    def pulse(self):
        if self.proc.state() != QProcess.NotRunning:
            self.lit = not self.lit
            color = GOOD if self.lit else "#2f5c46"
            self.state.setText(f"<span style='color:{color}'>●</span>  <b>Terminal</b>  running")

    def code(self):
        return self.editor.document().toRawText().replace("\u2029", "\n")

    def set_up(self, lang, data):
        if self.setting_up:
            return self.echo("Setup is still running.\n", MUTED)
        name = extras.NAMES[lang]
        question = f"{name} is needed to run this file.\nDownload it once from the official site ({extras.SIZES[lang]})?"
        if QMessageBox.question(self, "CRYPTA", question) != QMessageBox.Yes:
            return
        self.setting_up, self.pending = True, (self.path, data)
        self.echo(f"Setting up {name}...\n", MUTED)

        def job():
            try:
                extras.install(lang, self.note.emit)
                self.ready.emit("")
            except Exception as error:
                self.ready.emit(str(error) or "Setup failed.")

        threading.Thread(target=job, daemon=True).start()

    def setup_done(self, error):
        self.setting_up = False
        pending, self.pending = self.pending, None
        if error:
            return self.echo(f"✘ {error}\n", BAD)
        self.echo("Ready.\n", GOOD)
        if pending and self.session and self.path == pending[0]:
            self.start(pending[1])

    def first_setup(self):
        """Fetch the logos, and offer to set up whatever language tools are missing."""
        declined = extras.BASE / "declined"
        missing = []
        if sys.platform == "win32" and not declined.is_file():
            missing = [lang for lang in extras.NAMES if not extras.find(lang)]
        if missing:
            names = ", ".join(extras.NAMES[lang] for lang in missing)
            if QMessageBox.question(self, "CRYPTA", f"Set up {names} now?\nThey download from their official "
                                    "sites and may total several hundred MB.") == QMessageBox.Yes:
                self.setting_up = True
                self.show_terminal()
            else:
                missing = []
                extras.BASE.mkdir(parents=True, exist_ok=True)
                declined.touch()

        def job():
            errors = []
            try:
                extras.fetch_logos(self.note.emit)
                self.logos.emit()
            except OSError as error:
                self.note.emit(f"Logos: {error}\n")
            for lang in missing:
                try:
                    extras.install(lang, self.note.emit)
                except Exception as error:
                    errors.append(f"{extras.NAMES[lang]}: {error}")
            if missing:
                self.ready.emit("; ".join(errors))

        threading.Thread(target=job, daemon=True).start()

    def show_logos(self):
        if sys.platform == "win32":
            try:
                register_icons()
            except Exception as error:
                self.say(f"Could not set up file icons: {error}", BAD)
        self.listing(self.folder)

    def runnable(self):
        return bool(self.tongue())

    def tongue(self):
        return self.hint or lang_of(self.session[3], self.session[0])

    def run_editor(self):
        if self.session and self.runnable() and not self.busy:
            self.start(self.code().encode("utf-8"))

    def save_editor(self):
        if not self.session or self.busy or not self.editor.document().isModified():
            return
        path, password, key, kind, newline = self.session
        data = self.code().replace("\n", newline).encode("utf-8")
        self.editor.setReadOnly(True)

        def job():
            replace_file(path, crypta.seal(kind, data, password, key))

            def saved():
                self.editor.document().setModified(False)
                if self.views.currentIndex() == 1:
                    self.view(1)
                self.say(f"Saved {path.name}", GOOD)
            return saved

        self.launch(job)

    def pick_file(self):
        name = QFileDialog.getOpenFileName(self)[0]
        if name:
            self.load_path(Path(name))

    def pick_folder(self):
        name = QFileDialog.getExistingDirectory(self)
        if name:
            self.load_path(Path(name))

    def browse(self, edit):
        name = QFileDialog.getOpenFileName(self, "Key file", str(self.source.parent),
                                           "Key files (*.key);;All files (*)")[0]
        if name:
            edit.setText(name)

    def create_key(self, edit):
        suggested = str(free(self.source.with_suffix(".key")))
        name = QFileDialog.getSaveFileName(self, "New key", suggested, "Key files (*.key)")[0]
        if not name:
            return
        try:
            crypta.save(Path(name), secrets.token_bytes(c20.KEYFILE_SIZE))
        except Exception as error:
            return self.say(str(error), BAD)
        edit.setText(name)
        self.say("Key created. Back it up.", GOOD)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()


if __name__ == "__main__":
    if "--remove-icons" in sys.argv and sys.platform == "win32":
        extras.unregister_types()
        sys.exit()
    if sys.platform == "win32":  # show our icon in the taskbar, not Python's
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("crypta.app")
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setWindowIcon(app_icon())
    if hasattr(app.styleHints(), "setColorScheme"):
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    window = App()
    window.show()
    if sys.platform == "win32":
        try:
            register_icons()
        except Exception as error:
            window.say(f"Could not set up file icons: {error}", BAD)
    if len(sys.argv) > 1:     # a file that was double-clicked in Explorer
        window.load_path(Path(sys.argv[1]))
    window.first_setup()
    sys.exit(app.exec())
