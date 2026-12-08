#!/usr/bin/env python
# Print per-module surefire totals and every skipped test with its reason.
# Surefire's console output only prints "Skipped: N"; JUnit 4 @Ignore without a
# message leaves the XML <skipped> element empty, so the reason is quoted from
# the test source (the @Ignore line, adjacent comments, or the assume call).
# Works on Python 2.7 and Python 3.
from __future__ import print_function

import glob
import io
import os
import re
import sys
import xml.etree.ElementTree as ET

GENERIC = ("assumption is not true", "")


def source_path(module, fqcn):
    base = fqcn.split("$")[0].replace(".", "/")
    cands = []
    for lang, ext in (("java", ".java"), ("groovy", ".groovy")):
        cands.append(os.path.join(module, "src", "test", lang, base + ext))
        cands.extend(glob.glob(os.path.join("*", "src", "test", lang, base + ext)))
    for cand in cands:
        if os.path.isfile(cand):
            return cand
    return None


def reason_from_source(module, fqcn, method):
    path = source_path(module, fqcn)
    if not path:
        return None
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        lines = fh.read().splitlines()
    hits = []
    idx = None
    if method and method != fqcn:
        pat = re.compile(r"\b%s\s*\(" % re.escape(method))
        for i, line in enumerate(lines):
            if pat.search(line) and ("void" in line or "def " in line):
                idx = i
                break
    if idx is not None:
        j = idx - 1
        while j >= 0 and j >= idx - 10:
            s = lines[j].strip()
            if not (s.startswith("@") or s.startswith("//") or s.startswith("/*") or s.startswith("*") or s == ""):
                break
            if "@Ignore" in s or (s.startswith("//") and len(s) > 2):
                hits.append(s)
            j -= 1
        hits.reverse()
        for line in lines[idx : idx + 40]:
            if "assume" in line.lower():
                hits.append(line.strip())
                break
    if not any("@Ignore" in h or "assume" in h.lower() for h in hits):
        for i, line in enumerate(lines):
            if "@Ignore" in line and (i + 1 < len(lines) and "class " in " ".join(lines[i : i + 3])):
                hits.append(line.strip() + " (class-level)")
                break
    return "; ".join(hits) if hits else None


def main():
    # --list-tests: also print one line per test case with its outcome
    # (used by the JDK 11 leg to show which tests really ran).
    list_tests = "--list-tests" in sys.argv[1:]
    total = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    print("=" * 72)
    print("SUREFIRE TEST REPORT (per module, from target/surefire-reports)")
    print("=" * 72)
    for module in sorted(d for d in os.listdir(".") if os.path.isdir(os.path.join(d, "target"))):
        rdir = os.path.join(module, "target", "surefire-reports")
        if not os.path.isdir(rdir):
            continue
        mod = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
        skips = []
        cases = []
        for x in sorted(glob.glob(os.path.join(rdir, "TEST-*.xml"))):
            suite = ET.parse(x).getroot()
            for k in mod:
                mod[k] += int(suite.get(k, "0") or 0)
            for tc in suite.iter("testcase"):
                sk = tc.find("skipped")
                if list_tests:
                    if sk is not None:
                        status = "SKIPPED"
                    elif tc.find("failure") is not None or tc.find("error") is not None:
                        status = "FAILED"
                    else:
                        status = "PASSED"
                    cases.append("%s %s#%s" % (status, tc.get("classname") or suite.get("name"), tc.get("name")))
                if sk is None:
                    continue
                cls = tc.get("classname") or suite.get("name")
                name = tc.get("name")
                msg = (sk.get("message") or "").strip()
                if msg.split(":")[-1].strip() in GENERIC or "assumption is not true" in msg:
                    src = reason_from_source(module, cls, name)
                    if src:
                        msg = (msg + " -- source: " if msg else "source: ") + src
                skips.append("%s#%s: %s" % (cls, name, msg or "<no message>"))
        if not glob.glob(os.path.join(rdir, "TEST-*.xml")):
            # logback-access sets disableXmlReport: read the plain-text reports.
            for t in sorted(glob.glob(os.path.join(rdir, "*.txt"))):
                with io.open(t, encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
                m = re.search(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)", text)
                if not m:
                    continue
                for k, g in zip(("tests", "failures", "errors", "skipped"), m.groups()):
                    mod[k] += int(g)
                if int(m.group(4)):
                    fq = os.path.basename(t)[: -len(".txt")]
                    src = reason_from_source(module, fq, None)
                    skips.append("%s: %s skipped -- source: %s" % (fq, m.group(4), src or "<no @Ignore found>"))
        for k in total:
            total[k] += mod[k]
        passed = mod["tests"] - mod["failures"] - mod["errors"] - mod["skipped"]
        print(
            "MODULE %-20s tests=%d passed=%d failures=%d errors=%d skipped=%d"
            % (module, mod["tests"], passed, mod["failures"], mod["errors"], mod["skipped"])
        )
        for c in cases:
            print("    %s" % c)
        for s in skips:
            print("    SKIPPED %s" % s)
    passed = total["tests"] - total["failures"] - total["errors"] - total["skipped"]
    print("-" * 72)
    print(
        "TOTAL tests=%d passed=%d failures=%d errors=%d skipped=%d"
        % (total["tests"], passed, total["failures"], total["errors"], total["skipped"])
    )
    print("=" * 72)


if __name__ == "__main__":
    main()
