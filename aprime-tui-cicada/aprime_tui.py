#!/usr/bin/env python3
"""Display transport measurements, outcome verification reports and Retain decisions.

Producers write JSON objects or JSON Lines. This module validates their display shape,
keeps a bounded terminal history and can replay built-in examples. Signature
verification, cluster access and state changes belong to the producing commands.
"""

import argparse
import json
import os
import queue
import re
import select
import shutil
import signal
import sys
import threading
import time
import unicodedata
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path


GROUPS = ("Все", "Транспорт", "Доверие", "Retain")
TAB_KEYS = tuple(str(i) for i in range(1, len(GROUPS) + 1))
CASES = {"enrolled": "Закреплённый ключ", "other_key": "Другой ключ сервера",
         "other_key_control": "Контроль второго ключа", "no_reader": "Без сертификата читателя",
         "reader_expired": "Срок сертификата истёк", "reader_future": "Сертификат ещё не действует",
         "tls_version_control": "Контроль версии TLS"}
STAGES = {"http": "HTTP получен", "tls_closed": "TLS закрыт", "tls_refused": "Отказ TLS",
          "no_connection": "Без подключения", "launch_error": "Ошибка запуска", "timeout": "Тайм-аут",
          "protocol_error": "Ошибка протокола"}
FILE_LIMIT = 16 * 1024 * 1024
LINE_LIMIT = 1024 * 1024
HISTORY = 500


PRODUCT_NAME = "NeGNU SHUE"


@dataclass(frozen=True)
class Record:
    """One immutable journal entry produced by decode from a single input object.

    group selects a journal tab. name and result label the observation, tone selects
    a display colour, and subtitle identifies the source or participants. fields is
    an ordered sequence of label and value pairs for the detail pane and plain-text
    output. A displayed result describes what its producer reported.
    """
    group: str
    name: str
    result: str
    tone: str
    subtitle: str
    fields: tuple


def safe(value):
    """Prepare an external label or diagnostic for a single-width terminal cell layout.

    Inspect at most the first 256 characters and replace control, combining, wide and
    full-width characters with a question mark before rendering.
    """
    return "".join(ch if ch.isprintable() and unicodedata.category(ch)[0] not in ("M", "C")
                   and unicodedata.east_asian_width(ch) not in ("W", "F") else "?"
                   for ch in str(value)[:256])


def field(obj, key, kind):
    """Read a required JSON member of the exact Python type expected by its producer
    profile.

    Reject missing values, empty strings and type substitutions such as a JSON boolean
    in an integer field. Raise ValueError with the offending key.
    """
    value = obj.get(key)
    if type(value) is not kind or (kind is str and not value):
        raise ValueError(f"неверное или отсутствующее поле {key}")
    return value


def stamp(obj, key):
    """Display a timezone-qualified report timestamp in UTC.

    Check the date and offset and retain the original fractional seconds, up to nine
    digits, so events within one second remain distinguishable in the detail pane.
    """
    raw = field(obj, key, str)
    match = re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d{1,9})?(?:Z|[+-]\d\d:\d\d)", raw)
    if not match:
        raise ValueError(f"некорректное время {key}")
    try:
        when = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        seconds = when.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        return seconds + (match.group(1) or "") + " UTC"
    except (ValueError, OverflowError):
        raise ValueError(f"некорректное время {key}") from None


def measurement(obj, key, *, exit_code=False):
    """Format a reported integer counter.

    An explicit JSON null means the observer supplied no measurement. A missing field is
    invalid. Negative values are accepted only for a process exit code, where they can
    identify termination by a signal.
    """
    if key in obj and obj[key] is None:
        return "нет данных"
    value = field(obj, key, int)
    if value < 0 and not exit_code:
        raise ValueError(f"отрицательный счётчик {key}")
    return str(value)


def transport_record(obj):
    """Project one transport-lab case into the journal.

    Server GETs and HTTP bytes, proxy TCP accepts and SOCKS CONNECTs, and optional
    client dial or DNS traces each keep their own labels. Older rows without a proxy
    observation omit those fields. The producer's pass flag determines whether the case
    met its expectation, including an expected refusal.
    """
    case, client, server, stage = [safe(field(obj, k, str)) for k in ("case", "client", "server", "stage")]
    ok = field(obj, "pass", bool)
    fields = [("Тест", "пройден" if ok else "расхождение"), ("Этап", stage),
              ("Клиент", client), ("Сервер", server),
              ("GET", measurement(obj, "gets")), ("Байты HTTP", measurement(obj, "http_bytes"))]
    # The original four-row sample predates the proxy observer and hard-coded socks_connect.
    if "tcp_accepted" in obj:
        fields.extend((("TCP принят", measurement(obj, "tcp_accepted")),
                       ("CONNECT", measurement(obj, "socks_connect"))))
    fields.extend((("Код клиента", measurement(obj, "client_exit", exit_code=True)), ("Сценарий", case)))
    for key, label in (("result", "Результат"), ("tls_reason", "Причина TLS"), ("observer_error", "Наблюдатель")):
        if obj.get(key) is not None:
            fields.append((label, safe(field(obj, key, str))))
    if obj.get("client_trace") is not None:
        trace = field(obj, "client_trace", dict)
        fields.append(("Фаза клиента", safe(field(trace, "phase", str))))
        for key, label in (("socks_dials", "Dial SOCKS"), ("direct_dials", "Прямой Dial"), ("dns_start", "DNSStart"),
                           ("server_pin_refusals", "Отказ SPKI"), ("net_dial_calls", "Вызовы Dial"),
                           ("net_lookup_calls", "Вызовы DNS")):
            if key in trace:
                fields.append((label, measurement(trace, key)))
        for key, label in (("checked_at", "Проверка"), ("open_finished_at", "Конец Open")):
            if key in trace:
                fields.append((label, stamp(trace, key)))
    if obj.get("reader_certificate") is not None:
        reader = field(obj, "reader_certificate", dict)
        fields.extend((("Читатель с", stamp(reader, "not_before")), ("Читатель до", stamp(reader, "not_after")),
                       ("Хеш читателя", safe(field(reader, "credential_digest", str)))))
    tone = "red" if not ok else ("green" if stage == "http" else "amber")
    return Record("Транспорт", CASES.get(case, case), STAGES.get(stage, stage) if ok else "Расхождение",
                  tone, f"{client} → {server}", tuple(fields))


