from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import ListingImage


@receiver(post_delete, sender=ListingImage)
def delete_image_files(sender, instance, **kwargs):
    """Remove the three files when an image row is deleted (also covers purge_demo and retention)."""
    for field in (instance.image_large, instance.image_medium, instance.image_thumb):
        if field and field.name:
            field.storage.delete(field.name)
