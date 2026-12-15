"""Compare historical layout code in one controlled harness, without installing obsolete NVDA versions."""

import ast
import json
import subprocess
import sys
import types
from verify_braille import (
    BASE,
    RELEASE,
    FRUIT,
    FILES,
    EN,
    WORDS,
    ROOT,
    checks,
    braille,
    brailleTables,
)
from braille.regions.base import Region
from braille.display import DisplayDimensions

POINTS = [
    "37b404644986755cf46300f5c8cb3f74de80cbf9",  # parent of #17011
    "cee553df47ead4532d08a005739465afb23fa292",
    "4084c04211299e71057a76b9653e62c815ec791d",  # parent of #20146
    "c84a8cd556d60b9a685bacfde075eefcf79605d3",
    "f62c980589d1ac30babf68ad48177e9ad29a2e84",  # 2026.2
    "7eb1738dd1556775145453fdd8b6b7ca6b397693",  # 2026.3
    RELEASE,
    BASE,
]


def historical_class(point):
    path = "source/braille.py" if point in POINTS[:5] else "source/braille/buffers.py"
    source = subprocess.check_output(["git", "show", f"{point}:{path}"], cwd=ROOT)
    tree = ast.parse(source, filename=path)
    # Execute just the original class and its local helper definitions. Keep other dependencies fixed.
    tree.body = [
        node
        for node in tree.body
        if getattr(node, "name", "") in {"BrailleBuffer", "_WindowRowPositions", "rindex"}
    ]
    ref = "braille._compare_" + point[:8]
    mod = types.ModuleType(ref)
    mod.__dict__.update(vars(braille.buffers))
    mod.__name__ = ref
    sys.modules[ref] = mod
    from config.featureFlag import FeatureFlag
    from config.featureFlagEnums import BrailleTextWrapFlag as Flags

    mod.config = types.SimpleNamespace(
        conf={
            "braille": {
                "wordWrap": True,
                "textWrap": FeatureFlag(Flags.AT_WORD_BOUNDARIES, Flags.AT_WORD_BOUNDARIES),
                "focusContextPresentation": "changedContext",
            }
        }
    )
    exec(compile(tree, path, "exec"), mod.__dict__)
    return mod.BrailleBuffer


def navigate(cls, rows, width, text):
    dims = DisplayDimensions(rows, width)
    handler = types.SimpleNamespace(displayDimensions=dims, displaySize=dims.displaySize)
    reg = Region()
    reg.rawText = text + " "
    reg.update()
    assert reg.brailleToRawPos == list(range(len(reg.rawText)))
    b = cls(handler)
    b.regions = [reg]
    b.brailleCells = list(reg.brailleCells)
    b.windowStartPos = 0
    forward = [[b.windowStartPos, b.windowEndPos]]
    back = []
    skipped = []
    while b.windowEndPos < len(b.brailleCells):
        old = b.windowStartPos
        assert b._nextWindow() and b.windowStartPos > old
        forward.append([b.windowStartPos, b.windowEndPos])
    while b.windowStartPos:
        old = b.windowStartPos
        assert b._previousWindow() and b.windowStartPos < old
        back.append([b.windowStartPos, b.windowEndPos])
        if b.windowEndPos < old:
            skipped.append(text[b.windowEndPos : old])
    return {"forward": forward, "back": back, "skipped": skipped}


def run():
    braille.handler.table = brailleTables.getTable(EN)
    checks._setTextWrap(WORDS)
    results = {}
    for pt in POINTS:
        cls = historical_class(pt)
        one = navigate(cls, 1, 40, FILES[40])
        eight = navigate(cls, 8, 20, FRUIT)
        print(pt[:8], one["skipped"], eight["skipped"], flush=True)
        results[pt] = {"one": one, "eight": eight}
    for i, pt in enumerate(POINTS):
        assert results[pt]["one"]["skipped"] == (["1"] if i in (3, 5, 6, 7) else [])
        assert results[pt]["eight"]["skipped"] == (
            [" ".join(FRUIT.split()[10:16]) + " "] if i else []
        )
    return results


if __name__ == "__main__":
    out = run()
    if len(sys.argv) > 1:
        (ROOT / sys.argv[1]).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
