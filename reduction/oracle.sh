#!/usr/bin/env bash
# Decides whether a candidate reproducer still shows THE bug.
#
#   ./oracle.sh <runs> <java arguments after the JVM options...>
#   javac --release 8 -d out ../Repro.java && ./oracle.sh 5 -cp out Repro
#
# A candidate "is the bug" only if, over <runs> runs each:
#   - JDK 25, default flags             : fails (exit code 97 = stale read) at least once
#   - JDK 25, -XX:-EliminateAllocations : never fails
#   - JDK 21, default flags             : never fails
# Any other non-zero exit code (class version error, crash...) aborts the oracle as INVALID (exit 3).
#
# Which java binaries are used: JAVA25 and JAVA21 (default: SDKMAN layout under $JDKS).
# Extra JVM options for every run: ORACLE_JVM_OPTS="-XX:CompileCommand=..."
# Extra JDKs to report on (not part of the verdict), as directory names under $JDKS: ORACLE_EXTRA_JDKS="27.0.1.1+4-tem"
set -uo pipefail

RUNS=$1
shift
JDKS=${JDKS:-~/.sdkman/candidates/java}  # directory holding one sub-directory per JDK
JDK25=${JAVA25:-$JDKS/25.0.2-tem/bin/java}
JDK21=${JAVA21:-$JDKS/21.0.9-tem/bin/java}
EXTRA_OPTS=(${ORACLE_JVM_OPTS:-})

count_failures() {
  local java=$1
  shift
  local failures=0
  for _ in $(seq 1 "$RUNS"); do
    "$java" ${EXTRA_OPTS[@]+"${EXTRA_OPTS[@]}"} "$@" > /dev/null 2>&1
    local code=$?
    if [ $code -eq 97 ]; then
      failures=$((failures + 1))
    elif [ $code -ne 0 ]; then
      echo "INVALID: unexpected exit code $code from $java $*" >&2
      exit 3
    fi
  done
  echo $failures
}

default25=$(count_failures "$JDK25" "$@") || exit 3
noelim25=$(count_failures "$JDK25" -XX:-EliminateAllocations "$@") || exit 3
default21=$(count_failures "$JDK21" "$@") || exit 3

echo "JDK 25 default                : $default25/$RUNS failed"
echo "JDK 25 -XX:-EliminateAllocations : $noelim25/$RUNS failed"
echo "JDK 21 default                : $default21/$RUNS failed"
for jdk in ${ORACLE_EXTRA_JDKS:-}; do
  extra=$(count_failures "$JDKS/$jdk/bin/java" "$@") || exit 3
  echo "JDK $jdk default : $extra/$RUNS failed"
done

if [ "$default25" -ge 1 ] && [ "$noelim25" -eq 0 ] && [ "$default21" -eq 0 ]; then
  echo "VERDICT: BUG REPRODUCED"
  exit 0
fi
echo "VERDICT: NOT THE BUG"
exit 1
