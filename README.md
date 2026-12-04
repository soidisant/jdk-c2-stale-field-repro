# C2: field read back as stale `null` right after being written (JDK 24, 25, 26)

Reported as **[JDK-8399085](https://bugs.openjdk.org/browse/JDK-8399085)**. Regression introduced in JDK 24 build 18
(24+17 passes, 24+18 fails, per the triage comment), linked to JDK-8334060 (JEP 475, late barrier expansion for G1).
Not specific to G1: on JDK 25.0.5.1 it also fails with Parallel, Serial and ZGC, not with Shenandoah (3 runs each).

Single-file reproducers, no dependency. Quick start (any JDK 11+, source-launcher mode):

```
java Repro.java          # exit code 97 = wrong result, 0 = correct
```

Latest results, readable without a GitHub account: **https://soidisant.github.io/jdk-c2-stale-field-repro/**
(native Linux x86_64, JDK 21 to 27, re-run on every push and weekly by the
[JDK matrix workflow](../../actions/workflows/matrix.yml)). `./run-matrix.sh [javac] [java]` produces the
same table locally.

Reproducers:
- [`Repro.java`](Repro.java) — primary: wrong result on JDK 24, 25 and 26.
- [`ReproCrash26.java`](ReproCrash26.java) — variant without the loop: same wrong result on 24 and 25, **SIGSEGV in C2**
  on 26.
- [`ReproNoString.java`](ReproNoString.java) — `ReproCrash26` without the string allocation: same versions affected,
  but `-XX:-EliminateAllocations` no longer avoids it.

## Summary

```java
static Object test() {
    sink = Long.toString(counter++);
    Holder holder = new Holder();
    Request request = new Request();
    request.set(holder);           // add(new ArrayList<>(Arrays.asList(holder))), add() loops: this.holder = h
    request.holder.value = VALUE;
    return holder.value;           // C2-compiled code returns null
}
```

`request.holder` is `holder`, so `test()` must return `VALUE`. Once C2 compiles `test()`, it returns `null`.

```
$ javac Repro.java && java Repro
FAIL: holder.value read back as null right after being written, iteration ...     (exit code 97)
```

## Results

### Linux x86_64, native (GitHub Actions `ubuntu-latest`, Temurin, workflow run of 2026-12-03)

5 runs per line. "wrong" = exit code 97, "crash" = JVM crash (exit code 134).

| JDK | `Repro` | `ReproCrash26` | `ReproNoString` |
|---|---|---|---|
| 21.0.13.1, 22.0.2, 23.0.2 | pass 5/5 | pass 5/5 | pass 5/5 |
| 24.0.2 | **wrong 5/5** | **wrong 5/5** | **wrong 5/5** |
| 25.0.5.1 | **wrong 5/5** | **wrong 5/5** | **wrong 5/5** |
| 26.0.2.1 | **wrong 5/5** | **crash 5/5** | **crash 5/5** |
| 27.0.1.1 | pass 5/5 | pass 5/5 | pass 5/5 |

| Option (JDK 24.0.2, 25.0.5.1, 26.0.2.1) | `Repro` | `ReproCrash26` | `ReproNoString` |
|---|---|---|---|
| `-XX:-EliminateAllocations` | pass 5/5 | pass 5/5 | **wrong 5/5** |
| `-XX:-DoEscapeAnalysis` | pass 5/5 | pass 5/5 | pass 5/5 |

Latest results: the [JDK matrix workflow](../../actions/workflows/matrix.yml).

5 runs per line, up to 20 000 000 iterations per run. Exit code 97 = wrong result, 134 = JVM crash.

### macOS 26.7, aarch64 (local) — compiled with `javac --release 8` so that JDK 21–24 can load it

| JDK | `Repro` | `ReproCrash26` | `ReproNoString` |
|---|---|---|---|
| 21.0.9 (Temurin) | pass 5/5 | pass 5/5 | pass 5/5 |
| 22 GA (OpenJDK) | pass 5/5 | pass 5/5 | pass 5/5 |
| 23 GA (OpenJDK) | pass 5/5 | pass 5/5 | pass 5/5 |
| 24.0.2 (OpenJDK) | **wrong result 5/5** | **wrong result 5/5** | **wrong result 5/5** |
| 25.0.2 (Temurin) | **wrong result 5/5** | **wrong result 5/5** | **wrong result 5/5** |
| 25.0.5.1 (Liberica, latest 25u) | **wrong result 5/5** | **wrong result 5/5** | **wrong result 5/5** |
| 26.0.2.1 (Temurin) | **wrong result 5/5** | **crash 5/5** | **crash 5/5** |
| 27.0.1.1 (Temurin) | pass 5/5 | pass 5/5 | pass 5/5 |

### macOS aarch64, JDK 25.0.2, compiled with `javac` 25

| Option | `Repro` | `ReproCrash26` | `ReproNoString` |
|---|---|---|---|
| none | wrong result 5/5 | wrong result 5/5 | wrong result 5/5 |
| `-XX:-EliminateAllocations` | pass 5/5 | pass 5/5 | **wrong result 5/5** |
| `-XX:-DoEscapeAnalysis` | pass 5/5 | pass 5/5 | pass 5/5 |
| `-XX:+UnlockDiagnosticVMOptions -XX:-ReduceAllocationMerges` | wrong result 5/5 | wrong result 5/5 | wrong result 5/5 |

JDK 26.0.2.1 with `-XX:-EliminateAllocations`: on Linux x86_64 (workflow, 5 runs) it avoids the failure for `Repro` and
`ReproCrash26` but not for `ReproNoString`; on macOS aarch64 (2 runs only) it avoided it for none of the three.
`-XX:-DoEscapeAnalysis` avoided it everywhere.

### Linux x86_64 (Docker `eclipse-temurin:*-jdk` amd64 images, **emulated on the arm64 Mac**), `Repro` compiled with `javac --release 8`

Not a native x86_64 machine. Native x86_64: the [JDK matrix workflow](../../actions/workflows/matrix.yml) and the
production incident below.

| JDK | `Repro` |
|---|---|
| 21.0.13.1 | pass 5/5 |
| 25.0.5.1 | **wrong result 5/5** |
| 25.0.5.1, `-XX:-EliminateAllocations` | pass 5/5 |
| 26.0.2.1 | **wrong result 5/5** |
| 27.0.1.1 | pass 5/5 |

### What `Repro` depends on (macOS aarch64, JDK 25.0.2, 5 runs each)

- Replacing `new ArrayList<>(Arrays.asList(holder))` with `Arrays.asList(holder)`, `Collections.singletonList(holder)`,
  `new ArrayList<>()` then `add(holder)`, or `this.holder = holder`: pass 5/5.
- Replacing the loop in `add()` with `list.get(0)` (`ReproCrash26`): still a wrong result on 24/25, crash on 26.
- Removing the `Long.toString` line (`ReproNoString`): still fails, but `-XX:-EliminateAllocations` no longer avoids it.

## JDK 26.0.2.1 crash (`ReproCrash26`, `ReproNoString`)

```
# SIGSEGV (0xb) at pc=0x000000010690eb1c, pid=38515, tid=43267
# JRE version: OpenJDK Runtime Environment Temurin-26.0.2.1+1 (26.0.2.1+1) (build 26.0.2.1+1)
# Java VM: OpenJDK 64-Bit Server VM Temurin-26.0.2.1+1 (26.0.2.1+1, mixed mode, sharing, tiered, compressed oops, compressed class ptrs, g1 gc, bsd-aarch64)
# V  [libjvm.dylib+0x3eab1c]  ConnectionGraph::find_inst_mem(Node*, int, GrowableArray<PhiNode*>&, unsigned int)+0x7f0

Current CompileTask:
C2:105   39       4       ReproCrash26::test (51 bytes)

V  [libjvm.dylib+0x3eab1c]  ConnectionGraph::find_inst_mem(Node*, int, GrowableArray<PhiNode*>&, unsigned int)+0x7f0
V  [libjvm.dylib+0x3e15a0]  ConnectionGraph::split_unique_types(GrowableArray<Node*>&, GrowableArray<ArrayCopyNode*>&, GrowableArray<MergeMemNode*>&, Unique_Node_List&)+0x1f14
V  [libjvm.dylib+0x3dda14]  ConnectionGraph::compute_escape()+0x192c
V  [libjvm.dylib+0x3dc018]  ConnectionGraph::do_analysis(Compile*, PhaseIterGVN*)+0xbc
V  [libjvm.dylib+0x2ec1c4]  Compile::Optimize()+0x77c
```

## Upstream history (GitHub mirrors; not verified by building a patched JDK)

Introduced by JDK 24 build 18 (see JDK-8399085, linked to JDK-8334060).

The fix is in JDK 27 and is **not identified**. Changes found in jdk27u and not found in jdk25u by a GitHub commit search
(`gh api search/commits` on openjdk/jdk25u, jdk26u, jdk27u), possibly related:

- **JDK-8327963** "C2: fix construction of memory graph around Initialize node to prevent incorrect execution if
  allocation is removed" — mainline `e6546683a8` (2025-11-04). Found in jdk26u and jdk27u, not found in jdk25u.
  **26.0.2.1 contains it and still gives a wrong result with `Repro`, so it is not sufficient on its own.**
- **JDK-8375442** "C2: Notify nodes that inspect the graph deeply of changes far away during IGVN" — mainline
  `3f6271b2b9` (2026-04-01). Found in jdk27u only. Described in the 25u backport discussion as the fix for a `find_inst_mem()`
  crash introduced by JDK-8327963, which matches the `ReproCrash26` crash on 26.
- **JDK-8370416** "C2: Optimizing away arraycopy leads to wrong execution" — mainline `f31421266f` (2026-04-07). Found
  in jdk27u only. `new ArrayList<>(Collection)` copies an array (`toArray` / `Arrays.copyOf`).
- 25u backport of JDK-8327963: openjdk/jdk25u-dev#612, then #623 (with prerequisites incl. JDK-8360031 and JDK-8375442).
  #623 was closed automatically for inactivity on 2026-10-30.

## Impact in production (Linux x86_64, JDK 25.0.4.1)

The same shape exists in Microsoft Graph SDK for Java (`graph-core` 3.6.6, `UploadSliceRequestBuilder.put`) with Kiota
1.9.3 (`RequestInformation.setResponseHandler` → `new ArrayList<>(Arrays.asList(handlerOption))`, `addRequestOptions`
loops over it). Once C2 compiles a method containing `put`, `NativeResponseHandler.getValue()` returns `null` although
`sendPrimitive` has stored the response, and every chunked upload fails with a `NullPointerException` until the JVM
restarts. The step-1 reproducer ([`reduction/Step1.java`](reduction/Step1.java), the real SDK jars without network,
one thread) on Linux x86_64 (emulated):
JDK 25.0.5.1 fails 5/5, JDK 21.0.13.1 passes 5/5, JDK 25.0.5.1 with the workaround below passes 5/5 (300 000 uploads each).

- The application never failed under JDK 21 (five JVMs went past the call count at which C2 compiles `put`).
- Under JDK 25, the two JVMs that went past that count both failed.
- Workaround: `-XX:CompileCommand=exclude,com.microsoft.graph.core.requests.upload.UploadSliceRequestBuilder::put`.
  Validated locally (macOS and Linux x86_64, step-1 reproducer); in production since 2026-11-20, no failure since, but
  the production JVMs have not yet reached the call count at which the problem used to appear.

## Request

Fix the wrong result in JDK 25u (and 26u). The fix in JDK 27 is not identified; the changes above are candidates.
JDK 26u also crashes on `ReproCrash26`.

## Reduction history

[`reduction/NOTES.md`](reduction/NOTES.md): how these files were reduced from the real SDK code (step 1:
[`reduction/Step1.java`](reduction/Step1.java)), each step checked with [`reduction/oracle.sh`](reduction/oracle.sh).
