#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

requirements="${1:-requirements_test.txt}"
python="${PYTHON:-python3}"

"${python}" -m pip install -r "${requirements}"

constraints="$("${python}" -c 'import pathlib, homeassistant; print(pathlib.Path(homeassistant.__file__).parent / "package_constraints.txt")')"

if [ "${requirements}" = "requirements_test.txt" ]; then
    "${python}" -m pip install -r "${requirements}" -c "${constraints}"
fi
