"""`python -m blender_tools`, with the bpy package."""

import sys

from . import register, unregister
from .agent.command import main

register()
try:
    code = main(sys.argv[1:])
finally:
    unregister()
sys.exit(code)
