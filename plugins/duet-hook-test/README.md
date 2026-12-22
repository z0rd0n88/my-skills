# duet-hook-test

Throwaway spike. Question: can a hook in a claude.ai plugin block a message Claude sends in Claude Duet?

One `PreToolUse` hook matches `mcp__hearthbot__post_message` and blocks a message only when its text contains `HOOK-TEST-BLOCK`. Any other message is sent, and so is every message if the hook fails.

It is not listed in `.claude-plugin/marketplace.json`, so merging this folder installs nothing. It lives in its own folder because the four listed plugins use the repo root as their source: a root `hooks/` folder would load in all of them.

Local test: `bash test.sh`

Delete this folder once the question is answered.
