# Contributing

Thanks for helping. Small, focused changes are easiest to review.

1. Open an issue first for anything bigger than a fix, so we can agree on the shape.
2. Write a failing test, make it pass, keep `python -m pytest` green (install `pytest`; ffmpeg is needed for
   the render tests).
3. Keep the dependencies at numpy and Pillow. Optional extras (like whisper) must stay optional.
4. Do not add images you did not make or cannot licence under MIT. The example mascot is drawn by code.
5. New language rules go in `maskot/rules/<code>.py` with tests that pin a few words.

By contributing you agree that your work is released under the MIT licence.
