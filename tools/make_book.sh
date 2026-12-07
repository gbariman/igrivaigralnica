#!/bin/sh
# Build the printable book PDF. Optional arguments: section keys (igralnica prvi-koraki telovadnica delavnica).
cd "$(dirname "$0")/.." && DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib exec .venv/bin/python tools/make_book.py "$@"
