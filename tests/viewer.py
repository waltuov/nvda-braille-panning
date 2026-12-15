"""Read the two actual Braille Viewer text controls in NVDA's Windows test environment.

Run from the root of a built NVDA checkout. The optional --dist test loads only
hash-checked components from the official 2026.3.2 release, without installing it.
The hidden edit control contains only the synthetic filename below.
"""

import argparse
import ctypes
from ctypes import wintypes
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zipimport

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
if not __debug__:
    raise SystemExit("Run without -O so assertions are active.")

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--dist", type=Path, help="Extracted NVDA 2026.3.2 app folder")
parser.add_argument("--save", type=Path, help="Save a JSON record to this file")
parser.add_argument("--fixed", action="store_true", help="Expect the corrected page")
args = parser.parse_args()
out_path = args.save.resolve() if args.save else None
DIST = args.dist.resolve() if args.dist else None
TEST = "international-accessibility-conference-registration-instructions-for-guests-v12.pdf"
ARTIFACTS = {
    "library.zip": "c54fa62aa05284a9687ce6f96413f1e0aa1f7e15a3049dfc4deb55ebad3ba6cf",
    "liblouis.dll": "45ff2a7c2885c30445905b01e140bb18adb179268d53bb7187e2e6b49064ce09",
}
MODULES = {"braille", "brailleViewer", "brailleTables", "louis", "louisHelper", "globalCommands"}


class ReleaseModules:
    """Load selected modules from the release. All others use the matching source test runtime."""

    @staticmethod
    def find_spec(fullname, path=None, target=None):
        if fullname.partition(".")[0] in MODULES or fullname == "NVDAObjects.window.edit":
            folder = ARCHIVE.joinpath(*fullname.split(".")[:-1])
            return zipimport.zipimporter(str(folder)).find_spec(fullname)
        return None


if DIST:
    assert not args.fixed
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() == (
        "4bdd1e4cacb85f9c9d04bcfd465341abaa53cd42"
    )
    for name, digest in ARTIFACTS.items():
        if hashlib.sha256((DIST / name).read_bytes()).hexdigest() != digest:
            raise SystemExit(f"Unexpected 2026.3.2 release artifact: {name}")
    ARCHIVE = DIST / "library.zip"
    sys.meta_path.insert(0, ReleaseModules)
    shipped = ctypes.WinDLL(str(DIST / "liblouis.dll"))

import tests.unit  # noqa: F401  # Starts the noBraille unit environment, add-ons disabled.
import win32api
import win32con
import win32gui
import wx
import baseObject
import braille
import braille.extensions
import brailleTables
import config
import controlTypes
import louis
import textInfos
import watchdog
from brailleViewer.brailleViewerGui import BrailleViewerFrame
from config.featureFlag import FeatureFlag
from config.featureFlagEnums import BrailleTextWrapFlag as Wrap
from globalCommands import commands
from NVDAObjects.window.edit import Edit

if DIST:
    for module in (
        *MODULES,
        "braille.buffers",
        "braille.brailleHandler",
        "braille.regions.textInfo",
        "NVDAObjects.window.edit",
        "brailleViewer.brailleViewerGui",
    ):
        assert Path(sys.modules[module].__file__).is_relative_to(ARCHIVE), module
    assert Path(win32api.GetModuleFileName(louis.liblouis._handle)).samefile(DIST / "liblouis.dll")
    for f in (DIST / "louis" / "tables").iterdir():
        if f.is_file() and f.suffix not in (".txt", ".md"):
            assert f.read_bytes() == (Path(brailleTables.TABLES_DIR) / f.name).read_bytes(), f.name
    print("Release modules, Liblouis and tables verified.")
else:
    for module in ("braille.buffers", "braille.brailleHandler", "NVDAObjects.window.edit"):
        assert Path(sys.modules[module].__file__).resolve().is_relative_to(ROOT / "source"), module


class HiddenViewer(BrailleViewerFrame):
    def ShowWithoutActivating(self):
        # Keep the actual controls invisible. Flush their pending values synchronously below.
        pass


send = ctypes.WinDLL("user32").SendMessageW
send.restype = ctypes.c_ssize_t
send.argtypes = (wintypes.HWND, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p)


