"""Verify NVDA braille scrolling using the Windows unit-test harness, without a display.

Run from the root of a built NVDA checkout. See the accompanying README.
"""

from pathlib import Path
import json
import subprocess
import sys
import types

BASE = "614945e916857719fdfc1c32c673261bc3294515"
ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
if not __debug__:
    raise RuntimeError("Run without -O so that verification assertions are active.")

import tests.unit  # noqa: F401  # Bootstraps NVDA and changes directory to source.
from tests.unit.textProvider import BasicTextProvider
from tests.unit.test_braille import test_calculateWindowRowBufferOffsets as checks
import baseObject
import braille
import braille.buffers
import braille.display
import braille.extensions
import brailleTables
import config
from braille.regions.textInfo import TextInfoRegion
from config.featureFlagEnums import BrailleTextWrapFlag as Mode

EN = "en-us-comp8-ext.utb"
FR = "fr-bfu-comp8.utb"
UEB = "en-ueb-g2.ctb"
DE = "de-de-comp8.ctb"
WORDS = Mode.AT_WORD_BOUNDARIES
FRUIT = (
    "strawberry blackberry watermelon grapefruit cloudberry applesauce breadfruit gooseberry "
    "cantaloupe elderberry loganberry honeycrisp tangerines clementine mangosteen jackfruits nectarines"
)
assert [len(w) for w in FRUIT.split()] == [10] * 17


def original_class():
    """Load the entire original BrailleBuffer from the pinned upstream commit, in memory."""
    src = subprocess.check_output(["git", "show", f"{BASE}:source/braille/buffers.py"], cwd=ROOT)
    module = types.ModuleType("braille._before")
    module.__package__ = "braille"
    sys.modules[module.__name__] = module
    exec(compile(src, "braille/_before.py", "exec"), module.__dict__)
    return module.BrailleBuffer


RELEASE = "4bdd1e4cacb85f9c9d04bcfd465341abaa53cd42"
HEAD = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
Before = braille.buffers.BrailleBuffer if HEAD == RELEASE else original_class()
After = braille.buffers.BrailleBuffer


def type_text(text):
    return [(text[:i], i) for i in range(len(text) + 1)]


def replay(cls, events, width=20, rows=1, table=EN, expand=False, wrap=WORDS, show=True):
    """Drive the NVDA caret and pan handlers, capture the same event as Braille Viewer."""
    writes = []

    def dimensions(dimensions):
        return braille.display.DisplayDimensions(numRows=rows, numCols=width)

    def capture(cells, rawText, currentCellCount):
        writes.append((list(cells), rawText, currentCellCount))

    checks._setTextWrap(wrap)
    config.conf["braille"]["expandAtCursor"] = expand
    config.conf["braille"]["showCursor"] = show
    handler = braille.handler
    handler.table = brailleTables.getTable(table)
    handler.mainBuffer = handler.buffer = buf = cls(handler)
    frames = []
    obj = BasicTextProvider()
    braille.extensions.filter_displayDimensions.register(dimensions)
    braille.extensions.pre_writeCells.register(capture)
    try:
        baseObject.AutoPropertyObject.invalidateCaches()
        assert handler.enabled and handler.displaySize == width * rows
        handler.setTether("focus")
        region = TextInfoRegion(obj)
        region.update()
        buf.regions = [region]
        buf.update()
        for event in events:
            writes.clear()
            baseObject.AutoPropertyObject.invalidateCaches()
            if event == "forward":
                handler.scrollForward()
            elif event == "back":
                handler.scrollBack()
            else:
                text, pos = event
                obj.basicText = text
                obj.selectionOffsets = (pos, pos)
                handler.handleCaretMove(obj)
                handler._handlePendingUpdate()
            assert writes and region.rawText == text + " ", (event, region.rawText, len(writes))
            assert region.cursorPos == pos, (region.cursorPos, pos)
            cells, raw, count = writes[-1]
            assert len(cells) == count == width * rows
            cursor = buf.cursorWindowPos
            if cursor is not None:
                assert buf.windowPosToBufferPos(cursor) == buf.cursorPos
                assert buf.getTextInfoForWindowPos(cursor).offsets[0] == pos
            positions = [[row.start, row.end] for row in buf._windowRowBufferOffsets]
            for a, b in positions:
                for index in range(a, b):
                    local = buf.bufferPosToWindowPos(index)
                    assert buf.windowPosToBufferPos(local) == index
                    assert handler._cells[local] == region.brailleCells[index]
            assert all(x == y for i, (x, y) in enumerate(zip(cells, handler._cells)) if i != cursor)
            # Preserve the rawText label separately. It can include the first character after a row.
            offsets = region.brailleToRawPos
            labels = []
            for a, b in positions:
                first = offsets[a] if a < len(offsets) else len(text)
                limit = offsets[b] if b < len(offsets) else len(text)
                labels.append(text[first:limit])
            frames.append(
                {
                    "event": event if isinstance(event, str) else "caret",
                    "text": text,
                    "position": pos,
                    "start": buf.windowStartPos,
                    "end": buf.windowEndPos,
                    "cursor": cursor,
                    "bufferCursor": buf.cursorPos,
                    "raw": raw,
                    "cells": cells,
                    "content": list(handler._cells),
                    "rows": positions,
                    "labels": labels,
                    "map": list(offsets),
                    "marks": [r.showContinuationMark for r in buf._windowRowBufferOffsets],
                }
            )
        return frames
    finally:
        braille.extensions.pre_writeCells.unregister(capture)
        braille.extensions.filter_displayDimensions.unregister(dimensions)


