#!/usr/bin/python3 -ISB
"""Small launcher for the precompiled driver module."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lulabye_driver

lulabye_driver.entry()
