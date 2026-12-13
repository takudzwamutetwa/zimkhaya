AMENITY_GROUP_LABELS = {
    "water": "Water (borehole or council)",
    "power": "Backup power",
    "parking": "Parking",
    "security": "Walled or secure",
}

# (value, label, min, max) - the home page budget select maps to min and max (document 03, section 3)
BUDGETS = [
    ("", "Any budget", None, None),
    ("-100", "Up to US$100", None, 100),
    ("100-200", "US$100 to US$200", 100, 200),
    ("200-300", "US$200 to US$300", 200, 300),
    ("300-500", "US$300 to US$500", 300, 500),
    ("500-", "US$500 and above", 500, None),
]

SORTS = [
    ("new", "Newest first"),
    ("price_asc", "Price: low to high"),
    ("price_desc", "Price: high to low"),
]

SEED_AMENITIES = [
    ("borehole", "Borehole", "droplet", "water", 1),
    ("council_water", "Council water", "droplet", "water", 2),
    ("solar", "Solar or backup power", "zap", "power", 3),
    ("parking", "Parking", "car", "parking", 4),
    ("secure", "Walled or secure", "shield", "security", 5),
    ("wifi", "Wi-Fi", "wifi", "", 6),
    ("fenced_garden", "Garden", "home", "", 7),
    ("prepaid_meter", "Prepaid electricity meter", "zap", "", 8),
]

# Starter list from document 04, section 10. The product owner will correct it.
HARARE_SUBURBS = [
    "Alexandra Park", "Arcadia", "Ardbennie", "Arlington", "Ashbrittle", "Avondale", "Avonlea",
    "Ballantyne Park", "Belgravia", "Belvedere", "Bluff Hill", "Borrowdale", "Borrowdale Brooke",
    "Braeside", "Budiriro", "Chadcombe", "Cranborne", "Dzivaresekwa", "Eastlea", "Emerald Hill",
    "Glen Lorne", "Glen Norah", "Glen View", "Greencroft", "Greendale", "Greystone Park", "Hatfield",
    "Highfield", "Highlands", "Hillside", "Hogerty Hill", "Kambanji", "Kambuzuma", "Kensington",
    "Kuwadzana", "Lochinvar", "Mabelreign", "Mabvuku", "Mandara", "Marimba Park", "Marlborough",
    "Mbare", "Milton Park", "Mount Pleasant", "Msasa", "Mufakose", "Newlands", "Pomona", "Prospect",
    "Rhodesville", "Ridgeview", "Rugare", "Sentosa", "Southerton", "Strathaven", "Sunridge", "Tafara",
    "Tynwald", "Vainona", "Warren Park", "Waterfalls", "Westgate", "Westlea", "Workington", "Zimre Park",
]


PROVINCES = [
    ("harare", "Harare"),
    ("bulawayo", "Bulawayo"),
    ("manicaland", "Manicaland"),
    ("mashonaland-central", "Mashonaland Central"),
    ("mashonaland-east", "Mashonaland East"),
    ("mashonaland-west", "Mashonaland West"),
    ("masvingo", "Masvingo"),
    ("matabeleland-north", "Matabeleland North"),
    ("matabeleland-south", "Matabeleland South"),
    ("midlands", "Midlands"),
]
PROVINCE_LABELS = dict(PROVINCES)