def outcome_record(obj):
    """Read a historical, registered or checkpoint-bearing outcome and check its shape.

    Registered results add target identity and storage time. Checkpoint results report a
    current decision at a stated time. Reject ambiguous wrappers or a trust flag
    inconsistent with the mode before presenting the producer's CI verdict and observed
    workload fields.
    """
    registered = "Target" in obj or "StoredAt" in obj
    checkpoint = "Checkpoint" in obj
    if (registered and checkpoint) or ("Outcome" in obj) != (registered or checkpoint):
        raise ValueError("неоднозначная или неполная форма отчёта Outcome")
    report = field(obj, "Outcome", dict) if registered or checkpoint else obj
    current = field(report, "CurrentTrust", bool)
    ci = field(report, "CISuccess", bool)
    verdict = safe(field(report, "Verdict", str))
    observed = safe(field(report, "ObservedState", str))
    if current != checkpoint:
        raise ValueError("CurrentTrust не соответствует форме отчёта v2")
    fields = [("Оценка", stamp(report, "AsOf")), ("Годен до", stamp(report, "ValidUntil")),
              ("CISuccess", str(ci).lower()), ("CurrentTrust", str(current).lower()),
              ("Вердикт", verdict), ("Состояние", observed)]
    if "EvidenceReceivedAt" in report:
        fields.append(("Получено", stamp(report, "EvidenceReceivedAt")))
    if checkpoint:
        fields.append(("Checkpoint", stamp(field(obj, "Checkpoint", dict), "CheckedAt")))
    if registered:
        target = field(obj, "Target", dict)
        fields.append(("Сохранено", stamp(obj, "StoredAt")))
        for key, label in (("ClusterIdentity", "Кластер"), ("Namespace", "Namespace"), ("Name", "Ресурс"), ("UID", "UID")):
            fields.append((label, safe(field(target, key, str))))
        fields.append(("Поколение", str(field(target, "Generation", int))))
    if report.get("ImageID"):
        fields.append(("Образ", safe(field(report, "ImageID", str))))
    ok = ci and verdict == "succeeded" and observed == "fields_match"
    label = "На момент проверки" if checkpoint else "Исторический отчёт"
    tone = ("green" if checkpoint else "blue") if ok else "red"
    name = "Оценка доверия" if checkpoint else ("Зарегистрированный отчёт" if registered else "Проверка архива")
    source = "current verify" if checkpoint else ("verify --registered" if registered else "verify")
    return Record("Доверие", name, label if ok else "Требует проверки", tone, "outcome / " + source, tuple(fields))


def decode(obj):
    """Select a display profile for one JSON object.

    Transport cases, outcome reports and Retain watch decisions use distinct required
    fields. Unknown or malformed shapes raise ValueError. Rendering a report grants no
    permission to operate a workload.
    """
    if not isinstance(obj, dict):
        raise ValueError("ожидается JSON-объект")
    if "case" in obj:
        return transport_record(obj)
    if "Outcome" in obj or "CurrentTrust" in obj:
        return outcome_record(obj)
    if "Action" in obj and "Phase" in obj:
        action, phase, plan, operation = [safe(field(obj, k, str)) for k in ("Action", "Phase", "PlanID", "OperationID")]
        return Record("Retain", "Решение Retain", action, "blue", "aprime-secureworkload-retain watch",
                      (("Действие", action), ("Фаза", phase), ("План", plan), ("Операция", operation)))
    raise ValueError("неизвестный формат отчёта")


