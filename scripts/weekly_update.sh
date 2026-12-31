#!/usr/bin/env bash

set -euo pipefail

cd "$(dirname "$0")/.."

work="$(mktemp -d)"

check() {
    local name="$1" python="$2" requirements="$3"
    "${python}" -m venv --clear "${work}/${name}" || return 1
    PYTHON="${work}/${name}/bin/python" scripts/install_tests.sh "${requirements}" > "${work}/${name}.log" 2>&1 \
        || { tail -n 30 "${work}/${name}.log"; return 1; }
    "${work}/${name}/bin/python" -m pytest -q
}

check_all() {
    check oldest "${PYTHON_OLDEST}" tests/requirements_min.txt \
        && check latest "${PYTHON_LATEST}" requirements_test.txt \
        && "${work}/latest/bin/python" -m ruff check . \
        && "${work}/latest/bin/python" -m ruff format . --check
}

report() {
    echo "$1"
    echo "- $1" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
}

pulls="$(gh pr list --base develop --author "app/dependabot" --state open --limit 50 \
    --json number,headRefName,title --jq 'sort_by(.number)[] | "\(.number) \(.headRefName) \(.title)"')"

while read -r number branch title; do
    [ -n "${number}" ] || continue
    before="$(git rev-parse HEAD)"
    git fetch -q origin "${branch}"
    if ! git merge --no-ff -m "Merge pull request #${number} from ${GITHUB_REPOSITORY_OWNER}/${branch}" -m "${title}" FETCH_HEAD; then
        git merge --abort
        report "#${number} skipped: it conflicts with develop"
        continue
    fi
    if ! check_all < /dev/null; then
        git reset -q --hard "${before}"
        report "#${number} skipped: the checks fail"
        continue
    fi
    if ! git push origin HEAD:develop; then
        git reset -q --hard "${before}"
        report "#${number} skipped: the push was rejected"
        continue
    fi
    report "#${number} merged"
done <<< "${pulls}"

check_all
