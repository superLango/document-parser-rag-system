#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/projects/extract_doc_v20"
git config core.sshCommand "ssh -i $HOME/.ssh/id_rsa_github -o StrictHostKeyChecking=accept-new -o IdentitiesOnly=yes"
git pull --ff-only
git log --oneline -2
git status --short --branch