def demo_records():
    """Create a repeatable sequence of four transport controls and two trust reports
    through the same decoder used for file input.

    Session replays these in memory. Their fixed times and counters are synthetic
    examples.
    """
    cases = [("enrolled", "http", 1, 132, 0), ("other_key", "tls_closed", 0, 0, 90),
             ("other_key_control", "http", 1, 132, 0), ("no_reader", "tls_refused", 0, 0, 56)]
    records = [decode({"case": k, "client": "curl", "server": "python", "stage": s,
                       "gets": g, "http_bytes": b, "client_exit": e, "pass": True})
               for k, s, g, b, e in cases]
    historical = {"AsOf": "2026-01-15T12:10:02Z", "ValidUntil": "2026-01-15T12:10:30Z",
                  "CISuccess": True, "CurrentTrust": False, "Verdict": "succeeded", "ObservedState": "fields_match"}
    records.append(decode(historical))
    current = dict(historical, CurrentTrust=True, AsOf="2026-01-15T12:10:07Z")
    records.append(decode({"Outcome": current, "Checkpoint": {"CheckedAt": current["AsOf"]}}))
    return tuple(records)


DEMO = demo_records()
INTERVAL = 1.65
DEFAULT_THEME = "forest"
LAMP_DURATION = 1.4


class Session:
    """Own the state of one terminal viewing session.

    Entries receive increasing sequence numbers and the deque evicts old entries after
    HISTORY. Tabs filter the retained entries, and selection uses a sequence number so
    incoming records can be followed or inspected. Demo playback has its own elapsed
    time. Source errors and end of input remain available to the renderer.
    """

    def __init__(self, source, name="", motion=True, theme=DEFAULT_THEME):
        """Set the input source, theme, motion setting and empty journal.

        Demo sessions seed their first frame immediately. File and stream sessions wait
        for the caller to supply decoded records.
        """
        self.source, self.name, self.motion = source, name, motion
        self.theme = theme
        self.lamp_elapsed = 0.0 if motion else LAMP_DURATION
        self.items = deque(maxlen=HISTORY)
        self.total = self.tab = 0
        self.page = 0
        self.selected = None
        self.closed = self.paused = False
        self.error = ""
        self.elapsed = 0.0
        if source == "demo":
            self.restart()

    def add(self, record):
        """Append a decoded record with the next session sequence number.

        When the viewer is following the newest entry or its selected entry has been
        evicted, reset the detail page so the replacement record opens at its first
        fields.
        """
        self.total += 1
        self.items.append((self.total, record))
        if self.selected is None or self.selected < self.items[0][0]:
            self.page = 0

    def restart(self):
        """Rewind the built-in demonstration, including selection, counters and playback
        time.

        When motion is disabled, load the entire sample immediately.
        """
        self.total = 0
        self.items.clear()
        self.elapsed = 0.0
        self.selected = None
        self.closed = self.paused = False
        self.advance(0 if self.motion else INTERVAL * len(DEMO))

    def advance(self, seconds):
        """Advance the lamp animation and release demo records due by elapsed playback
        time.

        Pausing or completing replay stops the demo clock. File and stream records only
        enter through add.
        """
        self.lamp_elapsed = min(LAMP_DURATION, self.lamp_elapsed + seconds)
        if self.source != "demo" or self.paused or self.closed:
            return
        self.elapsed += seconds
        while self.total < len(DEMO) and self.total * INTERVAL <= self.elapsed:
            self.add(DEMO[self.total])
        self.closed = self.total == len(DEMO)

    def visible(self):
        """Return retained sequence-number and record pairs in arrival order for the
        active tab.

        The first tab includes every group. Selection and paging operate on this
        filtered list.
        """
        return [(n, r) for n, r in self.items if self.tab == 0 or r.group == GROUPS[self.tab]]

    def index(self, entries):
        """Resolve the stored sequence number in a filtered list, falling forward to the
        first remaining entry at or after it.

        A following selection or a missing later entry resolves to the last index. An
        empty list yields minus one.
        """
        if self.selected is None:
            return len(entries) - 1
        return next((i for i, (n, _) in enumerate(entries) if n >= self.selected), len(entries) - 1)

    def key(self, key):
        """Apply a decoded navigation or playback key.

        Changing a tab resumes following its newest item. Selecting an older row fixes
        its sequence number. Restart and pause affect the built-in demonstration only.
        """
        if key == "t":
            themes = tuple(THEMES)
            self.theme = themes[(themes.index(self.theme) + 1) % len(themes)]
        if key in ("t", "l"):
            if self.motion:
                self.lamp_elapsed = 0.0
            return
        tab_key = key in TAB_KEYS
        if tab_key or key in ("left", "right", "up", "down", "end"):
            self.page = 0
        if tab_key or key in ("left", "right"):
            if tab_key:
                self.tab = int(key) - 1
            else:
                self.tab = (self.tab + (1 if key == "right" else -1)) % len(GROUPS)
            self.selected = None
        elif key in ("up", "down"):
            entries = self.visible()
            if entries:
                i = max(0, min(len(entries) - 1, self.index(entries) + (1 if key == "down" else -1)))
                self.selected = entries[i][0] if i < len(entries) - 1 else None
        elif key == "end":
            self.selected = None
        elif key == "d":
            self.page += 1
        elif self.source == "demo":
            if key == "r":
                self.restart()
            elif key == " " and not self.closed:
                self.paused = not self.paused


