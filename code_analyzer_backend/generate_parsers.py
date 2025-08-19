"""Script to generate ANTLR parsers from grammar files.

This is a placeholder — fill with actual generation commands using the
ANTLR toolchain.
"""

import os

GRAMMAR_DIR = os.path.join(os.path.dirname(__file__), "grammars")


def main():
    print("Run ANTLR generation tool for each .g4 file in:", GRAMMAR_DIR)


if __name__ == "__main__":
    main()
