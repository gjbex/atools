"""Shared functionality for the atools commands."""

try:
    from ._version import __version__  # type: ignore[import-not-found]
except ModuleNotFoundError:
    # Source tests run before configure. Installed commands always use the
    # generated module and never need Autotools or a source tree.
    import re
    from pathlib import Path

    def _source_version() -> str:
        source = Path(__file__).resolve().parents[3] / 'configure.ac'
        match = re.search(r'^AC_INIT\(\[atools\],\s*\[([^]]+)\]',
                          source.read_text(), re.MULTILINE)
        if not match:
            raise RuntimeError(f'Cannot determine atools version from {source}')
        return match.group(1)

    __version__ = _source_version()
