"""Save the image of every published badge into a folder.

Usage:

    OBF_CLIENT_ID=... OBF_CLIENT_SECRET=... uv run examples/download_badge_images.py images/

Each file is named after the badge id, with the extension of the image type
(``.png`` or ``.svg``).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from openbadgefactory import Client


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download your badge images.")
    parser.add_argument("folder", type=Path, help="where to save the images")
    args = parser.parse_args(argv)

    folder: Path = args.folder
    folder.mkdir(parents=True, exist_ok=True)

    with Client.from_env() as obf:
        for badge in obf.badges.iter():
            image = obf.badges.download_image(badge.id)
            path = folder / f"{badge.id}{image.extension}"
            path.write_bytes(image.content)
            print(f"{path}  ({len(image.content)} bytes, {image.media_type})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
