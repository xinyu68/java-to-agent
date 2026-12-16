from importlib.metadata import version

import pydantic
import pydantic_settings

for package, module in [
    ("pydantic", pydantic),
    ("pydantic-settings", pydantic_settings),
]:
    print(package, version(package), module.__file__)
