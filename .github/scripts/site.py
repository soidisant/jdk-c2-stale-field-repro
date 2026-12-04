#!/usr/bin/env python3
"""Builds the static site (index.html + results.json) from the results-*.tsv files written by run-matrix.sh.

    python3 .github/scripts/site.py <directory with results-*.tsv> <output directory>

Run metadata comes from the GitHub Actions environment (GITHUB_SERVER_URL, GITHUB_REPOSITORY, GITHUB_RUN_ID) when
present. The page has no script and no external resource.
"""
import csv
import datetime
import glob
import html
import json
import os
import re
import sys

# GitHub mark, inline SVG (no external resource).
GITHUB_MARK = ('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 '
               '7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15'
               '-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64'
               '-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 '
               '.27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25'
               '.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>')

OPTIONS = [("", "default"), ("-XX:-EliminateAllocations", "-XX:-EliminateAllocations"),
           ("-XX:-DoEscapeAnalysis", "-XX:-DoEscapeAnalysis")]
CLASSES = [
    ("Repro", "Primary reproducer."),
    ("ReproCrash26", "Without the loop over the copied list: crashes C2 on JDK 26."),
    ("ReproNoString", "ReproCrash26 without the string allocation: -XX:-EliminateAllocations does not help."),
]


def version_key(version):
    return [int(part) for part in re.findall(r"\d+", version)]


def load(directory):
    rows = []
    for path in glob.glob(os.path.join(directory, "**", "results-*.tsv"), recursive=True):
        with open(path, newline="") as f:
            rows.extend(csv.DictReader(f, delimiter="\t"))
    return rows


def cell(row):
    if row is None:
        return '<td class="none">not run</td>'
    runs, wrong, crash, other = row["runs"], int(row["wrong"]), int(row["crash"]), row["other"].strip()
    if crash:
        return f'<td class="crash">crash {crash}/{runs}</td>'
    if wrong:
        return f'<td class="wrong">wrong {wrong}/{runs}</td>'
    if other:
        return f'<td class="other">exit codes {html.escape(other)}</td>'
    return f'<td class="pass">pass {runs}/{runs}</td>'


def table(rows, class_name):
    by_key = {(row["jdk"], row["options"]): row for row in rows if row["class"] == class_name}
    jdks = sorted({row["jdk"] for row in rows}, key=version_key)
    head = "".join(f"<th><code>{html.escape(label)}</code></th>" if option else f"<th>{label}</th>"
                   for option, label in OPTIONS)
    body = "".join(
        f"<tr><th>{html.escape(jdk)}</th>" + "".join(cell(by_key.get((jdk, option))) for option, _ in OPTIONS) + "</tr>"
        for jdk in jdks)
    return f"<table><thead><tr><th>JDK</th>{head}</tr></thead><tbody>{body}</tbody></table>"


