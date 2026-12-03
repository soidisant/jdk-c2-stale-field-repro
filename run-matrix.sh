#!/usr/bin/env bash
# Runs the three reproducers 5 times each with one JDK and prints a Markdown table.
#
#   ./run-matrix.sh [javac used to compile with --release 8] [java under test]
#   ./run-matrix.sh "$JAVA_HOME_21/bin/javac" "$JAVA_HOME_25/bin/java"
#
# Exit code of each run: 0 = correct, 97 = wrong result, 134 = JVM crash, anything else is reported as is.
# Also writes work/results-<java.runtime.version>.tsv (one line per reproducer and option) for the summary job.
set -u
JAVAC=${1:-javac}
JAVA=${2:-java}
RUNS=${RUNS:-5}
cd "$(dirname "$0")"
rm -rf work && mkdir -p work

# Each file declares its own Holder/Request classes: compile them separately.
for class in Repro ReproCrash26 ReproNoString; do
  "$JAVAC" --release 8 -Xlint:-options -d "work/classes-$class" "$class.java" || exit 1
done

version=$("$JAVA" -XshowSettings:properties -version 2>&1 | sed -n 's/^ *java.runtime.version = //p')
arch=$("$JAVA" -XshowSettings:properties -version 2>&1 | sed -n 's/^ *os.arch = //p')
results="work/results-$version.tsv"
printf "jdk\tos\tarch\tclass\toptions\truns\twrong\tcrash\tother\n" > "$results"

echo "### $version ($(uname -s) $arch)"
echo
echo "| Reproducer | JVM options | Wrong result | Crash | Other exit codes |"
echo "|---|---|---|---|---|"

run() { # <class> [jvm options...]
  local class=$1; shift
  local wrong=0 crash=0 other=""
  for i in $(seq 1 "$RUNS"); do
    mkdir -p "work/$class-$i"
    (cd "work/$class-$i" && "$JAVA" "$@" -cp "../classes-$class" "$class" > output.txt 2>&1)
    local code=$?
    case $code in
      0) ;;
      97) wrong=$((wrong + 1)) ;;
      134) crash=$((crash + 1)) ;;
      *) other="$other $code" ;;
    esac
  done
  echo "| \`$class\` | \`${*:-(none)}\` | $wrong/$RUNS | $crash/$RUNS | ${other:--} |"
  printf "%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n" "$version" "$(uname -s)" "$arch" "$class" "${*:-}" "$RUNS" "$wrong" "$crash" "${other# }" >> "$results"
}

for class in Repro ReproCrash26 ReproNoString; do
  run "$class"
  run "$class" -XX:-EliminateAllocations
  run "$class" -XX:-DoEscapeAnalysis
done
echo
