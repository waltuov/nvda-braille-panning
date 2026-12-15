"""Ordinary prose and the two example filenames with additional English braille tables."""

import json
import sys
import subprocess
from verify_braille import Before, After, BASE, HEAD, ROOT, RELEASE, UEB, EN, FILES, replay

PASSAGE = (
    "The accessible entrance to the library is on the other side of the building. From the main entrance, "
    "turn left and follow the path past the bike racks. The ramp is beside the blue door opposite the park. "
    "Use the button on the right to open the door. If you have any questions, you can get in touch with us "
    "by phone or email. The office is open every day except Sunday, from nine in the morning until five in the afternoon."
)
G1 = "en-ueb-g1.ctb"


def run(cls, fixed):
    result = {}
    for table in (EN, G1, UEB):
        for width, nrows, text in [(20, 8, PASSAGE), (20, 1, FILES[20]), (40, 1, FILES[40])]:
            first = (text, 0)
            fs = replay(
                cls, [first, "forward", "forward", "back"], width, nrows, table, expand=True
            )
            unshown, last = fs[-1]["end"], fs[-2]["start"]
            raw = fs[-1]["map"]
            missing = text[raw[unshown] : raw[last]]
            if fixed:
                assert unshown >= last and not missing
            else:
                assert unshown < last
                if nrows == 1:
                    assert missing == "1"
                elif table in (G1, EN):
                    assert missing == "get in touch"
            k = f"{nrows}x{width}-{table}"
            print(k, "omitted", repr(missing))
            result[k] = {
                "text": text,
                "table": table,
                "events": [
                    {key: f[key] for key in ("start", "end", "labels", "cells", "raw", "map")}
                    for f in fs
                ],
                "missing": missing,
            }
    return result


if __name__ == "__main__":
    if HEAD == RELEASE:
        assert not subprocess.run(
            ["git", "diff", "--quiet", "HEAD", "--", "source/braille"], cwd=ROOT
        ).returncode
        data = {"before": run(Before, False)}
    else:
        assert HEAD == BASE
        data = {"before": run(Before, False), "after": run(After, True)}
    if len(sys.argv) > 1:
        (ROOT / sys.argv[1]).write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
        )
