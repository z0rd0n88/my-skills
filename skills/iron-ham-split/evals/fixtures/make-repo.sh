#!/usr/bin/env bash
# Build the eval fixture: a repo at $1 with a bare "origin" beside it, `main` pushed,
# and branch feature/auth checked out. feature/auth adds a model file and a routes
# file, and changes app/registry.py in two hunks: one belongs with the model, one
# with the routes.
set -euo pipefail
DEST=${1:?usage: make-repo.sh <dest-dir>}
mkdir -p "$DEST"; DEST=$(cd "$DEST" && pwd)
git init -q --bare "$DEST.origin.git"
cd "$DEST"
git init -q -b main
git config user.email eval@example.com; git config user.name eval
mkdir -p app
{
  echo "# registry"
  echo "MODELS = ["
  echo "]"
  for i in $(seq 1 12); do echo "# padding $i"; done
  echo "ROUTES = ["
  echo "]"
} > app/registry.py
echo "# demo app" > README.md
git add app/registry.py README.md
git commit -qm "initial"
git remote add origin "$DEST.origin.git"
git push -q -u origin main
git checkout -qb feature/auth
mkdir -p app/models app/api
printf 'class User:\n    pass\n' > app/models/user.py
printf 'def login():\n    return "ok"\n' > app/api/routes.py
sed -i 's/^MODELS = \[$/MODELS = [\n    "User",/; s/^ROUTES = \[$/ROUTES = [\n    "login",/' app/registry.py
git add app/models/user.py app/api/routes.py app/registry.py
git commit -qm "add user model and login route"
