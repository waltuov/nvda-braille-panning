"""Exercise repeated in-cycle edits, changing region visibility and non-1:1 offset maps."""

from types import SimpleNamespace
import random, json, sys
from verify_braille import After, Before, ROOT, WORDS, checks, baseObject
from braille.regions.base import Region
from braille.display import DisplayDimensions


def pair(text, cells, forward, reverse):
    r = Region()
    r.rawText = text
    r.brailleCells = cells
    r.rawToBraillePos = forward
    r.brailleToRawPos = reverse
    return r


def fragment(rng):
    # Groups exercise ordinary letters, contractions and multi-cell representations.
    text, cells, forward, reverse = "", [], [], []
    for _ in range(rng.randint(1, 8)):
        s, c = rng.choice([("a", [1]), ("b", [3]), (" ", [0]), ("the", [46]), ("A", [32, 1])])
        forward.extend([len(cells)] * len(s))
        reverse.extend([len(text)] * len(c))
        text += s
        cells.extend(c)
    return pair(text, cells, forward, reverse)


def run():
    rng = random.Random(57031)
    checks._setTextWrap(WORDS)
    handler = SimpleNamespace(displayDimensions=DisplayDimensions(1, 20), displaySize=20)
    old, new = Before(handler), After(handler)
    regions = [fragment(rng)]
    checksRun = clears = cycles = 0
    for i in range(5000):
        if i % 13 == 0:
            baseObject.AutoPropertyObject.invalidateCaches()
            cycles += 1
        if i % 31 == 0:
            for buf in (old, new):
                buf.clear()
                assert buf.brailleToRawPos == buf.rawToBraillePos == []
            clears += 1
            regions = [fragment(rng)]
        if len(regions) < 6 and rng.random() < 0.3:
            regions.append(fragment(rng))
        if len(regions) > 1 and rng.random() < 0.25:
            regions.pop(0)
        edit = rng.randrange(len(regions))
        regions[edit] = fragment(rng)
        regions[-1].hidePreviousRegions = rng.random() < 0.4
        for buf in (old, new):
            buf.regions = list(regions)
            buf.update()
        for attr in ("rawToBraillePos", "brailleToRawPos", "windowRawText", "windowBrailleCells"):
            value = getattr(old, attr)
            assert value == getattr(new, attr), (i, attr)
            assert value == getattr(new, attr), (i, attr, "second read")
            checksRun += 1
    return dict(seed=57031, updates=5000, clears=clears, coreCycles=cycles, propertyPairs=checksRun)


if __name__ == "__main__":
    result = run()
    print(result)
    if len(sys.argv) > 1:
        (ROOT / sys.argv[1]).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
