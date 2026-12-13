class ListingRefSlugConverter:
    """Matches ZS-1042 or ZS-1042-3-bedroom-house-borrowdale."""

    regex = r"ZS-\d+(?:-[-\w]*)?"

    def to_python(self, value):
        return value

    def to_url(self, value):
        return value
