import collections, json, sys

new, old = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
bad = lambda s: s in ("failure", "error")
tot = lambda r: dict(collections.Counter(s for f in r.values() for s in f["cases"].values()), timeouts=sum(f["rc"] == "TIMEOUT" for f in r.values()))
print("new", tot(new)); print("old", tot(old))
for f in sorted(new):
    o = old.get(f, {"cases": {}, "rc": None})
    if new[f]["rc"] != o["rc"]:
        print("RC CHANGE", f, o["rc"], "->", new[f]["rc"]); print(new[f]["tail"][-800:])
    for t, s in new[f]["cases"].items():
        if bad(s) and not bad(o["cases"].get(t, "passed")):
            print("NEW FAIL", f, t)
        if not bad(s) and bad(o["cases"].get(t, "passed")):
            print("NOW PASSES", f, t)