FILES = {
    20: "annual-accessibility-review-summary-v12.pdf",
    40: "international-accessibility-conference-registration-instructions-for-guests-v12.pdf",
}


def collect(cls, fixed):
    traces = {}
    controls = {}

    def record(name, events, width=20, rows=1, table=EN, expand=True, show=True):
        frames = replay(cls, events, width, rows, table, expand, show=show)
        traces[name] = dict(
            width=width, rows=rows, table=table, expand=expand, show=show, frames=frames
        )
        return frames

    def pan_case(name, text, cols, rows, expected_skip):
        events = [(text, len(text)), (text, 0), "forward", "forward", "back", "back"]
        frames = record(name, events, cols, rows)
        prior, last, back, first = frames[2:]
        assert all(f["map"] == list(range(len(text) + 1)) for f in frames)
        assert first["start"] == 0
        actual = text[back["end"] : last["start"]]
        assert actual == ("" if fixed else expected_skip), (name, actual)
        if fixed:
            assert back["start"] == prior["start"]
            assert back["end"] == last["start"]
            assert back["cells"] == prior["cells"]
        if rows == 1:
            assert back["cells"][-1] == 192 and back["marks"] == [True]
            assert back["cells"][-2] == (2 if fixed else 39)
            assert last["labels"] == ["2.pdf"]
            assert back["labels"][0].endswith("v1" if fixed else "v")
            assert back["raw"].endswith("v12" if fixed else "v1")
        if rows == 8:
            assert (back["start"], back["end"]) == ((88, 176) if fixed else (22, 110))
        # Move the caret to the final page, then one cell left across its boundary.
        edge = last["start"]
        move = replay(cls, [(text, edge), (text, edge - 1)], cols, rows, expand=True)
        assert move[0]["cursor"] == 0
        assert (move[1]["cursor"] is not None) == fixed, (name, move[1])
        controls[name] = {"skipped": actual, "cursorAfterLeft": move[1]["cursor"]}
        print(
            f"{name}: [{back['start']},{back['end']}) before {edge}. "
            f"Missing {actual!r}. Cursor after Left {move[1]['cursor']!r}."
        )

    for cols, name in FILES.items():
        pan_case(f"file{cols}", name, cols, 1, "1")
    pan_case("list8", FRUIT, 20, 8, " ".join(FRUIT.split()[10:16]) + " ")
    pan_case("list2", " ".join(FRUIT.split()[:5]), 20, 2, "grapefruit ")

    french = "un petit chemin tranquille"
    english = "little paths of tranquility"
    typing = [
        ("fr20", french, 20, FR, 20, True),
        ("en20", english, 20, EN, 20, True),
        ("fr40", "dans ce petit bois, " + french, 40, FR, 40, True),
        ("de20", "sehr viele gute freunde", 20, DE, 20, True),
        ("ueb20", english, 20, UEB, 26, False),
    ]
    for name, phrase, width, table, edge, expand in typing:
        fs = record(name, type_text(phrase), width, 1, table, expand)
        assert all(f["cursor"] is not None for f in fs)
        f, g = fs[edge : edge + 2]
        assert f["bufferCursor"] == width
        assert f["cells"][f["cursor"]] == 192
        word = f["text"].split()[-1]
        if fixed:
            assert f["labels"] == [word]
            assert g["labels"] == [g["text"].split()[-1]]
            assert f["cursor"] > 0
        else:
            assert f["cursor"] == 0 and not any(f["content"])
        if name.startswith(("en", "fr")):
            assert word == "tran"
            assert f["cells"][:5] == ([30, 23, 1, 29, 192] if fixed else [192, 0, 0, 0, 0])
            assert g["cells"][:6] == ([30, 23, 1, 29, 31, 192] if fixed else [31, 192, 0, 0, 0, 0])
        traces[name]["edge"] = edge
        print(name, f["labels"], "then", g["labels"])

    # Check that normal reading still uses every available cell (#18016 and PR #18219).
    example = (
        "There is something I really need to say, but I cannot bring myself to say it. I never can."
    )
    field = replay(cls, [(example, 0)], 40, table=UEB)[0]
    assert field["end"] == 40 and field["cells"][-2:] == [56, 9]
    controls["issue18016"] = field
    send = "end " * 9 + "send"
    for index, (text, pos) in enumerate(
        [(send, 0), (send, 39), (send + " now", 0), (send + " now", 40)]
    ):
        f = replay(cls, [(text, pos)], 40)[0]
        if pos < 40:
            assert f["start"] == 0 and f["end"] == 40
        else:
            assert f["start"] == 40
        controls[f"regularSpace{index}"] = f

    # Typing followed by a leftward walk exercises the interaction between the two patches.
    for name, text, rows in (
        ("shortRows", "we enjoy taking walks on narrow delightful riverbanks sometimes", 2),
        ("longWord", "consider a new example abcdefghijklmnopqrstuvwx today", 1),
    ):
        events = type_text(text) + [(text, i) for i in reversed(range(len(text)))]
        fs = replay(cls, events, 20, rows, expand=True)
        invisible = [i for i, f in enumerate(fs) if f["cursor"] is None]
        if fixed:
            assert not invisible
        controls[name] = {"text": text, "rows": rows, "steps": len(fs), "noCursor": invisible}
    fs = replay(
        cls,
        type_text(french) + [(french[:i], i) for i in reversed(range(len(french)))],
        20,
        1,
        FR,
        True,
        show=False,
    )
    assert all(f["cursor"] is not None and f["cells"] == f["content"] for f in fs)
    controls["hiddenCursor"] = {"steps": len(fs), "atEdge": fs[20]["labels"]}

    return {"traces": traces, "checks": controls}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--unpatched", action="store_true", help="Test the original source on disk only."
    )
    parser.add_argument("--save", type=Path, help="Record the output as JSON.")
    args = parser.parse_args()
    if args.unpatched:
        if HEAD not in (RELEASE, BASE):
            raise SystemExit("Use the release or development commit documented in README.md.")
        if subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", "source/braille"], cwd=ROOT
        ).returncode:
            raise SystemExit("Unpatched mode requires the original braille sources.")
        result = {"commit": HEAD, "before": collect(After, False)}
    else:
        if HEAD != BASE:
            raise SystemExit("Apply the patches to the development commit documented in README.md.")
        print("Upstream")
        before = collect(Before, False)
        print("Patched")
        after = collect(After, True)
        for key in ["issue18016"] + [f"regularSpace{i}" for i in range(4)]:
            assert before["checks"][key] == after["checks"][key]
        result = {"commit": HEAD, "before": before, "after": after}
    if args.save:
        (ROOT / args.save).write_text(
            json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
    print("All assertions passed.")
