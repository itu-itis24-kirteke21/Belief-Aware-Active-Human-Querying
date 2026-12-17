"""python -m demo: compute the presets' traces into demo/.cache before a talk.

Run from the repository root with PYTHONPATH set to "src" and "." (see
demo/README.md). It takes a few minutes; afterwards the presets open at once.
"""

from demo.trace import warm

if __name__ == "__main__":
    warm()
