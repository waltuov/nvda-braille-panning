"""Differential checks for NVDA's backwards braille navigation. Run as described in README."""

import json
import random
from collections import Counter
from types import SimpleNamespace
import sys

from verify_braille import (
    After,
    Before,
    Mode,
    ROOT,
    WORDS,
    checks,
    braille,
    brailleTables,
    EN,
)
from braille.regions.base import Region
from braille.display import DisplayDimensions

WORDS_LIST = (
    "and a the part of walk strawberry blackberry clementine watermelon "
    "cantaloupe bananas road possible sometimes extraordinary glasses computer "
    "accessibility registration groundbreaking connections architecture "
    "yesterday communication internationalization abbreviation "
    "counterproductive disproportionate useful information testing"
).split()


def view(buf):
    return [(row.start, row.end, row.showContinuationMark) for row in buf._windowRowBufferOffsets]


def check_case(text, cols, rows, entry, counts):
    # Synthetic 1:1 letter cells isolate row layout. NVDA itself chooses breaks and hyphenation.
    dims = DisplayDimensions(numRows=rows, numCols=cols)
    handler = SimpleNamespace(displayDimensions=dims, displaySize=dims.displaySize)
    reg = Region()
    reg.rawText = text
    reg.brailleCells = [int(c != " ") for c in text]
    reg.brailleToRawPos = reg.rawToBraillePos = list(range(len(text)))
    old, new = Before(handler), After(handler)
    for buf in (old, new):
        buf.regions = [reg]
        buf.update()
        assert buf.cursorPos is None
    if entry is None:
        while new.windowEndPos < len(text):
            start = new.windowStartPos
            assert new._nextWindow() and new.windowStartPos > start
            assert old._nextWindow() and view(old) == view(new)
        entry = new.windowStartPos
    new.windowStartPos = entry
    counts["buffers"] += 1
    while new.windowStartPos > 0:
        prev = new.windowStartPos
        # Compare from the exact same start, even after a gap was fixed on a prior step.
        old.windowStartPos = prev
        old._previousWindow()
        assert new._previousWindow(), (text, rows, cols, prev, view(new))
        assert new.windowStartPos < prev <= new.windowEndPos, (text, rows, cols, prev, view(new))
        counts["backwardPans"] += 1
        if old.windowEndPos < prev:
            counts["originalGaps"] += 1
            if prev < new.windowEndPos:
                counts["correctedWithOverlap"] += 1
                exact = False
                allowed = False
                for pos in range(max(0, prev - rows * cols), prev):
                    old.windowStartPos = pos
                    if old.windowEndPos != prev:
                        continue
                    exact = True
                    if pos == 0 or text[pos - 1] == " " or text[pos] == " ":
                        allowed = True
                if allowed:
                    counts["exactFromSeparator"] += 1
                elif exact:
                    counts["exactOnlyInsideWord"] += 1
                else:
                    counts["noExactWindow"] += 1
        else:
            assert view(old) == view(new), (text, rows, cols, prev, view(old), view(new))
            counts["unchangedValidPans"] += 1
        for offset in {new.windowStartPos, prev - 1}:
            assert new.windowPosToBufferPos(new.bufferPosToWindowPos(offset)) == offset
            counts["routeChecks"] += 1
        for a, b in zip(new._windowRowBufferOffsets, new._windowRowBufferOffsets[1:]):
            assert a.end == b.start
    assert not new._previousWindow()


def run(n):
    stats = {}
    braille.handler.table = brailleTables.getTable(EN)
    for mode in (WORDS, Mode.MARK_WORD_CUTS, Mode.AT_WORD_OR_SYLLABLE_BOUNDARIES, Mode.NONE):
        counts = Counter()
        rng = random.Random(3409)
        checks._setTextWrap(mode)
        for k in range(n):
            rows = rng.choice((1, 2, 3, 4, 8))
            cols = rng.choice((2, 3, 5, 8, 14, 20, 24, 32, 40, 80))
            length = rng.randint(rows * cols, rows * cols * 3 + 30)
            if k % 5 == 0:
                text = "a" * length
            elif k % 5 == 1:
                text = "".join(rng.choices("abcde ", k=length))
            else:
                text = " ".join(rng.choices(WORDS_LIST, k=length // 3 + 8))[:length]
            text += " "
            entry = None if k % 2 else rng.randrange(len(text))
            check_case(text, cols, rows, entry, counts)
        stats[mode.name] = dict(counts)
        print(mode.name, dict(counts), flush=True)
    totals = sum([Counter(item) for item in stats.values()], Counter())
    assert totals["originalGaps"] + totals["unchangedValidPans"] == totals["backwardPans"]
    print("Total", dict(totals))
    return {"seed": 3409, "perMode": n, "totals": dict(totals), "modes": stats}


if __name__ == "__main__":
    result = run(int(sys.argv[1]) if len(sys.argv) > 1 else 2500)
    if len(sys.argv) > 2:
        (ROOT / sys.argv[2]).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
