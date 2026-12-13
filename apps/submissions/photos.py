from apps.listings.images import ImageRejected, process_image

MAX_PHOTOS = 8


def _label(index, upload):
    name = (getattr(upload, "name", "") or "photo")[:40]
    return f"Photo {index} ({name})"


def process_uploads(files, existing_count=0):
    """Validate and process new uploads. Returns (processed_images, error_messages)."""
    total = existing_count + len(files)
    if total == 0:
        return [], ["Add at least one photo."]
    if total > MAX_PHOTOS:
        return [], [f"You can have up to {MAX_PHOTOS} photos. You have {total}. Please remove {total - MAX_PHOTOS}."]
    processed, errors = [], []
    for index, upload in enumerate(files, start=1):
        try:
            processed.append(process_image(upload, _label(index, upload)))
        except ImageRejected as exc:
            errors.append(str(exc))
    return processed, errors
