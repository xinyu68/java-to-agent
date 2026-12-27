import tomllib
from importlib.metadata import version

project_text = """
[project]
requires-python = ">=3.12,<3.13"
dependencies = ["httpx>=0.28,<0.29"]
"""

lock_text = """
[[package]]
name = "httpx"
version = "0.28.1"
"""

project = tomllib.loads(project_text)["project"]
lock = tomllib.loads(lock_text)
package = lock["package"][0]
installed = version("httpx")

print(project["requires-python"])
print(project["dependencies"][0])
print(package["version"])
print(installed)
print(installed == package["version"])
