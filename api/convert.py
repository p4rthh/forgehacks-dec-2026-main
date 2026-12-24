"""Turn one uploaded picture into a JPEG the readers take, then exit.

The check service runs this with a time limit, so a picture that hangs or crashes a
decoder ends this process and not the service.

Handles HEIC and HEIF (iPhone), WebP, GIF, a phone JPEG with a second picture inside, and any
picture over the reading size.

Usage: python -m api.convert < picture > picture.jpg
On refusal it prints {"error": <code>} and exits with REFUSED.
"""

import io
import json
import math
import sys

from PIL import Image, ImageOps

from api.check_server import MAX_INPUT_PIXELS, MAX_PAGE_PIXELS
from reader.preprocess import MAX_SIDE_PIXELS

REFUSED = 3
# A JPEG with a second picture is opened as "JPEG" too.
FORMATS = ["JPEG", "PNG", "WEBP", "GIF", "HEIF"]


class Refused(Exception):
    pass


def convert(contents: bytes) -> bytes:
    from pillow_heif import register_heif_opener

    # Only the picture itself: no thumbnails, depth maps or other extras a HEIC file may carry.
    register_heif_opener(thumbnails=False, depth_images=False, aux_images=False, decode_threads=1)
    try:
        with Image.open(io.BytesIO(contents), formats=FORMATS) as image:
            # The size is known from the header, before anything is decoded.
            if image.width < 1 or image.height < 1:
                raise Refused("invalid_image")
            if image.width * image.height > MAX_INPUT_PIXELS:
                raise Refused("image_size_limit")
            # A moving picture has no one page. A phone's HEIC or MPO has its main picture first.
            if image.format in ("GIF", "WEBP", "PNG") and getattr(image, "n_frames", 1) != 1:
                raise Refused("unsupported_file_type")
            scale = min(1.0, math.sqrt(MAX_PAGE_PIXELS / (image.width * image.height)))
            size = (int(image.width * scale), int(image.height * scale))
            # A strip so long and thin that it cannot be made smaller and still be a picture.
            if min(size) < 1 or max(size) > MAX_SIDE_PIXELS:
                raise Refused("image_size_limit")
            # In place, so there is never a second full-size copy.
            ImageOps.exif_transpose(image, in_place=True)
            if (image.width > image.height) != (size[0] > size[1]):
                size = (size[1], size[0])
            result = image.resize(size, Image.Resampling.LANCZOS) if scale < 1 else image
            if result.has_transparency_data:
                # What shows through is white paper, not black.
                layered = result.convert("RGBA")
                result = Image.new("RGB", layered.size, "white")
                result.paste(layered, mask=layered.getchannel("A"))
            buffer = io.BytesIO()
            # High quality, so small text keeps its edges.
            result.convert("RGB").save(buffer, format="JPEG", quality=92)
    except Image.DecompressionBombError:
        raise Refused("image_size_limit") from None
    except (OSError, ValueError, SyntaxError, EOFError, RuntimeError):
        raise Refused("invalid_image") from None
    return buffer.getvalue()


def main() -> None:
    try:
        result = convert(sys.stdin.buffer.read())
    except Refused as error:
        print(json.dumps({"error": str(error)}))
        sys.exit(REFUSED)
    sys.stdout.buffer.write(result)


if __name__ == "__main__":
    main()
