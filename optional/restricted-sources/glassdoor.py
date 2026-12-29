#!/usr/bin/env python3
"""The script reader for Glassdoor. The search of the system runs this file as a command.

Commands: glassdoor.py search PACK DAYS   one status line as JSON, then one line for each job
          glassdoor.py page URL           always exit 3: this reader reads no page of one job

The reader itself, its rules and the eight conditions are in script_reader.py.
Test: python3 optional/restricted-sources/test_script_reader.py
"""
import os
import sys

sys.dont_write_bytecode = True  # a command writes nothing in this folder
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_reader  # noqa: E402

SOURCE = "glassdoor"

if __name__ == "__main__":
    sys.exit(script_reader.main(SOURCE, sys.argv[1:]))
