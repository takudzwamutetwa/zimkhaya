"""Starter places for the whole country.

Towns are listed by province. Suburbs are included only where the list is well known;
everywhere else the town gets a single "Town centre" area so listings can start straight
away, and real suburb names arrive through lister suggestions (approved in Manage > Locations)
or a verified CSV (python manage.py import_locations file.csv).

Treat the suburb lists as a starting point and check them locally before launch.
"""
from .constants import HARARE_SUBURBS

TOWN_CENTRE = "Town centre"

# province slug -> towns, in the order they are shown after Harare and Bulawayo
TOWNS = {
    "harare": ["Harare", "Chitungwiza", "Epworth"],
    "bulawayo": ["Bulawayo"],
    "manicaland": ["Mutare", "Rusape", "Chipinge", "Nyanga", "Chimanimani", "Headlands", "Penhalonga", "Checheche", "Birchenough Bridge", "Buhera"],
    "mashonaland-central": ["Bindura", "Mazowe", "Shamva", "Centenary", "Mvurwi", "Guruve", "Mount Darwin", "Concession", "Glendale", "Rushinga"],
    "mashonaland-east": ["Marondera", "Ruwa", "Murehwa", "Mutoko", "Wedza", "Chivhu", "Goromonzi", "Macheke", "Beatrice"],
    "mashonaland-west": ["Chinhoyi", "Kariba", "Karoi", "Kadoma", "Chegutu", "Norton", "Banket", "Zvimba", "Mhangura", "Chirundu", "Murombedzi"],
    "masvingo": ["Masvingo", "Chiredzi", "Triangle", "Ngundu", "Mashava", "Zaka", "Chivi", "Gutu", "Bikita", "Mwenezi", "Rutenga"],
    "matabeleland-north": ["Victoria Falls", "Hwange", "Lupane", "Binga", "Dete", "Tsholotsho", "Nkayi"],
    "matabeleland-south": ["Gwanda", "Beitbridge", "Plumtree", "Filabusi", "Esigodini", "Kezi", "Maphisa", "West Nicholson", "Colleen Bawn"],
    "midlands": ["Gweru", "Kwekwe", "Redcliff", "Shurugwi", "Zvishavane", "Gokwe", "Mvuma", "Lalapanzi", "Shangani", "Mberengwa"],
}

SUBURBS = {
    "Harare": HARARE_SUBURBS,
    "Bulawayo": [
        "Hillside", "Burnside", "Kumalo", "Suburbs", "Famona", "Matsheumhlope", "Malindela", "Ilanda", "Morningside", "Bradfield",
        "Parklands", "North End", "Barham Green", "Belmont", "Bellevue", "Eloana", "Fortunes Gate", "Glengarry", "Greenhill",
        "Hume Park", "Lobengula", "Luveve", "Mahatshula", "Montrose", "Newton West", "Nkulumane", "Nketa", "Pelandaba", "Pumula",
        "Queens Park", "Romney Park", "Sauerstown", "Selborne Park", "Trenance", "Waterford", "Westgate", "Woodlands", "Woodville",
        "Entumbane", "Emakhandeni", "Magwegwe", "Mpopoma", "Mzilikazi", "Njube", "Sizinda", "Tshabalala", "Cowdray Park",
        "Emganwini", "Iminyela", "Barbour Fields", "Kingsdale", "Raylton", "Thorngrove", "Steeldale", "Donnington", "Killarney",
        "Hyde Park", "Sunninghill", "Southwold", "Orange Grove", "Paddonhurst", "Rangemore", "Riverside", "Sunnyside",
    ],
    "Chitungwiza": ["St Mary's", "Zengeza", "Seke", "Manyame Park", "Makoni", "Huruyadzo"],
    "Epworth": ["Overspill", "Domboramwari", "Makomo"],
    "Gweru": [
        "Mkoba", "Senga", "Ascot", "Windsor Park", "Lundi Park", "Riverside", "Southdowns", "Daylesford", "Nehosho", "Ivene",
        "Mtapa", "Woodlands", "Athlone", "Ridgemont", "Mambo", "Kopje", "Clydesdale Park",
    ],
    "Mutare": [
        "Sakubva", "Dangamvura", "Chikanga", "Hobhouse", "Palmerston", "Fairbridge Park", "Murambi", "Yeovil", "Greenside",
        "Morningside", "Tigers Kloof", "Florida", "Bordervale", "Weirmouth", "Fern Valley", "Westlea", "Darlington",
    ],
    "Masvingo": ["Mucheke", "Rujeko", "Eastvale", "Rhodene", "Clipsham", "Runyararo", "Target Kopje", "Morningside"],
    "Kwekwe": ["Mbizo", "Amaveni", "Fitchlea", "Newtown", "Golden Mile", "Msasa Park"],
    "Redcliff": ["Torwood", "Rutendo", "Newlands", "Redcliffe"],
    "Zvishavane": ["Mandava", "Maglas", "Runde", "Shabani"],
    "Victoria Falls": ["Chinotimba", "Mkhosana", "Aerodrome"],
    "Hwange": ["Empumalanga", "Lukosi"],
    "Bindura": ["Chipadze", "Aerodrome", "Chipindura", "Trojan"],
    "Marondera": ["Dombotombo", "Paradise", "Cherutombo"],
    "Chinhoyi": ["Hunyani", "Orange Grove", "Brundish", "Cold Stream", "Mzari"],
    "Kadoma": ["Rimuka", "Waverley", "Eiffel Flats", "Mornington"],
    "Kariba": ["Nyamhunga", "Mahombekombe", "Kariba Heights"],
    "Chegutu": ["Pfupajena", "Hintonville"],
    "Beitbridge": ["Dulivhadzimu", "Lutumba"],
    "Gwanda": ["Jahunda", "Spitzkop", "Phakama"],
    "Rusape": ["Vengere", "Magamba", "Tsanzaguru"],
}