@dataclass(frozen=True)
class Theme:
    """Immutable colour choices used by both the live terminal and its preview.

    Background, panel, text and selection colours describe layout. The plate, ink and
    beam colours drive the header animation. Good, warning, info and error are the
    visual roles assigned to an already decoded result.
    """
    title: str
    bg: str
    panel: str
    pick: str
    text: str
    muted: str
    rule: str
    accent: str
    plate: str
    ink: str
    beam: str
    good: str
    warning: str
    info: str
    error: str


THEMES = {
    "forest": Theme("Лесной янтарь", bg="#111b17", panel="#1b2a22", pick="#293e31",
                    text="#e8eee1", muted="#bdc9b9", rule="#94a891", accent="#d3af6d",
                    plate="#16221b", ink="#c19b5e", beam="#fff0bd",
                    good="#93d4ad", warning="#e8bb77", info="#a4c5dd", error="#f6a5a0"),
    "steel": Theme("Синяя сталь", bg="#111d2a", panel="#1b2a3a", pick="#263f52",
                   text="#e2ecf2", muted="#b5c8d3", rule="#8da6b5", accent="#98c5d2",
                   plate="#162433", ink="#7ea9bc", beam="#e8faff",
                   good="#96d5be", warning="#f1c687", info="#b4caff", error="#f4a5ad"),
    "copper": Theme("Медная гравюра", bg="#231916", panel="#32241e", pick="#493127",
                    text="#f2e7db", muted="#cfbcae", rule="#b19a87", accent="#dfa281",
                    plate="#2b1e18", ink="#cf906d", beam="#ffe3b0",
                    good="#a2cd9e", warning="#f1c279", info="#a8c9d5", error="#ffa69c"),
    "dusk": Theme("Сумерки", bg="#201a2c", panel="#2b233b", pick="#42334f",
                  text="#eee8f5", muted="#c8bcd7", rule="#a699b8", accent="#c6addf",
                  plate="#271e34", ink="#ae94c9", beam="#f9e9ff",
                  good="#a3d0b8", warning="#edc58d", info="#b4c9ed", error="#f7a8b6"),
    "paper": Theme("Полевая тетрадь", bg="#eee7d5", panel="#e5dcc5", pick="#d7ccb2",
                   text="#282e28", muted="#445149", rule="#566157", accent="#465b48",
                   plate="#303d34", ink="#aab594", beam="#fff0c6",
                   good="#27553b", warning="#714717", info="#284769", error="#823e3f"),
}


def mix_color(low, high, amount):
    """Interpolate the RGB channels of two hexadecimal colours at a fractional position.

    The header animation supplies values between zero and one to obtain a sequence of
    intermediate lamp shades.
    """
    a = bytes.fromhex(low[1:])
    b = bytes.fromhex(high[1:])
    return "#" + bytes(round(x + (y - x) * amount) for x, y in zip(a, b)).hex()


@lru_cache(maxsize=len(THEMES))
def theme_styles(key):
    """Expand a named theme into foreground, background and emphasis tuples keyed by
    cell role.

    Include normal, selected and badge variants of result tones and eight lamp
    intensities. Renderers share the cached palette for that theme.
    """
    t = THEMES[key]
    styles = {
        "base": (t.text, t.bg, False), "head": (t.text, t.bg, True),
        "muted": (t.muted, t.bg, False), "dim": (t.rule, t.bg, False),
        "brand": (t.bg, t.accent, True), "mint": (t.accent, t.bg, True),
        "demo": (t.warning, t.bg, True), "tab": (t.text, t.pick, True),
        "panel": (t.text, t.panel, False), "panelhead": (t.text, t.panel, True),
        "panelmuted": (t.muted, t.panel, False), "paneldim": (t.rule, t.panel, False),
        "selected": (t.text, t.pick, True), "subselected": (t.muted, t.pick, False),
        "rail": (t.accent, t.pick, True),
    }
    for tone, color in (("green", t.good), ("amber", t.warning), ("blue", t.info), ("red", t.error)):
        styles[tone] = (color, t.bg, True)
        styles[tone + "sel"] = (color, t.pick, True)
        styles[tone + "chip"] = (t.bg, color, True)
    for level in range(8):
        strength = level / 7
        styles[f"lamp{level}"] = (mix_color(t.ink, t.beam, strength),
                                  mix_color(t.plate, t.beam, .16 * strength), False)
    return styles


# Existing renderers use these defaults; interactive sessions choose their own theme.
BG = THEMES[DEFAULT_THEME].bg
STYLES = theme_styles(DEFAULT_THEME)


def display_cells(text):
    """Map text to terminal columns, reserving the second cell of wide glyphs.

    The painter emits the leading glyph once. The empty continuation keeps
    column offsets valid for the Chinese title and for adjacent styled fields.
    External labels have already passed through safe().
    """
    cells = []
    for ch in text:
        cells.append(ch)
        if unicodedata.east_asian_width(ch) in ("W", "F"):
            cells.append("")
    return cells


