# Reduction log

Goal: a single dependency-free `Repro.java` showing a C2 miscompilation in JDK 25 (not in JDK 21): after a call to a
non-inlined method that writes a field of an object, the caller's compiled code reads the pre-call value (null).
Gone with `-XX:-EliminateAllocations` or `-XX:-DoEscapeAnalysis`, still there with `-XX:-ReduceAllocationMerges`.

Oracle: `./oracle.sh <runs> <java args>` (JDK 25 fails at least once, JDK 25 -EliminateAllocations and JDK 21 never).

## Step 1 — real jars, no network, one thread

`step1-real-jars/src/Step1.java`: Microsoft Graph core 3.6.6 `LargeFileUploadTask` over Kiota 1.9.3
`OkHttpRequestAdapter` and OkHttp 5.5.0, an interceptor answering every slice PUT locally (202 then 201), 2 slices of
320 KiB. `lib/` (gitignored): graph-core 3.6.6, kiota-abstractions 1.9.3, kiota-http-okHttp 1.9.3,
kiota-serialization-json 1.9.2, okhttp-jvm 5.5.0, okio-jvm 3.18.1, kotlin-stdlib 2.4.20, opentelemetry-api/common/
context 1.62.0, opentelemetry-semconv 1.41.1, gson 2.13.2, std-uritemplate 2.0.0, jakarta.annotation-api 3.0.0.

Oracle (5 runs, 300 000 uploads max): JDK 25 4/5 failed, JDK 25 -EliminateAllocations 0/5, JDK 21 0/5 → BUG.
Failure typically after 10 000 to 30 000 uploads, a few seconds.

## Step 2 — copied sources, no dependency

`step2-copied-sources/Repro.java`: the classes inlined into `UploadSliceRequestBuilder.put` copied from graph-core
3.6.6 and Kiota 1.9.3 (MIT), `CaseInsensitiveMap` no longer implements `Map`, `sendPrimitive` reduced to "find the
`ResponseHandlerOption`, call its handler", `UploadResponseHandler.handleResponse` reduced to `requireNonNull`.
Compiled with `javac --release 8` (same bytecode shape as the SDK: `"" + x` → `StringBuilder`).
Pins (`ORACLE_JVM_OPTS`): `dontinline` on `Adapter::sendPrimitive`, `java.util.HashMap::put`,
`UploadResponseHandler::handleResponse` (none of them was inlined into `put` in the real application).

Oracle (5 runs, 3 000 000 uploads max): JDK 25 5/5 failed, JDK 25 -EliminateAllocations 0/5, JDK 21 0/5 → BUG.

## Step 3 — single knockouts (5 runs each, see step3-knockouts/results.txt)

Removable without losing the bug (each alone): both headers incl. the `StringBuilder` concat and `String.format`,
`setStreamContent`, the `getCanonicalName()` key (constant key OK), `pathParameters`/`queryParameters`,
`UploadResponseHandler` (`requireNonNull` directly in `put`), the upload/uploadSlice layers, and each of the three
`dontinline` pins. Essential: `new ArrayList<>(Arrays.asList(option))` — `Arrays.asList(option)` alone or
`Collections.singletonList(option)` → 0/5 on JDK 25.

All removable knockouts applied together, no pins (`step3-knockouts/cumulative/`): JDK 25 5/5, -EliminateAllocations 0/5,
JDK 21 0/5 → BUG.

Two from-scratch minimal models (step4-minimal, with and without `dontinline` on the writer) did NOT reproduce
(20 000 000 iterations) → back to stepwise reduction from the cumulative file.

## Step 5 — bisection from the cumulative file (step5-bisect/, mk.sh = replace, javac --release 8, 3 runs JDK 25)

Removable: headers field, stream/content, url/method, builder's handler field, upload layers. Removing the per-iteration
`"…/upload/" + i` concat in `main` kills the bug (F1); keeping the concat but discarding its result keeps it (F1c);
replacing it with a plain allocation kills it (F1d). In F1c the faulty compile is the C2 OSR of `main` with `put` inlined
(PrintCompilation: `Repro::main @ 29` level 4, then "made not entrant: uncommon trap" at the first null).
→ the compilation unit needs an eliminated `StringBuilder` too (matches the extra `StringBuilder` that JDK 25/26 eliminate
in the real `put`, not JDK 21). Real `put` had it via `"" + rangeLength`; in step 3 the `main` concat masked its removal.