def check(viewer, mode):
    style = (
        win32con.WS_POPUP
        | win32con.ES_MULTILINE
        | win32con.ES_AUTOHSCROLL
        | win32con.ES_AUTOVSCROLL
        | win32con.WS_HSCROLL
    )
    hwnd = win32gui.CreateWindowEx(0, "EDIT", "", style, 0, 0, 1024, 60, 0, 0, 0, None)
    assert hwnd and not win32gui.IsWindowVisible(hwnd)
    previous = watchdog.cancellableSendMessage

    def send_to_test_control(h, msg, wp, lp):
        # The unit bootstrap omits the cancellable message service. Use native
        # synchronous messages to this process's test control only.
        if h != hwnd:
            raise RuntimeError("Unexpected target window")
        return send(hwnd, msg, wp, lp)

    watchdog.cancellableSendMessage = send_to_test_control
    try:
        win32gui.SetWindowText(hwnd, TEST)
        win32gui.SendMessage(hwnd, win32con.EM_SETSEL, 0, 0)
        obj = Edit(chooseBestAPI=False, windowHandle=hwnd)
        assert obj.windowText == TEST and controlTypes.State.MULTILINE in obj.states
        line = obj.makeTextInfo(textInfos.POSITION_CARET)
        line.expand(textInfos.UNIT_LINE)
        assert line.text == TEST and obj.windowTextLineCount == 1
        handler = braille.handler
        handler.table = brailleTables.getTable("en-us-comp8-ext.utb")
        config.conf["braille"]["textWrap"] = FeatureFlag(mode, Wrap.AT_WORD_BOUNDARIES)
        handler.setTether("focus")
        baseObject.AutoPropertyObject.invalidateCaches()
        handler.handleGainFocus(obj)
        buf = handler.buffer
        offset = buf.cursorPos
        assert buf.rawText.endswith(TEST + " ")
        for pos in (len(TEST), 0):
            win32gui.SendMessage(hwnd, win32con.EM_SETSEL, pos, pos)
            baseObject.AutoPropertyObject.invalidateCaches()
            handler.handleCaretMove(obj)
            handler._handlePendingUpdate()
            assert buf.cursorPos == offset + pos
        assert buf.windowStartPos == offset

        frames = []
        for action in ("home", "forward", "forward", "back", "back"):
            baseObject.AutoPropertyObject.invalidateCaches()
            if action == "forward":
                commands.script_braille_scrollForward(None)
            elif action == "back":
                commands.script_braille_scrollBack(None)
            viewer._updateGui()
            assert not viewer.IsShown()
            dots = viewer._brailleOutput.GetValue()
            label = viewer._rawTextOutput.GetValue()
            # Braille Viewer appends two extra blank cells for visual spacing.
            assert len(dots) == 42 and dots[-2:] == "\u2800" * 2
            cells = [ord(ch) - 0x2800 for ch in dots[:40]]
            assert all(0 <= n < 256 for n in cells)
            span = [buf.windowStartPos - offset, buf.windowEndPos - offset]
            print(action, span, cells[-2:], repr(label.rstrip()))
            frames.append(dict(action=action, span=span, cells=cells, preview=label.rstrip()))
        return frames
    finally:
        watchdog.cancellableSendMessage = previous
        win32gui.DestroyWindow(hwnd)


def main():
    app = wx.App(False)
    quiet = wx.LogNull()
    viewer = HiddenViewer(40, lambda: None)
    braille.extensions.pre_writeCells.register(viewer.updateBrailleDisplayed)
    try:
        result = {mode.name: check(viewer, mode) for mode in (Wrap.AT_WORD_BOUNDARIES, Wrap.NONE)}
    finally:
        braille.extensions.pre_writeCells.unregister(viewer.updateBrailleDisplayed)
        viewer.Destroy()
        app.ProcessPendingEvents()
        app.Destroy()
        del quiet

    wrapped, off = result["AT_WORD_BOUNDARIES"], result["NONE"]
    assert off[1]["cells"] == off[3]["cells"]
    assert wrapped[1]["cells"][-2:] == [2, 192]
    assert wrapped[2]["span"][0] == 78
    assert wrapped[2]["preview"] == "2.pdf"
    if args.fixed:
        assert wrapped[3]["span"] == [39, 78] and wrapped[3]["cells"] == wrapped[1]["cells"]
    else:
        assert wrapped[3]["span"] == [38, 77] and wrapped[3]["cells"][-2:] == [39, 192]
        assert wrapped[3]["preview"].endswith("v1")
        assert TEST[wrapped[3]["span"][1] : wrapped[2]["span"][0]] == "1"
    if out_path:
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Verified the corrected page." if args.fixed else "Verified the omitted digit.")


if __name__ == "__main__":
    main()
