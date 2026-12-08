#!/bin/bash
# Paste this as a cloud environment's Setup script (claude.ai/code -> environment settings ->
# Setup script). It runs cloud/setup.sh from this repo, so the environment never needs a new
# upload. Set ref to a commit SHA to pin what runs. Add environment-specific steps below it.
# A failed fetch must not stop the session from starting.
ref=main
f=$(mktemp) \
  && curl -fsSL --retry 2 -o "$f" "https://raw.githubusercontent.com/z0rd0n88/my-skills/$ref/cloud/setup.sh" \
  && bash "$f" \
  || echo "cloud-setup: could not fetch or run my-skills cloud/setup.sh at $ref" >&2
