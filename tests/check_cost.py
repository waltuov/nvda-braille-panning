"""Measure window-end recalculation on simulated displays. Reports milliseconds per call."""

from verify_braille import After, Before, EN, WORDS, Mode, checks, braille, brailleTables, ROOT
from braille.regions.base import Region
import time, statistics, types, json, sys
from braille.display import DisplayDimensions


def measure(cls, mode, n, prefix, count=11):
    braille.handler.table = brailleTables.getTable(EN)
    dims = DisplayDimensions(8, 20)
    handler = types.SimpleNamespace(displayDimensions=dims, displaySize=dims.displaySize)
    checks._setTextWrap(mode)

    def region(text):
        r = Region()
        r.rawText = text
        r.rawToBraillePos = r.brailleToRawPos = list(range(len(text)))
        r.brailleCells = [int(c != " ") for c in text]
        return r

    b = cls(handler)
    b.regions = [region("strawberry " * n)]
    if prefix:
        b.regions.insert(0, region("strawberry "))
    b.update()
    assert b._nextWindow()
    target = b.windowEndPos
    wraps = 0
    original = b._calculateWindowRowBufferOffsets

    def track(pos):
        nonlocal wraps
        wraps += 1
        return original(pos)

    b._calculateWindowRowBufferOffsets = track
    timings = []
    for i in range(count + 2):
        wraps = 0
        b.invalidateCache()  # Start a new pump cycle before each measurement.
        start = time.perf_counter_ns()
        b.windowEndPos = target
        elapsed = time.perf_counter_ns() - start
        if i >= 2:
            timings.append(elapsed / 1e6)
    return {
        "medianMs": round(statistics.median(timings), 5),
        "layouts": wraps,
        "start": b.windowStartPos,
        "end": b.windowEndPos,
        "target": target,
        "samplesMs": [round(v, 5) for v in timings],
    }


def main():
    out = []
    for mode in (Mode.AT_WORD_OR_SYLLABLE_BOUNDARIES, WORDS):
        for prefix in (False, True):
            for n in (100, 1000):
                result = {"wrap": mode.name, "prefix": prefix, "textCells": 11 * n}
                for key, cls in (("upstream", Before), ("patched", After)):
                    result[key] = measure(cls, mode, n, prefix)
                assert result["patched"]["end"] >= result["patched"]["target"]
                print(
                    mode.name,
                    prefix,
                    n,
                    result["upstream"]["medianMs"],
                    result["patched"]["medianMs"],
                )
                out.append(result)
    if len(sys.argv) > 1:
        file = ROOT / sys.argv[1]
        file.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