class Screen:
    """Represent one frame as rows of character and style-role pairs.

    Layout writes to this in-memory grid, which is shared by the terminal painter and
    preview. Styles remain symbolic until a renderer chooses a palette.
    """

    def __init__(self, width, height):
        """Allocate a rectangular grid with one blank cell in the base style at each
        position.

        The caller supplies dimensions for this frame.
        """
        self.w, self.h = width, height
        self.rows = [[(" ", "base")] * width for _ in range(height)]

    def put(self, x, y, text, style="base", limit=None):
        """Write styled text from a zero-based column and row.

        Ignore an origin outside the grid and clip the text to the row end and any
        narrower field limit.
        """
        if not (0 <= y < self.h and 0 <= x < self.w):
            return
        width = self.w - x if limit is None else min(self.w - x, limit)
        if width < 1 or not text:
            return
        cells = display_cells(text)
        if len(cells) > width:
            stop = width - 1
            if cells[stop] == "":
                stop -= 1
            cells = cells[:stop] + ["…"]
        row = self.rows[y]
        end = x + len(cells)
        if row[x][0] == "":
            row[x - 1] = (" ", row[x - 1][1])
        if end < self.w and row[end][0] == "":
            row[end] = (" ", row[end][1])
        row[x:end] = [(ch, style) for ch in cells]

    def block(self, x, y, width, height, style):
        """Fill a rectangle with spaces in a single style.

        Each row uses the same clipping rules as text, so panels can share the drawing
        code at small terminal sizes.
        """
        for row in range(y, y + height):
            self.put(x, row, " " * max(0, width), style)



# Two columns by four dots per Braille cell keep the mark aligned with terminal text.
CICADA_LARGE = (
    " ⢷⣶⣤⡄⡀     ⣠⣤⡀     ⡀⣤⣴⣶⠇ ",
    "  ⠻⢮⣝⡪⢷⣶⣤⣀⣀⣸⣿⣀⣀⣠⣴⣶⠯⣚⣭⠾⠃  ",
    "    ⠉⢛⣳⣶⣭⣿⣟⣿⣿⣟⣿⣯⣵⣶⣛⠋⠁    ",
    " ⢀⣠⣶⣮⣭⡶⠞⠛⠛⠁⢸⣿ ⠙⠛⠛⠶⣮⣭⣶⣦⣀  ",
    "   ⠈       ⠘⡏       ⠈    ",
)
CICADA_SMALL = (
    "⠱⣦⣄⣀ ⢶⠆⢀⣀⣤⡶⠁",
    " ⠈⣙⣿⣿⣿⣿⣿⣟⡉  ",
    "⠐⠚⠋⠉⠁⢻⠃⠉⠉⠛⠒ ",
)
CICADA_MINI = (
    "⢑⡢⡶⣊⠁",
)


def draw_mascot(screen, tabs_end, title_end, source_x, elapsed):
    """Choose a header stencil that fits between the labels and source indicator.

    Paint its cells with lamp shades based on elapsed time so animation does not move
    journal content.
    """
    sprite = CICADA_LARGE
    x = source_x - len(sprite[0]) - 2
    if x < tabs_end + 1:
        sprite = CICADA_SMALL
        x = source_x - len(sprite[0]) - 2
        if x < title_end + 1:
            sprite = CICADA_MINI
            x = source_x
    else:
        screen.put(x - 1, 3, " ")
        screen.put(x + len(sprite[0]), 3, " ")

    width, height = len(sprite[0]), len(sprite)
    moving = elapsed < LAMP_DURATION
    progress = min(1.0, elapsed / LAMP_DURATION)
    smooth = progress * progress * (3 - 2 * progress)
    radius = max(2.2, width * .24)
    centre = -radius - height + smooth * (width + 2 * radius + 2 * height)
    for dy, line in enumerate(sprite):
        for dx, ch in enumerate(line):
            level = 0
            if moving:
                offset_y = dy - (height - 1) / 2
                offset_x = dx + .78 * offset_y - centre
                spot = 1 - (offset_x / radius) ** 2 - (offset_y / (height * 1.2)) ** 2
                level = round(7 * max(0, spot) ** 1.4)
            screen.put(x + dx, dy, ch, f"lamp{level}")


