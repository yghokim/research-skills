#!/usr/bin/env bash
set -eu
cp -R "$(dirname "$0")/files/." .
cd paper && git init -q && git add -A && git -c user.name=test -c user.email=test@example.org commit -qm "initial" && cd ..
