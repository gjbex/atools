#!/bin/bash

script=$(readlink -f -- "$0") || exit 1
prefix=${script%/*/*}
# shellcheck source=lib/atools.sh
source "$prefix/lib/atools.sh" || exit 1
export PYTHONPATH="$prefix/lib${PYTHONPATH:+:$PYTHONPATH}"
cd -- "$prefix/test" || exit 1
exec "$PYTHON" -m unittest discover -v -p '*_test.py'
