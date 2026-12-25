#!/bin/sh
# All tests. Needs Python 3.11 or newer with pytest and jsonschema. No network.
set -eu
cd "$(dirname "$0")/.."
python3 script/generate.py --check
python3 script/validate.py
python3 -m pytest -q -p no:cacheprovider test/unit
