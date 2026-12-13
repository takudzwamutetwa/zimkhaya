"""Image pipeline (document 05, section 4). Nothing of the original upload is stored."""
import hashlib
import struct
import uuid
import zlib
from dataclasses import dataclass
from io import BytesIO

from django.conf import settings
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
RENDITIONS = (("large", 1600), ("medium", 800), ("thumb", 400))
QUALITY = 78
HEIC_HELP = (
    "Please use JPG, PNG or WebP. On iPhone, choose Most Compatible in camera settings "
    "or share the photo as JPG."
)


class ImageRejected(Exception):
    """Raised with a plain-language message the lister can read."""


@dataclass
class ProcessedImage:
    large: bytes
    medium: bytes
    thumb: bytes
    checksum: str


def process_image(fileobj, name="photo"):
    max_bytes = settings.IMAGE_MAX_BYTES
    data = fileobj.read(max_bytes + 1)
    if not data:
        raise ImageRejected(f"{name} is empty.")
    if len(data) > max_bytes:
        raise ImageRejected(f"{name} is larger than {max_bytes // (1024 * 1024)} MB.")

    checksum = hashlib.sha256(data).hexdigest()
    try:
        probe = Image.open(BytesIO(data))
        image_format = probe.format
        width, height = probe.size
        if image_format not in ALLOWED_FORMATS:
            raise ImageRejected(f"{name} is not a supported photo type. {HEIC_HELP}")
        if width * height > settings.IMAGE_MAX_PIXELS:
            raise ImageRejected(f"{name} is too large in pixels. Please use a smaller photo.")
        probe.verify()  # verify() invalidates the object, so reopen
        image = Image.open(BytesIO(data))
        image = ImageOps.exif_transpose(image)
        image.load()
    except ImageRejected:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError, struct.error, zlib.error, Image.DecompressionBombError):
        raise ImageRejected(f"{name} could not be read as a photo. {HEIC_HELP}") from None

    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))
        image = background
    else:
        image = image.convert("RGB")

    outputs = {}
    for label, edge in RENDITIONS:
        copy = image.copy()
        copy.thumbnail((edge, edge), Image.LANCZOS)  # never enlarges
        buffer = BytesIO()
        copy.save(buffer, "JPEG", quality=QUALITY, optimize=True, progressive=True)  # no EXIF is passed on
        outputs[label] = buffer.getvalue()
    return ProcessedImage(checksum=checksum, **outputs)


def attach_image(listing, processed, sort_order=0):
    """Create a ListingImage from a ProcessedImage with random file names."""
    from .models import ListingImage

    token = uuid.uuid4().hex
    record = ListingImage(listing=listing, sort_order=sort_order, checksum=processed.checksum)
    record.image_large.save(f"{token}-l.jpg", ContentFile(processed.large), save=False)
    record.image_medium.save(f"{token}-m.jpg", ContentFile(processed.medium), save=False)
    record.image_thumb.save(f"{token}-t.jpg", ContentFile(processed.thumb), save=False)
    record.save()
    return record
