# A missing digit when panning back in NVDA

On a 40-cell braille display, the second page of a test filename ends in `v1`. The next page starts with `2.pdf`. Pan back one page and the last character is now `v`. The `1` is missing on the return trip.

The filename is unchanged. The plain-text preview in NVDA’s Braille Viewer still includes the digit, which makes the omission easy to miss.

**[Step through the recorded output](https://waltuov.github.io/nvda-braille-panning/)** · [Upstream report #21310](https://github.com/nvaccess/nvda/issues/21310) · [Minimal reproduction](reproduce.py) · [Recorded cell values](evidence/viewer-release.json) · [Proposed fix](patches/01-backward-panning.patch)

## What changes in the display

Tested with English (U.S.) 8 dot computer braille, text wrap set to **At word boundaries** and a single unwrapped line.

```text
international-accessibility-conference-registration-instructions-for-guests-v12.pdf
```

| Action from the start of the line | 2026.3.2 cells | With the proposed fix |
| --- | --- | --- |
| Pan forward | Ends in `v1` and a continuation mark | Same |
| Pan forward again | Starts with `2.pdf` | Same |
| Pan back | Ends in `v` and a continuation mark | Ends in `v1` and a continuation mark |

Cell 39 is dot 2 on the way forward and dots 1, 2, 3 and 6 on the way back. Cell 40 is the continuation mark in both cases. Turning text wrap off removes the gap in this example.

## Run the short test

Use Windows and a [built NVDA checkout](https://github.com/nvaccess/nvda/blob/master/projectDocs/dev/buildingNVDA.md). Put this repository beside the NVDA checkout. From the NVDA root, run

```powershell
.\.venv\Scripts\python.exe ..\nvda-braille-panning\reproduce.py
```

The test uses NVDA’s text provider, Liblouis and braille buffer. It exits with code 1 if any of three examples fails to return to the same cells. Compare [the original output](evidence/before.txt) with [the proposed result](evidence/after.txt). The multi-row example uses 17 ten-letter words and the [8 × 20 layout documented for Dot Pad](https://api.nvaccess.org/documentation/userGuide.html#dotPad).

## Why it happens

[The window-end setter](https://github.com/nvaccess/nvda/blob/614945e916857719fdfc1c32c673261bc3294515/source/braille/buffers.py#L290-L346) subtracts the display capacity to estimate the previous start. A continuation mark takes a cell. On multi-row displays, wrapping can also leave unused space on each row. The calculated page can therefore end before the character immediately preceding the current page.

The [first patch](patches/01-backward-panning.patch) checks the resulting end and advances the start when needed. It preserves pages that already cover the requested position. In some cases this repeats text across adjacent pages. The [test notes](TESTING.md) cover that tradeoff and the limits of the measurements.

## Evidence and scope

Reproduced from [NVDA 2026.3.2](https://github.com/nvaccess/nvda/releases/tag/release-2026.3.2) and [development commit 614945e9](https://github.com/nvaccess/nvda/commit/614945e916857719fdfc1c32c673261bc3294515). An independent [Windows integration check](tests/viewer.py) used a hidden native edit control and the release’s compiled Braille Viewer components. It read the actual braille and plain-text controls in the test process. No physical display was used.

This is an independent, AI-assisted investigation. The starting point was a [separate typing issue](https://github.com/nvaccess/nvda/issues/21281) reported by Isabelle and documented by NV Access. Testing backward navigation exposed the behavior above. The patches are proposals for human review.

NVDA-derived code is covered by [NVDA’s license](COPYING.txt). This project is unaffiliated with NV Access.
