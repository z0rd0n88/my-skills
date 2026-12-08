#!/bin/bash
# Generic setup for a Claude cloud environment. The one source: an environment's Setup script is
# cloud/loader.sh, which fetches this file and runs it, so edit here and never in the environment.
#
# It runs as root before Claude Code launches, and the result is cached: a change here reaches
# new sessions when the cache is rebuilt (the environment's script or allowed hosts change, or
# after about 7 days). Every step is a convenience, so a failed step warns and the session
# still starts. No secrets in this file; the repo is public.
set -u
mkdir -p "$HOME/.claude"
log="$HOME/.claude/cloud-setup.log"

main() {
  echo "cloud-setup: start $(date -u +%FT%TZ)"

  # Auto-compact off. Merged into the user settings so entries already there stay.
  python3 -I - "$HOME/.claude/settings.json" <<'PY' || echo "cloud-setup: WARN could not turn auto-compact off"
import json, os, sys
path = sys.argv[1]
settings = {}
if os.path.exists(path) and os.path.getsize(path):
    with open(path) as f:
        settings = json.load(f)
settings["autoCompactEnabled"] = False
with open(path + ".tmp", "w") as f:
    json.dump(settings, f, indent=2)
    f.write("\n")
os.replace(path + ".tmp", path)
print("cloud-setup: auto-compact off")
PY

  # Tracer-bullet probe: what a setup script can see and reach. The plugin, reply-style and
  # prompt-enhancer steps are built from these answers; delete this block once they are in.
  echo "probe: user=$(id -un) pwd=$PWD"
  echo "probe: here: $(ls -A | head -20 | tr '\n' ' ')"
  echo "probe: checkouts: $(ls -d ./*/.git /home/*/*/.git 2>/dev/null | head -10 | tr '\n' ' ')"
  echo "probe: claude=$(command -v claude || echo missing) CLAUDE_CODE_REMOTE=${CLAUDE_CODE_REMOTE:-unset}"
  if timeout 30 git ls-remote https://github.com/z0rd0n88/z0rd0nlander HEAD >/dev/null 2>&1; then
    echo "probe: unattached public repo over git: reachable"
  else
    echo "probe: unattached public repo over git: blocked (rc=$?)"
  fi
  echo "cloud-setup: done"
}
main 2>&1 | tee -a "$log"
