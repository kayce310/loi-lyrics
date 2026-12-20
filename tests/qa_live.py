#!/usr/bin/env python3
"""Live QA: checks real YouTube-style metadata against LRCLIB.

Usage:
    python tests/qa_live.py            # all languages
    python tests/qa_live.py vi ko ja   # only some languages

Each entry in tests/corpus.json is a video title + channel + duration and the
song/artist it should resolve to. Entries with "track": null must NOT match
anything (negative controls); entries with "allow_missing" are songs known to
be absent from LRCLIB and must return no match rather than a wrong one.

Needs internet access. Takes ~2-4 minutes for the whole corpus.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import server  # noqa: E402

CORPUS = json.loads((ROOT / "tests" / "corpus.json").read_text(encoding="utf-8"))


def main():
    only = set(sys.argv[1:])
    items = [e for e in CORPUS if not only or e["lang"] in only]
    ok = 0
    bad = []
    for entry in items:
        t0 = time.time()
        item, cands = server.find_best_item(entry["channel"], entry["title"], "", entry["duration"])
        dt = time.time() - t0
        if not item:
            good = bool(entry["track"] is None or entry.get("allow_missing"))
            print(f"{'OK ' if good else 'BAD'} [{dt:4.1f}s] {entry['lang']:3} {entry['note']:<34} -> NO MATCH")
            if not good:
                bad.append(entry)
                print("      candidates:", str(cands)[:300])
        else:
            got_t = server.norm(item.get("trackName"))
            got_a = server.norm(item.get("artistName"))
            if entry["track"] is None:
                good = False
            else:
                exp_t = server.norm(entry["track"])
                exp_a = server.norm(entry["artist"])
                good = (exp_t in got_t or got_t in exp_t) and (
                    exp_a in got_a or got_a in exp_a or exp_a.replace(" ", "") in got_a.replace(" ", "")
                )
            synced = "sync" if item.get("syncedLyrics") else "plain"
            print(
                f"{'OK ' if good else 'BAD'} [{dt:4.1f}s] {entry['lang']:3} {entry['note']:<34} -> "
                f"{item.get('trackName')} / {item.get('artistName')} ({item.get('duration')}s, {synced})"
            )
            if not good:
                bad.append(entry)
                print("      expected:", entry["track"], "/", entry["artist"])
        ok += good
        time.sleep(0.25)
    print(f"\n{ok}/{len(items)} good")
    if bad:
        print("failed:", ", ".join(e["note"] for e in bad))
    return 0 if ok == len(items) else 1


if __name__ == "__main__":
    sys.exit(main())
