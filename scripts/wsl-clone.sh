#!/usr/bin/env bash
set -euo pipefail
export GIT_SSH_COMMAND="ssh -i $HOME/.ssh/id_rsa_github -o StrictHostKeyChecking=accept-new -o IdentitiesOnly=yes"
DEST="$HOME/projects/extract_doc_v20"
mkdir -p "$HOME/projects"
rm -rf "$DEST"
git clone --branch extract_doc_v20 --single-branch git@github.com:superLango/document-parser-rag-system.git "$DEST"
git -C "$DEST" status --short --branch
