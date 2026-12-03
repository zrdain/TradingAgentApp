#!/bin/bash
# Run the trader without Python bytecode caching

set -e

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
venv_dir="$script_dir/.venv"

if ! system="$(uname -s)"; then
    printf 'Could not detect the operating system.\n' >&2
    exit 1
fi

case "$system" in
    MINGW*|MSYS*|CYGWIN*)
        if [[ -x "$venv_dir/Scripts/python.exe" || ! -x "$venv_dir/bin/python" ]]; then
            python="$venv_dir/Scripts/python.exe"
        else
            python="$venv_dir/bin/python"
        fi
        ;;
    *)
        python="$venv_dir/bin/python"
        ;;
esac

if [[ ! -x "$python" ]]; then
    printf 'Virtual environment interpreter not found or not executable: %s\n' "$python" >&2
    printf 'Create a .venv for this operating system and install requirements.txt; see README.md.\n' >&2
    exit 1
fi

export VIRTUAL_ENV="$venv_dir"
export PATH="${python%/*}:$PATH"
unset PYTHONHOME
export PYTHONDONTWRITEBYTECODE=1
cd "$script_dir"
exec "$python" main.py "$@"
