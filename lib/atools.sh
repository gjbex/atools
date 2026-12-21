#!/usr/bin/env bash
# Shared by the command wrappers and the body reducer. Each wrapper
# resolves its own path so symlinks and module overrides work together.
export OMP_NUM_THREADS=1
: "${prefix:?missing atools installation path}"
config="$prefix/conf/atools_python.sh"
unset PYTHON
# Generated at configure time.
# shellcheck source=/dev/null
if ! source "$config"; then
    printf 'atools: cannot load %s\n' "$config" >&2
    exit 1
fi
if [[ -z ${PYTHON:-} || ! -f $PYTHON || ! -x $PYTHON ]]; then
    printf 'atools: invalid PYTHON in %s: %s\n' "$config" "${PYTHON:-unset}" >&2
    exit 1
fi

run_atools() {
    local command=$1
    shift
    export VSC_MODULE_DEPENDENCIES_DIR="${VSC_MODULE_DEPENDENCIES_DIR:-$prefix}"
    local defaults="$VSC_MODULE_DEPENDENCIES_DIR/lib"
    local scripts="${VSC_MODULE_DEPENDENCIES_SCRIPTS_DIR:-$defaults}"
    local library="${VSC_MODULE_DEPENDENCIES_LIB_DIR:-$defaults}"
    export PYTHONPATH="$library:$scripts${PYTHONPATH:+:$PYTHONPATH}"
    exec "$PYTHON" "$scripts/$command" "$@"
}
