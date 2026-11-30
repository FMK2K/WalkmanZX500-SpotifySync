"""Run each tests/test_*.py in its own pytest process with a time limit; write one JSON summary."""
import json, pathlib, subprocess, sys, time
import xml.etree.ElementTree as ET

repo, out, limit = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), 300
xml_dir = out.with_suffix("")
xml_dir.mkdir(exist_ok=True)
summary = {}
for f in sorted((repo / "tests").glob("test_*.py")):
    x = xml_dir / (f.stem + ".xml")
    t0 = time.time()
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", str(f), "-q", "-p", "no:cacheprovider", f"--junitxml={x}"],
                           cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit)
        rc, tail = p.returncode, (p.stdout + p.stderr)[-1500:]
    except subprocess.TimeoutExpired:
        rc, tail = "TIMEOUT", ""
    cases = {}
    if x.exists():
        for tc in ET.parse(x).iter("testcase"):
            st = "passed"
            for child in tc:
                if child.tag in ("failure", "error", "skipped"):
                    st = child.tag
            cases[f"{tc.get('classname')}::{tc.get('name')}"] = st
    summary[f.name] = {"rc": rc, "secs": round(time.time() - t0, 1), "cases": cases, "tail": tail if rc not in (0, 5) else ""}
    print(f.name, rc, len(cases), flush=True)
out.write_text(json.dumps(summary, indent=1), encoding="utf-8")
print("DONE")
