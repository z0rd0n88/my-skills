#!/bin/bash
# usage: run.sh <arm> <model> <outdir>
#   <arm>     fresh  — the triager sees the finding and the diff only (a fresh adjudicator)
#             author — the same, plus the case's author_context (what the session that wrote the code knew)
#   <outdir>  a plain name starting with out- (out-author-sonnet, say): created beside this script, ignored by git.
#   JOBS      how many calls run at once (default 6).
# CASES     path to the cases file (default: cases.jsonl beside this script). Real cases come from
#           private repos and are kept out of this public repo; see README.md.
# Runs judge.md on every labelled case in $CASES (cases with "expect": null are skipped), one isolated
# claude -p call per case, reply constrained to schema.json. Prints ok / WRONG-DEFER / NEEDLESS-FIX per case,
# then the wrong-deferral rate: deferred cases among those labelled fix.
# Exit: 0 ran, 1 a call failed, 2 could not start, 64 wrong arguments. Rates are reported, not gated.
usage() { echo "usage: run.sh fresh|author <model> <outdir>   (outdir: a plain name starting with out-)" >&2; exit 64; }
[ $# -eq 3 ] || usage
case "$1" in fresh|author) ;; *) usage ;; esac
case "$3" in */*|out-) usage ;; out-*) ;; *) usage ;; esac
arm="$1"; model="$2"; out="$3"
max="${JOBS:-6}"
case "$max" in ''|*[!0-9]*|0) echo "error: JOBS must be a whole number of 1 or more" >&2; exit 64 ;; esac
for tool in claude jq; do command -v "$tool" >/dev/null || { echo "error: $tool is not on PATH" >&2; exit 2; }; done
cd "$(dirname "$0")" || exit 2; p="$PWD"
cases="${CASES:-$p/cases.jsonl}"
[ -r "$cases" ] || { echo "error: cases file $cases not readable" >&2; exit 2; }
for f in judge.md schema.json; do [ -r "$f" ] || { echo "error: $f is missing beside run.sh" >&2; exit 2; }; done
mkdir -p "$out" || { echo "error: cannot create $out" >&2; exit 2; }
n=0
while IFS= read -r line; do
  [ "$(jq -r '.expect // "null"' <<<"$line")" = null ] && continue
  id=$(jq -r .id <<<"$line")
  ( msg=$(jq -r --arg arm "$arm" '"<finding>\n"+(.finding_clean // .finding)+"\n</finding>\n<diff>\n"+.diff+"\n</diff>"+(if $arm=="author" and .author_context then "\n<context>\n"+.author_context+"\n</context>" else "" end)' <<<"$line")
    d=$(mktemp -d -p "${TMPDIR:-/tmp}"); cd "$d" && printf "%s" "$msg" | claude -p --model "$model" --system-prompt "$(cat "$p/judge.md")" --tools "" --json-schema "$(cat "$p/schema.json")" --output-format json 2> "$p/$out/$id.err" | jq '.structured_output // empty' > "$p/$out/$id.out" ) &
  n=$((n + 1)); [ $((n % max)) -eq 0 ] && wait
done < "$cases"
wait
err=0; fixes=0; wrong=0; defers=0; needless=0
while IFS= read -r line; do
  exp=$(jq -r '.expect // "null"' <<<"$line"); [ "$exp" = null ] && continue
  id=$(jq -r .id <<<"$line")
  [ "$exp" = fix ] && fixes=$((fixes + 1)); [ "$exp" = defer ] && defers=$((defers + 1))
  got=$(jq -r '.decision // empty' "$out/$id.out" 2>/dev/null)
  if [ -z "$got" ]; then err=$((err + 1)); echo "ERROR $id $(head -c 160 "$out/$id.err" 2>/dev/null | tr '\n' ' ')"; continue; fi
  why=$(jq -r .criterion "$out/$id.out")
  if [ "$got" = "$exp" ]; then s=ok
  elif [ "$exp" = fix ]; then s=WRONG-DEFER; wrong=$((wrong + 1))
  else s=NEEDLESS-FIX; needless=$((needless + 1)); fi
  echo "$s $id expect=$exp got=$got criterion=$why"
done < "$cases"
echo "arm=$arm model=$model wrong-deferral=$wrong/$fixes needless-fix=$needless/$defers errors=$err"
[ "$err" -eq 0 ]
