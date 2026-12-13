LISTING_PREFIX, LISTING_OFFSET = "ZS-", 1000
ENQUIRY_PREFIX, ENQUIRY_OFFSET = "EQ-", 2000
REPORT_PREFIX, REPORT_OFFSET = "RP-", 3000
REQUEST_PREFIX, REQUEST_OFFSET = "CR-", 4000


def make_reference(prefix, pk, offset):
    return f"{prefix}{pk + offset}"
