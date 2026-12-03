# Reduction log

How the reproducers in the repository root were obtained, from the real application code down to about 40 lines. Only
the files listed below are published; the intermediate variants were throwaway copies and are described here in words.

| File | Role |
|---|---|
| [`Step1.java`](Step1.java) | Step 1 driver over the real Microsoft Graph / Kiota / OkHttp jars (not redistributed) |
| [`oracle.sh`](oracle.sh) | The check applied at every step |
| [`../Repro.java`](../Repro.java), [`../ReproCrash26.java`](../ReproCrash26.java), [`../ReproNoString.java`](../ReproNoString.java) | Final reproducers |
| [`../run-matrix.sh`](../run-matrix.sh) | Version/option matrix used for the README tables and the workflow |

## The oracle

A candidate "is the bug" only if, over 5 runs each:
- JDK 25, default flags: at least one wrong result (exit code 97);
- JDK 25 with `-XX:-EliminateAllocations`: no wrong result;
- JDK 21: no wrong result.

From step 9 on, a fourth criterion was added: JDK 26 must also give a wrong result (not a crash).
Any other exit code (class version error, crash) invalidates the run instead of counting as a failure. Candidates are
compiled with `javac --release 8`, so that JDK 21–24 can load them and the bytecode has the same shape as the SDK jars
(`"" + x` compiled to a `StringBuilder`).

## Step 1 — real jars, no network, one thread

`Step1.java` drives Microsoft Graph core 3.6.6 `LargeFileUploadTask` over Kiota 1.9.3 `OkHttpRequestAdapter` and
OkHttp 5.5.0. An OkHttp interceptor answers every slice PUT locally (202, then 201 for the last slice); 2 slices of
320 KiB per upload, one thread.

Class path: graph-core 3.6.6, kiota-abstractions 1.9.3, kiota-http-okHttp 1.9.3, kiota-serialization-json 1.9.2,
okhttp-jvm 5.5.0, okio-jvm 3.18.1, kotlin-stdlib 2.4.20, opentelemetry-api/common/context 1.62.0,
opentelemetry-semconv 1.41.1, gson 2.13.2, std-uritemplate 2.0.0, jakarta.annotation-api 3.0.0.

Result (300 000 uploads max per run): JDK 25 4/5 wrong, JDK 25 `-XX:-EliminateAllocations` 0/5, JDK 21 0/5. The
failure appears after about 4 800 to 30 000 uploads, within seconds. Same result with Kiota 1.11.0.

## Step 2 — copied sources, no dependency

The classes whose code C2 inlines into `UploadSliceRequestBuilder.put` (graph-core) and
`RequestInformation.setResponseHandler` / `addRequestOptions` (Kiota) were copied into one file: `put`, the request
object, its header map, the response-handler option and the native response handler. The HTTP layer was replaced by a
method that only looks up the response-handler option in the request and calls the handler, as Kiota's
`sendPrimitive` does. Three methods that were not inlined in the real application were pinned with
`-XX:CompileCommand=dontinline`.

Result (3 000 000 iterations max): JDK 25 5/5 wrong, `-XX:-EliminateAllocations` 0/5, JDK 21 0/5.

## Step 3 — one ingredient removed at a time

Each of these could be removed alone without losing the bug: the request headers (and with them the `String.format` and
`StringBuilder` calls), the request body stream, the `getClass().getCanonicalName()` map key, unused request fields, the
upload/uploadSlice call layers, and each of the three `dontinline` pins.

Essential: the copy `new ArrayList<>(Arrays.asList(option))`. With `Arrays.asList(option)` alone or
`Collections.singletonList(option)`: 0/5 on JDK 25.

All removable ingredients removed together, no pins: still the bug (5/5, oracle passed).

Two models written from scratch at this point did not reproduce, so the reduction continued step by step from this
cumulative version.

## Step 5 — bisection

From the cumulative version, removing the per-iteration string concatenation in `main` made the bug disappear; keeping
the concatenation but discarding its result kept it; replacing it with a plain `new byte[64]` made it disappear.
`-XX:+PrintCompilation` showed the faulty compilation to be the C2 OSR compilation of `main`, with `put` inlined.

Interpretation: the compilation unit needs a string built in it, in addition to the copied list. In the real `put`, that
string is the `"" + rangeLength` header; in step 3 the concatenation in `main` had masked its removal.

## Step 6 — first minimal version

A string concatenation, `new ArrayList<>(Arrays.asList(option))` iterated into a `HashMap` field, a writer method kept
out of line with `dontinline`, then a read of the written field. Same version signature as the application:
JDK 21, 22, 23 and 27 correct; 24.0.2, 25.0.5.1 and 26.0.2.1 wrong.

## Steps 7–8 — simplifications

Each checked with the oracle:
- the `HashMap` replaced by a plain field (no pin needed any more);
- the `Option` wrapper class removed;
- the separate writer method removed: `test()` writes the field itself and reads it back as `null`;
- the concatenation replaced by `Long.toString(counter++)` stored in a static field.

Two measurement errors were found and corrected on the way:
- `-XX:CompileCommand` options passed through an unquoted zsh variable were silently not applied (zsh does not split
  words), so some runs believed to be pinned were not;
- variants compiled for Java 25 exited with `UnsupportedClassVersionError` on JDK 21–24, which a first version of the
  oracle counted as failures. The oracle now expects exit code 97 and rejects anything else.

## Step 9 — JDK 26 criterion

Running every intermediate version on JDK 26.0.2.1 showed two behaviours:
- the versions with a loop over the copied list give a wrong result, as on JDK 24 and 25;
- removing that loop (`list.get(0)` instead) turns it into a JVM crash (SIGSEGV in `ConnectionGraph::find_inst_mem`).

`Repro.java` therefore keeps the loop (wrong result on 24, 25 and 26). The version without the loop is kept as
`ReproCrash26.java`, and the same without the string as `ReproNoString.java` (still failing on JDK 25 with
`-XX:-EliminateAllocations`).

## Checks on other platforms

- Linux x86_64 under emulation (Docker, Temurin amd64 images) on the Mac: same results as on macOS aarch64. Step 1 on
  JDK 25.0.5.1: 5/5 wrong; on JDK 21: 0/5; on JDK 25.0.5.1 with
  `-XX:CompileCommand=exclude,com.microsoft.graph.core.requests.upload.UploadSliceRequestBuilder::put`: 0/5.
- Linux x86_64, native: the [JDK matrix workflow](../../../actions/workflows/matrix.yml).

## Upstream history

Searched on the GitHub mirrors of openjdk/jdk, jdk25u, jdk26u and jdk27u (JBS refuses automated access); not verified
by building a patched JDK:
- JDK-8327963 is in 26u and 27u, not in 25u. JDK 26.0.2.1 contains it and still gives a wrong result with `Repro.java`,
  so it is not sufficient on its own. Its 25u backport attempts (jdk25u-dev #612, #623) were closed unmerged, #623
  automatically for inactivity on 2026-10-30.
- JDK-8375442 (fixes a `find_inst_mem()` crash introduced by JDK-8327963) and JDK-8370416 ("Optimizing away arraycopy
  leads to wrong execution") are in 27u only.
