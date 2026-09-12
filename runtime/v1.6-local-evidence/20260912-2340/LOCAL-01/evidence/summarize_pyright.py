"""LOCAL-01 evidence helper: summarize pyright output by rule and by file."""

import collections
import re

P = r"runtime\v1.6-local-evidence\20260912-2340\LOCAL-01\evidence\gate5-pyright.txt"
BACKSLASH = chr(92)
text = open(P, encoding="utf-8", errors="replace").read()

byfile = collections.Counter()
byrule = collections.Counter()
errpat = re.compile(
    r"([A-Za-z]:" + re.escape(BACKSLASH) + r"[^:\n]+\.py):\d+:\d+ - error:"
)
codepat = re.compile(r"\((report\w+)\)")
for line in text.splitlines():
    m = errpat.search(line)
    if m:
        path = m.group(1).split("audio-platform")[-1].lstrip(BACKSLASH + "/")
        path = path.replace(BACKSLASH, "/")
        byfile[path] += 1
    for c in codepat.findall(line):
        byrule[c] += 1

print("--- by rule ---")
for r, c in byrule.most_common():
    print(f"{c:4d}  {r}")
print("--- by file ---")
for f, c in byfile.most_common():
    print(f"{c:4d}  {f}")
print("total errors:", sum(byfile.values()))
