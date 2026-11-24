#!/bin/bash
# Runs the unit/API tests. Never touches ~/.touchflex or MTMR's real files.
# Set TOUCHFLEX_MTMR_PARSE_REAL=/path/to/mtmr-parse to also run MTMR's own
# parser (build it with tools/build-mtmr-validator.sh).
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=".:tests" exec python3 -W error::ResourceWarning -m unittest discover -s tests "$@"
