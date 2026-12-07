#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (C) 2026 unlucio and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# This plugin's own gate: it must pass from this repo's root, with no sibling repo cloned
# (the shared tooling comes from npm). Exits non-zero on any failure.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# The shared gate helpers and the detectors that enforce a workspace-wide rule come from the
# @bespok3d/tooling dev dependency pinned in package.json. This is the only line that knows where they are.
B3D_TOOLING="${B3D_TOOLING:-$(cd "$REPO_ROOT" && npx --no-install b3d-tooling-path 2> /dev/null)}"
if [ ! -f "$B3D_TOOLING/gate-lib.sh" ]; then
    echo "The shared gate helpers are missing: @bespok3d/tooling is not installed." >&2
    echo "Run this once from the repo root, then try again:" >&2
    echo "  npm ci" >&2
    echo "See CONTRIBUTING.md for the full environment setup." >&2
    exit 1
fi

# shellcheck source=/dev/null
. "$B3D_TOOLING/gate-lib.sh"

cd "$REPO_ROOT" || exit 1

PLUGIN_DIR="$REPO_ROOT/spoolman"
SPOOL_EXTRAS="files/klipper/klippy/extras/spoolman"

echo ""
echo "spoolman-klipper-helper gate"

b3d_python_tools

run_check "pytest"  pytest_in_dir "$PLUGIN_DIR" tests
run_check "ruff"    ruff_in_dir "$PLUGIN_DIR" files tests tests_invitro
# The moonraker proxy imports moonraker itself, so it is ruff-only; the pure modules carry the type
# coverage.
run_check "mypy"    mypy_in_dir "$PLUGIN_DIR" "$SPOOL_EXTRAS/logs.py" "$SPOOL_EXTRAS/u1_device.py"
run_check "ui-module" node --test "$PLUGIN_DIR/tests/ui-module.test.mjs"

release_trigger_check "$REPO_ROOT"
manifest_origin_check "$REPO_ROOT"
workflow_pinning_check "$REPO_ROOT"
em_dash_check "$REPO_ROOT"
shellcheck_repo "$REPO_ROOT"

gate_summary || exit 1
