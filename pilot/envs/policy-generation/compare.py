"""Compare two generations. Prints only whether files are equal, never a name or a count."""
import json, sys
from pathlib import Path
a, b = map(Path, sys.argv[1:3])
for p in ("p2", "p3", "p5", "p5-59"):
    if not (b / f"evaluation/policies-{p}").exists(): continue
    for l in ("flair", "pyannote", "yolov5", "yolov11"):
        x, y = ((r / f"evaluation/policies-{p}/{l}.json").read_bytes() for r in (a, b))
        s = [{k: set(v) for k, v in next(iter(json.loads(z).values())).items()} for z in (x, y)]
        print(p, l, "same bytes" if x == y else "different bytes", "| same names" if s[0] == s[1] else "| DIFFERENT NAMES")