def main():
    results_dir, out_dir = sys.argv[1], sys.argv[2]
    rows = load(results_dir)
    os.makedirs(out_dir, exist_ok=True)

    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    repo = os.environ.get("GITHUB_REPOSITORY", "soidisant/jdk-c2-stale-field-repro")
    run_id = os.environ.get("GITHUB_RUN_ID")
    repo_url = f"{server}/{repo}"
    run_link = f'<a href="{repo_url}/actions/runs/{run_id}">run {run_id}</a>' if run_id else "a local run"
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    platform = ", ".join(sorted({f"{row['os']} {row['arch']}" for row in rows})) or "no results"

    with open(os.path.join(out_dir, "results.json"), "w") as f:
        json.dump({"generated": now, "run": run_id, "repository": repo, "results": rows}, f, indent=2)

    with open("Repro.java") as f:
        source = f.read()
    test_method = source[source.index("    static Object test()"):source.index("class Holder")].rstrip()
    test_method = test_method[:test_method.rindex("}")].rstrip()  # drop the closing brace of class Repro
    test_method = "\n".join(line[4:] if line.startswith("    ") else line for line in test_method.splitlines())
    request_class = source[source.index("class Request"):].strip()

    tables = "".join(
        f'<h3><a href="{repo_url}/blob/main/{name}.java"><code>{name}.java</code></a></h3>'
        f"<p>{html.escape(description)}</p>{table(rows, name)}"
        for name, description in CLASSES)

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>C2 stale field read (JDK 24–26)</title>
<style>
:root {{ --bg:#ffffff; --fg:#1f2328; --muted:#59636e; --border:#d1d9e0; --code:#f6f8fa;
  --pass:#dafbe1; --wrong:#ffebe9; --crash:#fff1e5; --other:#fff8c5; --link:#0969da; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg:#0d1117; --fg:#e6edf3; --muted:#9198a1; --border:#3d444d; --code:#161b22;
    --pass:#12351f; --wrong:#4b1515; --crash:#4a2a10; --other:#3d3410; --link:#4493f8; }} }}
body {{ background:var(--bg); color:var(--fg); font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;
  margin:0 auto; max-width:960px; padding:24px 16px 64px; }}
a {{ color:var(--link); }}
h1 {{ font-size:1.7em; margin-bottom:0.2em; }}
.sub {{ color:var(--muted); margin-top:0; }}
code, pre {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:0.9em; }}
pre {{ background:var(--code); border:1px solid var(--border); border-radius:6px; padding:12px 14px; overflow-x:auto; }}
table {{ border-collapse:collapse; margin:8px 0 24px; width:100%; }}
th, td {{ border:1px solid var(--border); padding:6px 10px; text-align:left; white-space:nowrap; }}
thead th {{ background:var(--code); }}
td.pass {{ background:var(--pass); }} td.wrong {{ background:var(--wrong); font-weight:600; }}
td.crash {{ background:var(--crash); font-weight:600; }} td.other {{ background:var(--other); }}
.scroll {{ overflow-x:auto; }}
.meta {{ color:var(--muted); font-size:0.9em; }}
.repo {{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; color:var(--muted); }}
.repo a {{ display:inline-flex; align-items:center; gap:6px; border:1px solid var(--border); border-radius:6px;
  padding:4px 10px; text-decoration:none; font-weight:600; }}
.repo svg {{ width:18px; height:18px; fill:currentColor; }}
</style>
</head>
<body>
<h1>C2 returns a stale <code>null</code> right after a field write</h1>
<p class="sub">HotSpot C2 miscompilation in JDK 24, 25 (latest 25u included) and 26; JDK 21–23 and 27 are correct.</p>
<p class="repo"><a href="{repo_url}">{GITHUB_MARK}<span>{html.escape(repo)}</span></a> on GitHub: reproducers, full report, CI</p>

<h2>The bug</h2>
<pre><code>{html.escape(test_method)}

class Holder {{ Object value; }}

{html.escape(request_class)}</code></pre>
<p><code>request.holder</code> is <code>holder</code>, so <code>test()</code> must return <code>VALUE</code>.
Once C2 compiles it, it returns <code>null</code>. The essential ingredient is the copy
<code>new ArrayList&lt;&gt;(Arrays.asList(holder))</code>.</p>
<pre><code>java Repro.java     # exit code 97 = wrong result, 0 = correct</code></pre>

<h2>Results</h2>
<p class="meta">{html.escape(platform)}, 5 runs per cell, Temurin builds. Generated {now} from {run_link}.
Wrong = field read back as <code>null</code> (exit code 97); crash = JVM crash (exit code 134).
Raw data: <a href="results.json">results.json</a>.</p>
<div class="scroll">{tables}</div>

<h2>Upstream status</h2>
<ul>
<li>Reported as <a href="https://bugs.openjdk.org/browse/JDK-8399085"><b>JDK-8399085</b></a> (HotSpot, JIT compilers).</li>
<li>Regression introduced in JDK 24 build 18: 24+17 passes, 24+18 fails (triage comment, Oracle JDK on Windows 11).
The bug is linked to JDK-8334060 (JEP 475, late barrier expansion for G1, integrated in 24+18).</li>
<li>Not specific to G1: on JDK 25.0.5.1 the failure also occurs with Parallel, Serial and ZGC, not with Shenandoah
(3 runs each, macOS aarch64).</li>
<li>Fixed in JDK 27 by a change not identified yet; JDK-8327963 (already in 26) is not sufficient on its own. No backport
to 25u in progress.</li>
</ul>

<h2>More</h2>
<ul>
<li><a href="{repo_url}">Repository</a>: reproducers, <code>run-matrix.sh</code>, full report in the README.</li>
<li><a href="{repo_url}/blob/main/reduction/NOTES.md">How the reproducers were reduced</a> from the real
application code (Microsoft Graph SDK for Java, Kiota).</li>
<li><a href="{repo_url}/actions/workflows/matrix.yml">All workflow runs</a> (weekly and on every push).</li>
</ul>
</body>
</html>
"""
    with open(os.path.join(out_dir, "index.html"), "w") as f:
        f.write(page)


if __name__ == "__main__":
    main()
