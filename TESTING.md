# Verification notes

These checks use the Windows x64 NVDA test environment with add-ons disabled and simulated display dimensions. No physical braille device, user files, or installed copy of NVDA was used.

## Reproduction on a running screen reader

1. Use a 40-cell display, or enable **Tools → Braille Viewer** without a physical display. To pan in the Viewer, assign keys in **Preferences → Input Gestures → Braille** to “Scrolls the braille display forward” and “Scrolls the braille display back”. [Viewer documentation](https://api.nvaccess.org/documentation/userGuide.html#BrailleViewer)
2. Select **English (U.S.) 8 dot computer braille** and **At word boundaries**. Tether braille to focus.
3. Put [the 40-cell test string](examples/filename-40.txt) alone on one unwrapped line in a multiline edit field. Press Ctrl+Home. Check that the first cell corresponds to the initial `i`.
4. Pan forward twice, then back. Compare the braille in cells 39 and 40 before and after the return. The lower text preview may differ from the dots.

This is a manual procedure for readers to try. The recorded results below come from automated checks. The Viewer adds two blank cells to its controls for spacing, outside the 40 logical cells.

## Windows integration test

The [Viewer test](tests/viewer.py) constructs a real, hidden Win32 EDIT control and an invisible NVDA Braille Viewer. It moves the caret to the line end and back to the start, calls NVDA’s pan commands, and reads both Viewer text fields. In this unit process the test uses synchronous window messages to its own edit field because the normal cancellable message service is absent. It flushes pending Viewer updates synchronously. The unit test driver is noBraille.

The observed ranges are relative to the filename, starting at zero and excluding the end.

| Step | Unmodified | Proposed fix |
| --- | --- | --- |
| Start | [0, 39) | [0, 39) |
| Forward | [39, 78) | [39, 78) |
| Forward | [78, 84) | [78, 84) |
| Back | [38, 77) | [39, 78) |
| Back | [0, 39) | [0, 39) |

Position 77 is the missing digit. Position 83 is a trailing blank supplied by the edit region. The [release trace](evidence/viewer-release.json) and [patched trace](evidence/viewer-patched.json) contain all 40 cells for each step, the Viewer text, and a control run with wrapping off. Each cell is a bitmask, with bit 0 for dot 1 through bit 7 for dot 8.

The unmodified traces agreed across three configurations.

- [Release 2026.3.2](https://github.com/nvaccess/nvda/releases/tag/release-2026.3.2), built from source with Python 3.13.17 and Liblouis 3.39.0.
- The same release test environment with the core braille modules, Viewer, edit adapter, pan commands and Liblouis loaded from the official release archive. The script checks the hashes of the two artifacts it loads, verifies module origins and compares the translation tables. The component test ran without installing the desktop application.
- [Development snapshot 614945e9](https://github.com/nvaccess/nvda/commit/614945e916857719fdfc1c32c673261bc3294515) built from source with Python 3.15.2 and Liblouis 3.40.0.

The source builds used the project's pinned dependencies and selected native x64 test targets. Liblouis was built with Zig's Clang front end and the Microsoft linker because clang-cl was unavailable. The release executable's NV Access signature and the GitHub SHA-256 digest were verified before extracting the components. No binaries are included here.

## Run the checks

Use a dedicated [built checkout](https://github.com/nvaccess/nvda/blob/614945e916857719fdfc1c32c673261bc3294515/projectDocs/dev/buildingNVDA.md) of NVDA alongside this repository. Run PowerShell from NVDA's root. The test scripts use assertions, so run Python without optimization.

```powershell
$repro = (Resolve-Path '..\nvda-braille-panning').Path
$py = (Resolve-Path '.\.venv\Scripts\python.exe').Path
& $py "$repro\reproduce.py"
& $py "$repro\tests\viewer.py"
```

The first command that runs Python exits with code 1 on the affected source. The Viewer check explicitly expects the original failure. To check the packaged modules as well, use the matching 2026.3.2 source checkout and pass `--dist` with the extracted release's app directory, which contains `library.zip` and `liblouis.dll`. The [official release](https://github.com/nvaccess/nvda/releases/tag/release-2026.3.2) executable SHA-256 is `daf2abfe6f94ba4cb842d39f1a65224a6c6954ad1cb965332d554b70169bd13e`.

For the proposed fix use a clean checkout at `614945e916857719fdfc1c32c673261bc3294515`. Reset the two PowerShell variables for that checkout.

```powershell
git apply --check "$repro\patches\01-backward-panning.patch"
git apply "$repro\patches\01-backward-panning.patch"
& $py "$repro\reproduce.py"
& $py "$repro\tests\viewer.py" --fixed
& $py "$repro\tests\check_paging.py" 2500
& $py "$repro\tests\check_examples.py"
.\rununittests.bat
```

Patch 01 alone passed all 94 tests in the braille group. The full local development suite with that patch ran 1,735 tests, with 1,730 passes, five existing Bluetooth skips and no failures.

### Generated cases

The [paging test](tests/check_paging.py) compares both buffer classes from identical starting positions. It checks progress, coverage, cursor routing at the boundaries and whether the proposed code preserves previously gap-free layouts. It uses synthetic one-cell letters and spaces, four wrap settings, 1–8 rows and selected widths from 2 to 80. The [recorded results](evidence/paging.json) cover 28,801 backward moves across 10,000 buffers.

- 10,763 original transitions left a gap. The proposed code covered all of them.
- 18,038 initially gap-free transitions kept the same layout.
- 1,377 corrected transitions repeated some text between pages. For 1,253 of these it was impossible to end at the exact boundary. In 106 an exact fit required starting inside a word. In 18 it could start on a space.

These generated inputs deliberately include awkward layouts and arbitrary starting positions. The figures do not estimate how often readers experience the problem. A reader should assess the comfort of overlapping pages.

### Related experiments

The [second patch](patches/02-typing-21281.patch) is a separate proposal for [the typing report](https://github.com/nvaccess/nvda/issues/21281). It keeps the word together with a blank end cursor in word-boundary mode when they fit. Moving to the end of the line can also trigger it. The [third patch](patches/03-position-maps.patch) reuses the text-to-braille position maps during a core cycle, with invalidation on buffer changes. This reduces repeated work when wrapping at syllable boundaries.

To reproduce the combined experiment, apply the following from the patch 01 state, leaving HEAD at the pinned development commit.

```powershell
git apply "$repro\patches\02-typing-21281.patch"
git apply "$repro\patches\03-position-maps.patch"
& $py "$repro\tests\check_units.py"
& $py "$repro\tests\verify_braille.py" --save ..\comparison.json
& $py "$repro\tests\check_maps.py"
& $py "$repro\tests\check_cost.py"
```

The [interactive replay](docs/index.html) shows those combined changes against unmodified release traces. The 40-cell filename example also matches the isolated patch 01 Viewer test. Across nine recorded examples the clean release and unmodified development snapshot agreed on 178 steps. The extra examples include [ordinary prose](examples/library.txt) and Unified English Braille grades 1 and 2.

### Historical check

The [history test](tests/check_history.py) runs the original buffer classes from eight Git objects in a common test environment. It isolates layout code and holds other dependencies fixed. The single-row example first changes across [the addition of continuation marks](https://github.com/nvaccess/nvda/commit/c84a8cd556d60b9a685bacfde075eefcf79605d3). The multi-row example changes across [the introduction of per-row wrapping](https://github.com/nvaccess/nvda/commit/cee553df47ead4532d08a005739465afb23fa292). See [the recorded ranges](evidence/history.json).

In a shallow NVDA checkout, fetch the two changes, their parents and the required release tags before running the history test.

```powershell
git fetch --depth=2 --no-recurse-submodules https://github.com/nvaccess/nvda.git c84a8cd556d60b9a685bacfde075eefcf79605d3 cee553df47ead4532d08a005739465afb23fa292 tag release-2026.2 tag release-2026.3 tag release-2026.3.2
& $py "$repro\tests\check_history.py"
```