## Step 6 — minimal (step6-minimal/Repro.java)

StringBuilder concat + `new ArrayList<>(Arrays.asList(option))` iterated into a `HashMap` field + non-inlined writer
(`-XX:CompileCommand=dontinline,Writer::write`) + read of the written field. Oracle 5 runs: JDK 25 5/5,
-EliminateAllocations 0/5, JDK 21 0/5. Matrix: 22 0/5, 23 0/5, 24.0.2 5/5, 25.0.5.1 5/5, 26.0.2.1 5/5, 27.0.1.1 0/5.
Same version signature as the real application.

Candidate upstream fixes present in jdk27u only (not in jdk25u/jdk26u): JDK-8370416 "C2: Optimizing away arraycopy
leads to wrong execution" (f31421266f1b, 2026-04-07), JDK-8380060 "C2: Wrong execution with COH and arraycopy" (COH only).

## Correction (measurement errors found and fixed)

- Pins passed through an unquoted zsh variable holding two options were NOT applied (zsh does not word-split): the
  "step 6 became flaky" and several "JDK 25 only" loops were in fact unpinned runs. `oracle.sh` (bash) always applied them.
- Variants compiled with javac 25 exit with `UnsupportedClassVersionError` (exit 1) on JDK 21–24, which the first
  oracle counted as failures ("older bug on 21–23" was wrong). Oracle hardened: exit 97 = wrong result, any other
  non-zero exit aborts as INVALID; candidates always compiled with `--release 8`.
- Re-run with the hardened oracle: step6-minimal (pinned), explicit-sb (pinned), explicit-sb-field, no-loop, combo1,
  no-option-class (unpinned): all JDK 25 5/5, -EliminateAllocations 0/5, JDK 21 0/5, JDK 23 0/5, JDK 24 5/5, JDK 27 0/5.

## Step 8 — final reproducers

`Repro.java`: field instead of map, no loop, no Option class, no pin, direct write (no callee), `Long.toString` kept.
`ReproNoString.java`: same without the string. Full matrix: `matrix.sh` → `matrix-Repro.txt`, `matrix-ReproNoString.txt`.
JDK 26.0.2.1 crashes (SIGSEGV in `ConnectionGraph::find_inst_mem` compiling `Repro::test`) on both.
Upstream history (GitHub mirrors, JBS blocks automated fetches): JDK-8327963 in 26u and 27u, not 25u (backport PRs
jdk25u-dev#612/#623 closed unmerged, #623 auto-closed 2026-10-30); JDK-8375442 (fixes the find_inst_mem crash introduced
by 8327963) in 27u only. Not verified by building a patched JDK.

## Step 9 — JDK 26 criterion, Linux x86_64

JDK 26.0.2.1 on the chain (`chain26.sh` → `chain26.txt`): wrong result up to `no-option-class`; removing the loop over
the copied list (`no-loop`, `combo1`, previous final) turns it into the `find_inst_mem` SIGSEGV. JDK-8327963 is in
26.0.2.1, so it is not sufficient for the wrong result. New primary `Repro.java` keeps the loop (candidates/P1): JDK 24,
25.0.2, 25.0.5.1, 26.0.2.1 wrong result 5/5; 21, 22, 23, 27 pass; -EliminateAllocations and -DoEscapeAnalysis pass,
-ReduceAllocationMerges does not. Previous final kept as `ReproCrash26.java`.
Linux x86_64 (Docker eclipse-temurin amd64 images, `x86-results.txt`): Repro 21.0.13.1 pass, 25.0.5.1 wrong 5/5,
26.0.2.1 wrong 5/5, 27.0.1.1 pass, 25.0.5.1 -EliminateAllocations pass. Step1 (real jars): 25.0.5.1 wrong 5/5, 21 pass,
25.0.5.1 + exclude put pass 5/5.