def frame(session, width, height, tick=0, *, color=True):
    """Lay out a session for one terminal size.

    Wide windows show the filtered journal beside its selected record. Narrow windows
    prioritise the details, and very small windows show a size hint. The result is a
    Screen for a terminal or preview renderer.
    """
    screen = Screen(max(1, width), max(1, height))
    if width < 35 or height < 17:
        screen.put(0, 0, f"{PRODUCT_NAME}  Консоль проверок", "mint")
        screen.put(0, 2, "Окно от 36 × 17 · Q выход", "muted")
        return screen
    pad = 3 if width >= 76 else 1
    end = width - pad
    wide = width >= 76 and height >= 20
    brand = f" {PRODUCT_NAME} "
    title = "Консоль проверок"
    title_x = pad + len(display_cells(brand)) + 2
    source = {"demo": "ДЕМО", "file": "ФАЙЛ", "stream": "ПОТОК"}[session.source]
    source_x = end - len(source) - 2
    screen.put(pad, 1, brand, "brand")
    screen.put(title_x, 1, title, "head", source_x - title_x - 1)
    screen.put(source_x, 1, "● " + source, "demo" if session.source == "demo" else "mint")
    screen.put(pad, 3, "─" * (end - pad), "dim")
    cursor = pad
    for i, group in enumerate(GROUPS):
        count = sum(1 for _, rec in session.items if i == 0 or rec.group == group)
        label = f" {group} {count} " if width >= 50 else f" {group} "
        screen.put(cursor, 4, label, "tab" if session.tab == i else "muted")
        cursor += len(label) + 1
    draw_mascot(screen, cursor, title_x + len(title), source_x,
                session.lamp_elapsed if color else LAMP_DURATION)
    entries = session.visible()
    index = session.index(entries)
    page_count = 1
    bottom = height - 4
    split = pad
    if wide:
        split = min(width // 2 - 2, 48)
        screen.put(pad, 7, "ЖУРНАЛ", "dim")
        if session.total > HISTORY:
            screen.put(pad + 9, 7, f"последние {HISTORY}", "dim", split - pad - 12)
        slots = max(1, (bottom - 9) // 2)
        start = max(0, min(index - slots + 1, len(entries) - slots))
        for i in range(start, min(start + slots, len(entries))):
            num, rec = entries[i]
            y = 9 + 2 * (i - start)
            selected = i == index
            if selected:
                screen.block(pad, y, split - pad - 2, 2, "selected")
                screen.put(pad, y, "▌", "rail")
                screen.put(pad, y + 1, "▌", "rail")
            screen.put(pad + 2, y, str(num).rjust(2, "0"), "subselected" if selected else "dim", 4)
            screen.put(pad + 7, y, rec.name, "selected" if selected else "head", split - pad - 10)
            screen.put(pad + 7, y + 1, rec.result, rec.tone + ("sel" if selected else ""), split - pad - 10)
    screen.block(split, 6, end - split, bottom - 6, "panel")
    ix, room = split + 2, end - split - 4
    if entries:
        num, rec = entries[index]
        screen.put(ix, 7, rec.group.upper(), "paneldim", room - 7)
        seq = f"#{num:02d}"
        screen.put(end - 2 - len(seq), 7, seq, "paneldim")
        if height >= 24:
            screen.put(ix, 9, rec.name, "panelhead", room)
            screen.put(ix, 10, rec.subtitle, "panelmuted", room)
            screen.put(ix, 12, " " + rec.result + " ", rec.tone + "chip", room)
            detail_y = 14
        else:
            screen.put(ix, 8, rec.name, "panelhead", room)
            screen.put(ix, 9, " " + rec.result + " ", rec.tone + "chip", room)
            detail_y = 10
        # Wrap long image digests as well as narrow date fields; every row remains reachable.
        value_width = max(1, room - 13)
        details = []
        for label, value in rec.fields:
            for i in range(0, len(value) or 1, value_width):
                details.append((label if i == 0 else "", value[i:i + value_width]))
        capacity = max(1, bottom - detail_y)
        page_count = max(1, (len(details) + capacity - 1) // capacity)
        page = session.page % page_count
        if page_count > 1:
            page_text = f"D {page + 1}/{page_count}"
            screen.put(end - len(seq) - len(page_text) - 5, 7, page_text, "panelmuted")
        for y, (label, value) in enumerate(details[page * capacity:(page + 1) * capacity], detail_y):
            screen.put(ix, y, label, "panelmuted", 12)
            screen.put(ix + 13, y, value, "panel", room - 13)
    elif bottom > 9:
        message = "В этом разделе пока нет записей" if session.items else "Ожидание записей"
        screen.put(ix, 8, message, "panelmuted", room)
    fy = height - 3
    if session.error:
        screen.put(pad, fy, "Ошибка · " + session.error, "red", end - pad)
    elif session.source == "demo":
        info = "Демо завершено" if session.closed else ("Пауза" if session.paused else "Воспроизведение")
        meter = max(4, min(22, width - 30))
        count = int(meter * min(1, session.elapsed / ((len(DEMO) - 1) * INTERVAL)))
        screen.put(pad, fy, "━" * count, "mint")
        screen.put(pad + count, fy, "─" * (meter - count), "dim")
        screen.put(pad + meter + 2, fy, f"{info}  {session.total}/{len(DEMO)}", "muted")
    else:
        waiting = session.source == "stream" and not session.closed
        prefix = ("◐◓◑◒"[tick % 4] + " ") if waiting and session.motion else ""
        info = "Чтение потока" if waiting else ("Поток закрыт" if session.source == "stream" else session.name)
        screen.put(pad, fy, f"{prefix}{info}  ·  записей {session.total}", "muted", end - pad)
    keys_line = "↑↓ выбор  Tab фильтр"
    if page_count > 1:
        keys_line += "  D поля"
    if session.source == "demo":
        if not session.closed:
            keys_line += "  Space " + ("пуск" if session.paused else "пауза")
        keys_line += "  R повтор"
    elif session.selected is not None:
        keys_line += "  End к новым"
    keys_line += "  T " + THEMES[session.theme].title
    if session.motion and color:
        keys_line += "  L луч"
    keys_line += "  Q выход"
    if len(keys_line) > end - pad:
        keys_line = "↑↓ выбор  Tab фильтр  " + ("D поля  " if page_count > 1 else "") + "T тема  Q выход"
        if len(keys_line) > end - pad:
            keys_line = "↑↓  Tab  " + ("D поля  " if page_count > 1 else "") + "T тема  Q выход"
    screen.put(pad, height - 1, keys_line, "muted", end - pad)
    return screen


def colors(enabled, theme=DEFAULT_THEME):
    """Map a theme's cell roles to terminal escape sequences.

    Disabling colour preserves the same role names so a layout can be painted without
    RGB output.
    """
    codes = {}
    for name, (fg, bg, bold) in theme_styles(theme).items():
        parts = ["0", "1" if bold else "22"]
        if enabled:
            for prefix, color in (("38", fg), ("48", bg)):
                r, g, b = bytes.fromhex(color[1:])
                parts.append(f"{prefix};2;{r};{g};{b}")
        elif name in ("tab", "rail", "brand") or name.endswith("chip"):
            parts.append("7")
        codes[name] = "\x1b[" + ";".join(parts) + "m"
    return codes


def paint(screen, old, palette):
    """Write the ANSI updates needed to display a frame on stdout.

    A size change or missing previous frame requires a full redraw. Otherwise skip
    unchanged rows and switch terminal style when a cell's role changes.
    """
    changed = []
    resized = old and (old.w != screen.w or old.h != screen.h)
    if resized:
        changed.append("\x1b[2J")
    for i, row in enumerate(screen.rows):
        if old and not resized and row == old.rows[i]:
            continue
        changed.append(f"\x1b[{i + 1};1H")
        style = None
        for ch, role in row:
            if role != style:
                changed.append(palette[role])
                style = role
            changed.append(ch)
        changed.append("\x1b[0m\x1b[K")
    if changed:
        sys.stdout.write("".join(changed))
        sys.stdout.flush()


def file_records(name):
    """Read a bounded UTF-8 report file containing one JSON object or a sequence of
    nonblank JSON lines.

    Enforce FILE_LIMIT before parsing and include the line number when a JSON Lines
    record is invalid.
    """
    with Path(name).open("rb") as stream:
        data = stream.read(FILE_LIMIT + 1)
    if len(data) > FILE_LIMIT:
        raise ValueError("файл больше 16 МиБ")
    body = data.decode("utf-8-sig")
    if not body.strip():
        raise ValueError("пустой файл")
    try:
        obj = json.loads(body)
    except json.JSONDecodeError:
        for line, item in enumerate(body.split("\n"), 1):
            if item.strip():
                try:
                    yield decode(json.loads(item))
                except (ValueError, RecursionError) as e:
                    raise ValueError(f"строка {line} · {e}") from None
        return
    yield decode(obj)


def stream_records(stream):
    """Yield one decoded record per nonblank line until end of a binary input stream.

    Enforce LINE_LIMIT for each read so a producer cannot grow an unbounded partial
    line. Include the input line number in parse errors.
    """
    line = 0
    while True:
        data = stream.readline(LINE_LIMIT + 1)
        if not data:
            return
        line += 1
        if len(data) > LINE_LIMIT:
            raise ValueError(f"строка {line} длиннее 1 МиБ")
        if data.strip():
            try:
                yield decode(json.loads(data.decode("utf-8-sig")))
            except (ValueError, RecursionError) as e:
                raise ValueError(f"строка {line} · {e}") from None


def post_stream(events):
    """Read standard input on a duplicated descriptor and send decoded records through
    the bounded UI queue.

    On input failure enqueue a display-safe diagnostic, then signal completion with None
    even if the stream ended in error.
    """
    try:
        # The reader owns a descriptor so early exit will not hold the interpreter's stdin lock.
        with os.fdopen(os.dup(sys.stdin.fileno()), "rb") as stream:
            for record in stream_records(stream):
                events.put(record)
    except (OSError, ValueError) as e:
        events.put(safe(e))
    finally:
        events.put(None)


ARROWS = {b"\x1b[A": "up", b"\x1b[B": "down", b"\x1b[C": "right", b"\x1b[D": "left",
          b"\x1b[F": "end", b"\x1b[4~": "end"}


def keys(buffer):
    """Consume complete terminal key sequences from a mutable byte buffer.

    Retain a partial arrow sequence for the next read and map supported shortcuts to the
    navigation names used by Session.
    """
    while buffer:
        if buffer[0] == 27:
            seq = next((s for s in ARROWS if buffer.startswith(s)), None)
            if seq:
                del buffer[:len(seq)]
                yield ARROWS[seq]
                continue
            if any(s.startswith(buffer) for s in ARROWS):
                return
        key = chr(buffer.pop(0)).lower()
        yield {"\t": "right", "j": "down", "k": "up"}.get(key, key)


@contextmanager
def terminal(key_file):
    """Temporarily use the alternate screen and cbreak input for the controlling
    terminal.

    Restore input attributes, cursor visibility, the previous screen and signal handlers
    on exit, including interruption during interactive rendering.
    """
    import termios
    import tty

    fd = key_file.fileno()
    attrs = termios.tcgetattr(fd)

    def stop(_sig, _frame):
        raise KeyboardInterrupt

    previous = {s: signal.getsignal(s) for s in (signal.SIGTERM, signal.SIGHUP)}
    try:
        for s in previous:
            signal.signal(s, stop)
        tty.setcbreak(fd)
        sys.stdout.write("\x1b[?1049h\x1b[?25l\x1b[2J")
        sys.stdout.flush()
        yield fd
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        sys.stdout.write("\x1b[0m\x1b[?25h\x1b[?1049l")
        sys.stdout.flush()
        for s, handler in previous.items():
            signal.signal(s, handler)


def interactive(session, key_file):
    """Run the terminal event loop using a separate descriptor for keyboard input.

    Drain stream events in bounded batches, advance elapsed time and repaint on user
    input or timer ticks. Quit or keyboard EOF returns a failure status when a source
    error was recorded.
    """
    events = queue.Queue(maxsize=64)
    if session.source == "stream":
        threading.Thread(target=post_stream, args=(events,), daemon=True).start()
    previous_time = time.monotonic()
    old = None
    colored = "NO_COLOR" not in os.environ
    current_theme = session.theme
    palette = colors(colored, current_theme)
    buffer = bytearray()
    with terminal(key_file) as fd:
        while True:
            for _ in range(64):
                try:
                    event = events.get_nowait()
                except queue.Empty:
                    break
                if event is None:
                    session.closed = True
                    if not session.total and not session.error:
                        session.error = "пустой поток"
                elif isinstance(event, str):
                    session.error = event
                else:
                    session.add(event)
            now = time.monotonic()
            session.advance(now - previous_time)
            previous_time = now
            columns, lines = shutil.get_terminal_size((88, 24))
            if session.theme != current_theme:
                current_theme = session.theme
                palette = colors(colored, current_theme)
                old = None
            screen = frame(session, min(180, max(1, columns - 1)), min(70, lines), int(now * 5), color=colored)
            paint(screen, old, palette)
            old = screen
            timeout = 0.40 if session.closed else 0.12
            if colored and session.lamp_elapsed < LAMP_DURATION:
                timeout = 0.05
            if select.select([fd], [], [], timeout)[0]:
                chunk = os.read(fd, 64)
                if not chunk:
                    return 2 if session.error else 0
                key_time = time.monotonic()
                session.advance(key_time - previous_time)
                previous_time = key_time
                buffer.extend(chunk)
                for key in keys(buffer):
                    if key == "q":
                        return 2 if session.error else 0
                    session.key(key)


def main():
    """Select demo, file or standard-input records from the command line.

    Use the controlling terminal for keys when available and stream plain text
    otherwise. Both views consume the same decoded records and the owned keyboard
    descriptor is closed on exit.
    """
    parser = argparse.ArgumentParser(description=f"{PRODUCT_NAME} · просмотр результатов в терминале")
    parser.add_argument("--input", metavar="ПУТЬ", help="файл JSON/JSONL или - для потока JSONL из stdin")
    parser.add_argument("--plain", action="store_true", help="вывести записи обычным текстом и завершиться")
    parser.add_argument("--no-motion", action="store_true", help="отключить анимацию и сразу показать всё демо")
    parser.add_argument("--theme", choices=tuple(THEMES), default=DEFAULT_THEME,
                        help="цветовая схема (по умолчанию forest, клавиша T меняет схему)")
    args = parser.parse_args()
    source = "demo" if args.input is None else ("stream" if args.input == "-" else "file")
    name = safe(Path(args.input).name) if source == "file" else ""
    session = Session(source, name, not args.no_motion, args.theme)
    key_file = None
    if os.name == "posix" and not args.plain and sys.stdout.isatty() and os.environ.get("TERM") != "dumb":
        try:
            key_file = open("/dev/tty", "rb", buffering=0)
        except OSError:
            pass
    try:
        if key_file:
            if source == "stream" and sys.stdin.isatty():
                raise ValueError("для --input - передайте JSONL через канал или используйте --plain для вставки")
            if source == "file":
                for record in file_records(args.input):
                    session.add(record)
                session.closed = True
            return interactive(session, key_file)
        if source == "demo":
            records = DEMO
        elif source == "file":
            records = file_records(args.input)
        else:
            records = stream_records(sys.stdin.buffer)
        print(PRODUCT_NAME + " · " + {"demo": "ДЕМО", "file": name, "stream": "ПОТОК"}[source], flush=True)
        total = 0
        for total, rec in enumerate(records, 1):
            print(f"\n#{total:02d}  {rec.group} / {rec.name} — {rec.result}")
            print("\n".join(f"  {k:<13}{v}" for k, v in rec.fields), flush=True)
        if not total:
            raise ValueError("нет записей")
        return 0
    finally:
        if key_file:
            key_file.close()


def run_cli():
    """Return the viewer's process status to any of its launch commands.

    Report input and operating-system errors on stderr under the localized name.
    A user interrupt returns 130 and a downstream pipe closure ends successfully.
    """
    try:
        return main()
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except (OSError, ValueError, RecursionError) as exc:
        print(PRODUCT_NAME + " · " + safe(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run_cli())
