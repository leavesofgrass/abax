#!/usr/bin/env bash
# The Linux check. Runs inside the image from Dockerfile.dev, with the project
# folder mounted read-only at /src. See docs/linux-check.md.
#
#   linux-check.sh                      all four steps
#   linux-check.sh tests/test_clipboard.py
#                                       only pytest, with these arguments
#
# A failed step does not stop the next one. The exit code is 1 if any failed.
set -uo pipefail

src=/src
work=/tmp/abax
workers=4
summary=()
failed=0

# Work on a copy, so the mount stays read-only and nothing is left in it.
# Leaves out git data, agent files, environments and old build output.
copy_source() {
    mkdir -p "$work" || return 1
    tar -C "$src" --anchored \
        --exclude=./.git --exclude=./.claude --exclude=./.venv --exclude=./venv \
        --exclude=./build --exclude=./dist --exclude=./site --exclude=./_stage \
        --exclude=./abax.pyz \
        -cf - . | tar -C "$work" --no-same-permissions -xf -
}

run_step() {
    local name=$1 code word=Pass start=$SECONDS
    shift
    echo
    echo "Step: $name"
    "$@"
    code=$?
    if [ "$code" -ne 0 ]; then
        word=Fail
        failed=$((failed + 1))
    fi
    summary+=("$word: $name, exit code $code")
    echo "$word: $name, exit code $code, $((SECONDS - start)) seconds"
}

run_tests() {
    python -m pytest -q -n "$workers" --timeout=300 -p no:cacheprovider "$@"
}

all_tests() {
    run_tests \
        --ignore=tests/test_sandbox.py \
        --ignore=tests/test_sandbox_windows.py \
        --ignore=tests/test_sandbox_gate.py
}

build_zipapp() {
    python make_pyz.py && python abax.pyz --version
}

if ! copy_source || ! cd "$work"; then
    echo "Fail: could not copy the project"
    exit 1
fi

if [ "$#" -gt 0 ]; then
    scope="chosen tests only"
    run_step tests run_tests "$@"
else
    scope="full Linux check"
    run_step lint python -m ruff check --no-cache .
    run_step tests all_tests
    # The variable turns off the theme's boxed, colored notice.
    run_step docs env NO_MKDOCS_2_WARNING=1 python -m mkdocs build --strict --site-dir /tmp/site
    run_step zipapp build_zipapp
fi

echo
if [ "$failed" -eq 0 ]; then
    echo "Pass: $scope"
else
    echo "Fail: $scope, $failed failed"
fi
printf '%s\n' "${summary[@]}"
[ "$failed" -eq 0 ]
