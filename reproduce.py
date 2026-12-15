"""Run from a built NVDA checkout. Uses no physical braille device or external apps."""

from pathlib import Path
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path.cwd()))
import tests.unit  # noqa: F401  # NVDA test setup. This disables add-ons and selects noBraille.
import braille
import brailleTables
import config
from braille.buffers import BrailleBuffer
from braille.display import DisplayDimensions
from braille.regions.textInfo import TextInfoRegion
from config.featureFlag import FeatureFlag
from config.featureFlagEnums import BrailleTextWrapFlag as Wrap
from tests.unit.textProvider import BasicTextProvider

braille.handler.table = brailleTables.getTable("en-us-comp8-ext.utb")
config.conf["braille"]["textWrap"] = FeatureFlag(Wrap.AT_WORD_BOUNDARIES, Wrap.AT_WORD_BOUNDARIES)
config.conf["braille"]["expandAtCursor"] = True


def check(rows, cols, text):
    dims = DisplayDimensions(numRows=rows, numCols=cols)
    handler = SimpleNamespace(displayDimensions=dims, displaySize=dims.displaySize, buffer=None)
    window = BrailleBuffer(handler)
    region = TextInfoRegion(BasicTextProvider(text=text, selection=(0, 0)))
    region.update()
    assert region.brailleToRawPos == list(range(len(text) + 1))
    window.regions = [region]
    window.update()
    window.scrollForward()
    middle = window.windowBrailleCells.copy()
    window.scrollForward()
    edge = window.windowStartPos
    window.scrollBack()
    lo, hi = window.windowStartPos, window.windowEndPos
    print(f"{rows} x {cols}   previous start {edge}   after Back [{lo}, {hi})")
    print("Omitted text", repr(text[hi:edge]))
    print("Returned to identical cells", window.windowBrailleCells == middle)
    if rows == 1:
        print(
            "Last two cells going forward",
            middle[-2:],
            "and going back",
            window.windowBrailleCells[-2:],
        )
    return hi >= edge and middle == window.windowBrailleCells


results = [
    check(
        1, 40, "international-accessibility-conference-registration-instructions-for-guests-v12.pdf"
    ),
    check(1, 20, "annual-accessibility-review-summary-v12.pdf"),
    check(
        8,
        20,
        "strawberry blackberry watermelon grapefruit cloudberry applesauce breadfruit gooseberry "
        "cantaloupe elderberry loganberry honeycrisp tangerines clementine mangosteen jackfruits nectarines",
    ),
]
if not all(results):
    raise SystemExit("Reproduced skipped cells or a different return window in the examples.")
print("All three examples returned to the original page.")
