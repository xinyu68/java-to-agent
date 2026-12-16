import sys
from pathlib import Path

print(sys.version.split()[0])
print(sys.executable)
print(sys.prefix != sys.base_prefix)
print(Path.cwd())
print(Path(__file__).resolve().parent)
