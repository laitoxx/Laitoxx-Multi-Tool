import sys

if not (3, 11) <= sys.version_info[:2] < (3, 15):
    raise RuntimeError("Laitoxx requires Python 3.11 through 3.14.")

__version__ = "3.0.0"

__all__ = ["__version__"]
