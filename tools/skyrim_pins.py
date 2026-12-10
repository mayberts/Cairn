"""Write approximate map pins for the Skyrim checklists that are places: Dragon Priest masks,
Stones of Barenziah, dragon claws, Daedric artifacts (where each quest hands its reward over), Black Books, Elder Scrolls, treasure map chests, word walls, Standing Stones and Dwarven ruins; Nirnroot clusters and stalhrim deposits, as layers
that aren't counted; and, given the UESP pages the importer fetched, skill books and Shadowmarks.

Usage:
    uv run python tools/skyrim_pins.py packs [UESP_DIR]

No open source gives Skyrim's place coordinates: UESP keeps them in its map database, which isn't
open to scripts, and the wiki pages carry none. And the map, Bart's drawing, isn't to scale. So
each place below was placed by hand in the map's units (its SVG's, 7413 x 5245, y down): a pin
inside a city sits on the city's crest, a little apart from its neighbours, and a dungeon sits
where UESP's place page puts it ("Northeast of Whiterun / Southwest of Irkngthand"), judged
against the cities and rivers the map draws. They are approximate, like RDR2's treasure pins:
good for "roughly here", not to the step.

The Dragonborn masks are on Solstheim, which Bart's map doesn't show. They go on the pack's own
Solstheim sketch (tools/skyrim_map/solstheim.py), at the places that tool draws.

The map's red crosses mark several Standing Stones (the Apprentice Stone in the marsh, the Lady
Stone on its island, the Guardian Stones by Riverwood, the Lord, Ritual, Atronach, Shadow and
Tower Stones), so those sit on their crosses, and others mark Dwarven ruins (Irkngthand,
Alftand, Bthardamz, Kagrenzel). Blackreach, a cavern under three ruins, gets no pin. Two word walls are in other realms (Apocrypha, and the
Forgotten Vale, reached through a cave) and get no pin.

Skill books have copies in several places, so each copy gets a pin whose item: is the book: any
copy's pin ticks it. UESP gives game coordinates for copies out in the open ({{Map Link}}); those
are fitted to the map through GAME_ANCHORS, places with both a hand position and game coordinates
(see game_to_map). A copy inside a city goes on the city's crest and one at a place above on that
place, fanned out around it. Copies anywhere else (most dungeons, Blackreach, Apocrypha, carried by
a person) get no pin; the checklist entry's notes still list them.

Writes packs/skyrim/main/markers/{dragon_priest_masks,stones_of_barenziah,word_walls,
standing_stones,dwarven_ruins,dragon_claws,daedric_artifacts,black_books,elder_scrolls,aetherium,houses,orc_strongholds,giant_camps,dragon_lairs,nordic_ruins,forts,mines,military_camps,ships,docks,daedric_shrines,towers,camps,caves,landmarks,settlements,treasure_maps,divine_shrines,dragon_mounds,nirnroot,stalhrim,skill_books,shadowmarks}.yaml
quests_<quest line>.yaml (where each quest starts; see QUEST_STARTS) and unique_items.yaml
(unique weapons and armour; see UNIQUE). Each pin's id is its checklist entry's, so ticking one ticks the
other, except skill books' (above).
"""

from __future__ import annotations

import importlib.util
import math
import re
import sys
from pathlib import Path

import yaml

_spec = importlib.util.spec_from_file_location("solstheim", Path(__file__).parent / "skyrim_map" / "solstheim.py")
solstheim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(solstheim)

# Map units (x right, y down) of the places used, judged by hand; see the docstring.
CITY = {
    "Solitude": (2394, 784), "Dawnstar": (4184, 847), "Winterhold": (5551, 874),
    "Morthal": (2924, 1562), "Windhelm": (5922, 1986), "Whiterun": (4015, 2728),
    "Markarth": (519, 2585), "Falkreath": (3061, 4237), "Riften": (6716, 4343),
}
PLACE = {
    # Dragon Priest masks
    "Valthume": (1330, 2760),            # The Reach: southeast of Markarth
    "Labyrinthian": (3200, 1960),        # Hjaalmarch: southeast of Morthal
    "Bromjunaar Sanctuary": (3290, 1900),  # above Labyrinthian
    "Shearpoint": (4720, 2260),          # The Pale: northeast of Whiterun
    "Skuldafn": (6900, 2700),            # Eastmarch: the Velothi Mountains
    "Ragnvald": (660, 1900),             # The Reach: north of Markarth
    "Forelhost": (6950, 4600),           # The Rift: southeast of Riften
    "High Gate Ruins": (3640, 760),      # The Pale: west of Dawnstar, on the coast
    "Volskygge": (1250, 760),            # Haafingar: west of Solitude
    # Stones of Barenziah outside the cities
    "Dead Crone Rock": (640, 3060),      # The Reach: south-southwest of Markarth
    "Black-Briar Lodge": (6960, 4250),   # The Rift: east of Riften
    "Ansilvund": (6760, 3560),           # Eastmarch: north of Riften
    "Stony Creek Cave": (6500, 3000),    # Eastmarch: southeast of Windhelm
    "Rannveig's Fast": (2700, 2350),     # Whiterun Hold: east-northeast of Rorikstead
    "Fellglow Keep": (4500, 2500),       # Whiterun Hold: east-northeast of Whiterun
    "Sunderstone Gorge": (2950, 3850),   # Falkreath Hold: north-northwest of Falkreath
    "Yngvild": (4650, 760),              # Winterhold: east-northeast of Dawnstar
    "Hob's Fall Cave": (5150, 850),      # Winterhold: west of Winterhold
    "Reeking Cave": (2150, 600),         # Haafingar: northwest of Solitude
    "Dainty Sload": (2450, 650),         # Haafingar: off Solitude's docks
    "Pinewatch": (3450, 4150),           # Falkreath Hold: northeast of Falkreath
    "Dark Brotherhood Sanctuary": (2650, 4280),  # Falkreath Hold: west of Falkreath
    # Word walls (and the places above that have one too)
    "Statue to Meridia": (1850, 880),    # Haafingar: west of Solitude, the wall just uphill
    "Ustengrav": (3300, 1150),           # Hjaalmarch: northeast of Morthal, south of High Gate Ruins
    "Eldersblood Peak": (2800, 2050),    # Hjaalmarch: south of Morthal, north-northeast of Rannveig's Fast
    "Shalidor's Maze": (3330, 2040),     # Hjaalmarch: east of Labyrinthian
    "Folgunthur": (2700, 1100),          # Hjaalmarch: the marsh, southeast of Solitude
    "Skyborn Altar": (3550, 1750),       # Hjaalmarch: east-southeast of Morthal, south of Stonehills
    "Labyrinthian wall": (3150, 1990),   # beside the masks' pins there
    "Dead Men's Respite": (2600, 1800),  # Hjaalmarch: southwest of Morthal
    "Volunruud": (3750, 2050),           # The Pale: southeast of Morthal
    "Silverdrift Lair": (4350, 1500),    # The Pale: south-southeast of Dawnstar
    "Dimhollow Crypt": (3800, 1550),     # The Pale: east of Stonehills
    "Frostmere Crypt": (3950, 1350),     # The Pale: south-southwest of Dawnstar
    "Forsaken Cave": (5150, 1750),       # The Pale: west of Windhelm, by Lake Yorgrim
    "Korvanjund": (4500, 2050),          # The Pale: northeast of Whiterun, south of Silverdrift Lair
    "Ysgramor's Tomb": (5380, 760),      # Winterhold: northwest of Winterhold, on the coast
    "Snow Veil Sanctum": (6050, 1500),   # Winterhold: north-northeast of Windhelm
    "Mount Anthor": (5250, 1350),        # Winterhold: south-southwest of Winterhold
    "Saarthal": (5450, 1000),            # Winterhold: southwest of the College
    "Ironbind Barrow": (4750, 1150),     # Winterhold: southwest of Winterhold, north of Nightgate Inn
    "Lost Valley Redoubt": (1250, 2250), # The Reach: south of Karthwasten
    "Dragontooth Crater": (1100, 1700),  # The Reach: north-northwest of Karthwasten
    "Dustman's Cairn": (3350, 2400),     # northwest of Whiterun
    "Hag's End": (1350, 1500),           # The Reach: west of Dragon Bridge
    "Throat of the World": (4590, 3110), # the summit, above High Hrothgar
    "Bonestrewn Crest": (5950, 2650),    # Eastmarch: south of Windhelm
    "Ancient's Ascent": (3650, 4300),    # Falkreath Hold: southwest of Helgen
    "Shriekwind Bastion": (3150, 3950),  # Falkreath Hold: north of Falkreath
    "Bleak Falls Sanctum": (3700, 3350), # Falkreath Hold: the mountain west of Riverwood
    "Angarvunde": (5900, 4100),          # The Rift: west of Riften
    "Northwind Summit": (6250, 3600),    # The Rift: northwest of Shor's Stone
    "Lost Tongue Overlook": (6550, 4900),  # The Rift: south of Riften
    "Arcwind Point": (4900, 4150),       # The Rift: south of Ivarstead
    "Shroud Hearth Barrow": (5050, 3780),  # The Rift: east of Ivarstead
    "Autumnwatch Tower": (5085, 4210),   # The Rift: south-southeast of Ivarstead, east of Arcwind Point
    # Standing Stones (the crosses on the map where there is one)
    "Apprentice Stone": (2570, 1310),    # cross: the marsh island north of Fort Snowhawk
    "Atronach Stone": (5966, 3272),      # cross: the south of Eastmarch's hot springs
    "Lady Stone": (2994, 3752),          # cross: the island in Lake Ilinalta
    "Lord Stone": (3700, 1180),          # cross: east of Morthal, up the mountain past the Shrine of Mehrunes Dagon
    "Lover Stone": (850, 2150),          # northeast of Markarth, north of Kolskeggr Mine
    "Guardian Stones": (3956, 3666),     # cross: southwest of Riverwood, by the road
    "Ritual Stone": (4566, 2792),        # cross: east of Whiterun, above Graywinter Watch
    "Serpent Stone": (5850, 560),        # an island in the Sea of Ghosts east of the College
    "Shadow Stone": (6686, 4712),        # cross: south of Riften, near Nightingale Hall
    "Steed Stone": (1950, 600),          # northwest of Solitude, near Ironback Hideout
    "Tower Stone": (4946, 804),          # cross: between Dawnstar and Winterhold, on a cliff
    # Dwarven ruins
    "Mzinchaleft": (3790, 1230),         # Hjaalmarch: southwest of Dawnstar, north of its lift
    "Great Lift at Mzinchaleft": (3728, 1322),  # fitted from UESP's game coordinates (game_to_map)
    "Tower of Mzark": (3790, 1700),      # its lift up from Blackreach: east of Stonehill Bluff
    "Irkngthand": (5023, 2233),          # cross: south of Lake Yorgrim, west of Windhelm
    "Great Lift at Raldbthar": (5240, 2300),  # east of Irkngthand
    "Raldbthar": (5450, 2330),           # The Pale: west-southwest of Windhelm
    "Alftand": (5070, 1395),             # cross: the glacier southwest of Winterhold
    "Great Lift at Alftand": (4920, 1270),  # northeast of Nightgate Inn
    "Bthardamz": (662, 2022),            # cross: west-northwest of Karthwasten
    "Deep Folk Crossing": (600, 1800),   # The Reach: north-northwest of Bthardamz
    "Reachwind Eyrie": (820, 2680),      # The Reach: east-southeast of Markarth
    "Arkngthamz": (1040, 2790),          # west of Valthume, southeast of Dushnikh Yal
    "Kagrenzel": (6890, 3331),           # cross: east-northeast of Ansilvund
    "Mzulft": (6380, 2750),              # Eastmarch: south-southeast of Windhelm, north of Stony Creek Cave
    "Avanchnzel": (6200, 4250),          # The Rift: west of Riften, southeast of Angarvunde
    "Ruins of Bthalft": (5824, 4663),    # cross: southeast of Ivarstead
    # Dragon claws
    "Yngol Barrow": (6212, 1754),        # from game coordinates: east of a copy south of Snow Veil Sanctum
    "Reachwater Rock": (1038, 2508),     # from game coordinates: 180 ft east-northeast of a copy
    "Ivarstead": (4950, 3790),           # the village Bart draws (Wilhelm keeps its inn)
    "Mor Khazgur": (1040, 1230),         # west of Dragon Bridge, by the High Rock border
    "Ruins of Rkund": (6380, 4700),      # The Rift: southwest of Riften, southeast of Darklight Tower
    # Daedric artifacts: where each quest hands its reward over
    "Shrine of Azura": (5560, 1340),     # Winterhold: south of Winterhold, east of the Sightless Pit
    "Sacellum of Boethiah": (6500, 2250),  # Eastmarch: east-southeast of Windhelm
    "Haemar's Shame": (4400, 4000),      # The Rift: east of Helgen, southwest of Ivarstead
    "Septimus Signus's Outpost": (5520, 500),  # an ice floe north of the College of Winterhold
    "Bloated Man's Grotto": (2650, 3450),  # Falkreath Hold: north of Falkreath, north-northwest of Ilinalta's Deep
    "Largashbur": (5800, 4480),          # The Rift: west-southwest of Riften, off the west shore of Lake Honrich
    "Shrine of Mehrunes Dagon": (3560, 1290),  # The Pale: southwest of the Lord Stone
    "Kilkreath Ruins": (1550, 880),      # Haafingar: west of Solitude
    "Reachcliff Cave": (930, 2640),      # The Reach: east-southeast of Markarth, northeast of Dushnikh Yal
    "Shrine to Peryite": (974, 1963),    # from game coordinates (its place page): west of Karthwasten
    "Morvunskar": (5680, 2300),          # Eastmarch: southwest of Windhelm (the portal to Misty Grove)
    "Nightcaller Temple": (4330, 800),   # The Pale: on the clifftop over Dawnstar
    # Elder Scrolls
    "Castle Volkihar": (1625, 190),      # Haafingar: an island far northwest of Solitude
    # Treasure map chests
    "Heljarchen Hall": (4250, 2050),     # The Pale: north of Loreius Farm, west of Blizzard Rest (Hearthfire plot)
    "Dushnikh Yal": (800, 2750),         # The Reach: southeast of Markarth, northwest of Arkngthamz
    "Narzulbur": (6450, 2450),           # Eastmarch: southeast of Windhelm, north of Mzulft
    # Nordic ruins, from their pages' directions
    "Blind Cliff Bastion": (1050, 2200),  # The Reach: southwest of Karthwasten
    "Champion's Rest": (6650, 3750),      # The Rift: east of Shor's Stone
    "Deepwood Redoubt": (1400, 1250),     # The Reach: west of Dragon Bridge, east of Mor Khazgur
    "Geirmund's Hall": (5200, 3800),      # The Rift: east of Ivarstead
    "Hag Rock Redoubt": (600, 2950),      # The Reach: south of Markarth
    "Hillgrund's Tomb": (4750, 2780),     # The Pale: south-southeast of Valtheim Towers
    "Silent Moons Camp": (3750, 2450),    # Whiterun Hold: north of Bleakwind Basin
    "Sivdur's Respite": (5900, 1700),     # Winterhold: north of Windhelm
    "Twilight Sepulcher": (2750, 4250),   # Falkreath Hold: west of Falkreath
    # Military forts, from their pages' directions
    "Fort Amol": (5500, 2780),            # Eastmarch: southwest of Windhelm, northwest of Darkwater Crossing
    "Fort Dunstad": (4250, 1500),         # The Pale: south of Dawnstar
    "Fort Greenwall": (6600, 4050),       # The Rift: north-northwest of Riften, south-southeast of Shor's Stone
    "Fort Greymoor": (3550, 2720),        # Whiterun Hold: west of Whiterun, south of Redoran's Retreat
    "Fort Hraggstad": (1800, 680),        # Haafingar: west of Solitude, by the Steed Stone
    "Fort Kastav": (5550, 1500),          # Winterhold: south of Winterhold, east of Yorgrim Overlook
    "Fort Snowhawk": (2600, 1550),        # Hjaalmarch: west of Morthal, south of the Apprentice Stone
    "Fort Sungard": (2050, 2950),         # The Reach: east-southeast of Markarth, south-southeast of Rorikstead
    "Fort Dawnguard": (7000, 4150),       # The Rift: east of Riften, near Stendarr's Beacon
    "High Hrothgar": (4700, 3300),        # below the Throat of the World, on the steps from Ivarstead
    "Bloodlet Throne": (3650, 4450),      # Falkreath Hold: southwest of Helgen, south of Ancient's Ascent
    "Broken Tower Redoubt": (1450, 2000), # The Reach: east of Karthwasten
    "Cracked Tusk Keep": (2850, 4400),    # Falkreath Hold: west of Falkreath, east-southeast of Twilight Sepulcher
    "Darklight Tower": (6050, 4600),      # The Rift: southwest of Riften, east-southeast of Largashbur
    "Driftshade Refuge": (4700, 1100),    # Winterhold: southeast of Dawnstar
    "Faldar's Tooth": (6250, 4330),       # The Rift: west of Riften, east of Heartwood Mill
    "Fort Fellhammer": (4700, 1450),      # Winterhold: south of Dawnstar, west of Snowpoint Beacon
    "Harmugstahl": (1250, 1620),          # The Reach: north of Karthwasten, northeast of Dragontooth Crater
    "Ilinalta's Deep": (2950, 3620),      # Falkreath Hold: in Lake Ilinalta, north of the Lady Stone
    "Mistwatch": (6150, 3200),            # Eastmarch: east of Darkwater Crossing
    "Northwatch Keep": (1000, 600),       # Haafingar: the northwest coast (as for its Nirnroot)
    "Treva's Watch": (5650, 3950),        # The Rift: southeast of Ivarstead, north of Angarvunde
    "Western Watchtower": (3850, 2900),   # Whiterun Hold: west of Whiterun, north of Secunda's Kiss
    # Mines, from their pages' directions (a mine in a town by the town's own position on the map)
    "Bilegulch Mine": (2600, 3600),       # Falkreath Hold: northwest of Falkreath, south-southwest of Fort Sungard
    "Cidhna Mine": (540, 2660),           # southern Markarth
    "Embershard Mine": (3880, 3620),      # Falkreath Hold: southwest of Riverwood, north of Helgen
    "Fenn's Gulch Mine": (1170, 1950),    # northwestern Karthwasten
    "Sanuarach Mine": (1240, 1930),       # northern Karthwasten
    "Goldenrock Mine": (5780, 3030),      # southeastern Darkwater Crossing
    "Halted Stream Camp": (4000, 2400),   # Whiterun Hold: north of Whiterun, east of Silent Moons Camp
    "Iron-Breaker Mine": (4260, 860),     # eastern Dawnstar
    "Quicksilver Mine": (4100, 860),      # western Dawnstar
    "Knifepoint Ridge": (2850, 4000),     # Falkreath Hold: northwest of Falkreath, southeast of Glenmoril Coven
    "Kolskeggr Mine": (880, 2350),        # The Reach: east-northeast of Markarth, south of the Lover Stone
    "Left Hand Mine": (700, 2650),        # The Reach: southeast of Markarth, south of Salvius Farm
    "Lost Prospect Mine": (6900, 4250),   # The Rift: east-northeast of Riften
    "Northwind Mine": (6250, 3450),       # The Rift: northwest of Shor's Stone, north of Northwind Summit
    "Redbelly Mine": (6400, 3780),        # western Shor's Stone
    "Rockwallow Mine": (3600, 1550),      # eastern Stonehills
    "Soljund's Sinkhole": (1400, 2500),   # The Reach: east of Markarth, north of Old Hroldan Inn
    "Steamscorch Mine": (5500, 2080),     # northeastern Kynesgrove
    "Whistling Mine": (5800, 1150),       # Winterhold: southeast of Winterhold
    # Giant camps, from their pages' directions
    "Bleakwind Basin": (3800, 2700),     # west of Whiterun, north of Western Watchtower
    "Sleeping Tree Camp": (3400, 2800),  # west of Whiterun, east of Broken Fang Cave
    "Secunda's Kiss": (3750, 3150),      # southwest of Whiterun, north of Bleak Falls Barrow
    "Guldun Rock": (4550, 2850),         # east of Whiterun, south of Valtheim Towers
    "Talking Stone Camp": (3150, 2350),  # northeast of Rorikstead, south of Orotheim
    "Blizzard Rest": (4450, 1950),       # south of Dawnstar, north-northeast of Loreius Farm
    "Red Road Pass": (4050, 1300),       # south-southwest of Dawnstar, north of Hall of the Vigilant
    "Stonehill Bluff": (3720, 1740),     # south-southwest of Dawnstar, north-northeast of Volunruud
    "Broken Limb Camp": (5650, 2850),    # north-northwest of Darkwater Crossing, south of Mixwater Mill
    "Cradlecrush Rock": (5500, 2350),    # southwest of Windhelm, east-southeast of Darkshade
    "Steamcrag Camp": (6150, 2650),      # south of Windhelm, east of Bonestrewn Crest
    "Lakeview Manor": (3470, 3880),      # Falkreath Hold: south of Lake Ilinalta, north of Pinewatch (Hearthfire plot)
    "Windstad Manor": (3420, 950),      # Hjaalmarch: north of Ustengrav, toward High Gate Ruins (Hearthfire plot)
    "Riverwood": (3975, 3500),           # the village Bart draws
    "Valtheim Towers": (4600, 2600),     # Whiterun Hold: east of Whiterun, on the White River
    "Solitude Lighthouse": (2600, 650),  # Haafingar: on the coast northeast of Solitude
    "Pelagia Farm": (3900, 2950),        # Whiterun Hold: south of the stables (the chest is up the hill)
    "Gallows Rock": (5400, 2500),        # Eastmarch: southwest of Windhelm
    "Dragon Bridge": (1747, 1231),       # the village Bart draws
    "Broken Helm Hollow": (6950, 4600),  # The Rift: southeast of Riften
    "Fort Neugrad": (4050, 4350),        # Falkreath Hold: east of Falkreath, southeast of Helgen
    "Pilgrim's Trench": (5200, 620),     # Winterhold: underwater off the coast northwest of Winterhold
}

# Checklist entry -> where it is: a PLACE, or (city, nth pin in that city).
# Game coordinates (UESP's {{Map Link|x=|y=}}) of places that also have a position above, taken from
# skill book copies UESP gives coordinates for: at the place, or "N ft <direction> of" it with that
# distance taken off (a foot is about 21.33 units). They fit game coordinates to the map's units.
GAME_ANCHORS = {
    "Whiterun": (29521, -2250),           # the Skyforge
    "Windhelm": (135193, 29424), "Winterhold": (109337, 103168), "Dawnstar": (30755, 105421),
    "Morthal": (-37373, 68278), "Ysgramor's Tomb": (95994, 120044), "Pinewatch": (-9843, -76387),
    "Valthume": (-115248, -31064), "Tower Stone": (72114, 106060), "Autumnwatch Tower": (83587, -97659),
    "Angarvunde": (113280, -96536), "Guardian Stones": (3159, -59120), "Folgunthur": (-47696, 91857),
    "Arcwind Point": (70455, -93714), "Black-Briar Lodge": (198643, -97106),
    "Mor Khazgur": (-152274, 80180),       # its forge; the fit alone puts the far west off the coast
}

MASKS = {
    "hevnoraak": "Valthume", "konahrik": "Bromjunaar Sanctuary", "krosis": "Shearpoint",
    "morokei": "Labyrinthian", "nahkriin": "Skuldafn", "otar": "Ragnvald", "rahgot": "Forelhost",
    "vokun": "High Gate Ruins", "volsung": "Volskygge", "wooden-mask": ("Labyrinthian", 1),
}
# Dragonborn masks, on the Solstheim map: checklist entry -> a place solstheim.py draws.
SOLSTHEIM_MASKS = {
    "ahzidal": "Kolbjorn Barrow",      # in the barrow
    "dukaan": "White Ridge Barrow",    # White Ridge Sanctum, inside the barrow
    "miraak": "Temple of Miraak",      # Miraak's temple, where the Dragonborn quest leads
    "zahkriisos": "Raven Rock",        # Raven Rock Mine, in the town
}
STONES = {
    "hall-of-the-dead": ("Whiterun", 0), "dragonsreach": ("Whiterun", 1), "jorrvaskr": ("Whiterun", 2),
    "blue-palace": ("Solitude", 0), "proudspire-manor": ("Solitude", 1), "mistveil-keep": ("Riften", 0),
    "palace-of-the-kings-upstairs": ("Windhelm", 0), "house-of-clan-shatter-shield": ("Windhelm", 1),
    "the-treasury-house": ("Markarth", 0), "understone-keep": ("Markarth", 1),
    "arch-mages-quarters": ("Winterhold", 0),
    "dead-crone-rock": "Dead Crone Rock", "black-briar-lodge": "Black-Briar Lodge", "ansilvund": "Ansilvund",
    "stony-creek-cave": "Stony Creek Cave", "rannveigs-fast": "Rannveig's Fast", "fellglow-keep": "Fellglow Keep",
    "dainty-sload": "Dainty Sload", "sunderstone-gorge": "Sunderstone Gorge", "yngvild": "Yngvild",
    "hobs-fall-cave": "Hob's Fall Cave", "reeking-cave": "Reeking Cave", "pinewatch-bandits-sanctuary": "Pinewatch",
    "dark-brotherhood-sanctuary": "Dark Brotherhood Sanctuary",
}
WALLS = {
    "statue-to-meridia": "Statue to Meridia", "volskygge": ("Volskygge", 1),
    "ustengrav": "Ustengrav", "eldersblood-peak": "Eldersblood Peak", "shalidors-maze": "Shalidor's Maze",
    "folgunthur": "Folgunthur", "skyborn-altar": "Skyborn Altar", "labyrinthian": "Labyrinthian wall",
    "dead-mens-respite": "Dead Men's Respite",
    "volunruud": "Volunruud", "silverdrift-lair": "Silverdrift Lair", "dimhollow-crypt": "Dimhollow Crypt",
    "frostmere-crypt": "Frostmere Crypt", "forsaken-cave": "Forsaken Cave", "korvanjund": "Korvanjund",
    "high-gate-ruins": ("High Gate Ruins", 1), "shearpoint": ("Shearpoint", 1),
    "ysgramors-tomb": "Ysgramor's Tomb", "snow-veil-sanctum": "Snow Veil Sanctum", "mount-anthor": "Mount Anthor",
    "saarthal": "Saarthal", "ironbind-barrow": "Ironbind Barrow",
    "valthume": ("Valthume", 1), "lost-valley-redoubt": "Lost Valley Redoubt", "dead-crone-rock": ("Dead Crone Rock", 1),
    "dragontooth-crater": "Dragontooth Crater", "dustmans-cairn": "Dustman's Cairn", "ragnvald": ("Ragnvald", 1),
    "hags-end": "Hag's End",
    "throat-of-the-world": "Throat of the World", "rannveigs-fast": ("Rannveig's Fast", 1),
    "bonestrewn-crest": "Bonestrewn Crest", "skuldafn-temple": ("Skuldafn", 1),
    "ancients-ascent": "Ancient's Ascent", "shriekwind-bastion": "Shriekwind Bastion",
    "sunderstone-gorge": ("Sunderstone Gorge", 1), "dark-brotherhood-sanctuary": ("Dark Brotherhood Sanctuary", 1),
    "bleak-falls-sanctum": "Bleak Falls Sanctum",
    "angarvunde": "Angarvunde", "northwind-summit": "Northwind Summit", "lost-tongue-overlook": "Lost Tongue Overlook",
    "arcwind-point": "Arcwind Point", "shroud-hearth-barrow": "Shroud Hearth Barrow",
    "autumnwatch-tower": "Autumnwatch Tower", "forelhost": ("Forelhost", 1),
}
# Solstheim's word walls: checklist entry -> (a place solstheim.py draws, offset in its units),
# offset where a mask's pin is already on the place.
SOLSTHEIM_WALLS = {
    "vahloks-tomb": ("Thirsk Mead Hall", (120, 330)),     # south-southeast of Thirsk Mead Hall
    "saerings-watch": ("White Ridge Barrow", (290, -180)),  # northeast of White Ridge Barrow
    "benkongerike": ("White Ridge Barrow", (560, -20)),   # southeast of Saering's Watch
    "kolbjorn-barrow": ("Kolbjorn Barrow", (90, 60)),
    "white-ridge-sanctum": ("White Ridge Barrow", (90, 60)),
    "raven-rock-mine": ("Raven Rock", (90, 60)),
    "temple-of-miraak": ("Temple of Miraak", (90, 60)),
}
STANDING_STONES = {
    "the-apprentice-stone": "Apprentice Stone", "the-atronach-stone": "Atronach Stone",
    "the-lady-stone": "Lady Stone", "the-lord-stone": "Lord Stone", "the-lover-stone": "Lover Stone",
    "the-mage-stone": ("Guardian Stones", 0), "the-thief-stone": ("Guardian Stones", 1),
    "the-warrior-stone": ("Guardian Stones", 2), "the-ritual-stone": "Ritual Stone",
    "the-serpent-stone": "Serpent Stone", "the-shadow-stone": "Shadow Stone", "the-steed-stone": "Steed Stone",
    "the-tower-stone": "Tower Stone",
}
# The All-Maker Stones of Solstheim, placed as WALLS above: from UESP's directions.
ALL_MAKER_STONES = {
    "beast-stone": ("Thirsk Mead Hall", (-230, -80)),     # west of Thirsk Mead Hall
    "earth-stone": ("Raven Rock", (-40, 110)),            # southwest of Raven Rock
    "sun-stone": ("Tel Mithryn", (-90, -300)),            # north-northwest of Tel Mithryn
    "tree-stone": ("Temple of Miraak", (-90, 60)),        # inside the Temple of Miraak
    "water-stone": ("Raven Rock", (30, -180)),            # north of Raven Rock
    "wind-stone": ("Skaal Village", (-270, -60)),         # west-northwest of Skaal Village
}
# Pins sharing a place fan out around it, so each can be clicked.
RUINS = {
    "mzinchaleft": "Mzinchaleft", "great-lift-at-mzinchaleft": "Great Lift at Mzinchaleft",
    "tower-of-mzark": "Tower of Mzark", "irkngthand": "Irkngthand", "great-lift-at-raldbthar": "Great Lift at Raldbthar",
    "raldbthar": "Raldbthar", "alftand": "Alftand", "great-lift-at-alftand": "Great Lift at Alftand",
    "bthardamz": "Bthardamz", "deep-folk-crossing": "Deep Folk Crossing", "nchuand-zel": ("Markarth", 2),
    "reachwind-eyrie": "Reachwind Eyrie", "arkngthamz": "Arkngthamz", "kagrenzel": "Kagrenzel", "mzulft": "Mzulft",
    "avanchnzel": "Avanchnzel", "ruins-of-bthalft": "Ruins of Bthalft", "ruins-of-rkund": "Ruins of Rkund",
}
SOLSTHEIM_RUINS = {
    "fahlbtharz": ("Raven Rock", (330, -210)),     # east of the Water Stone
    "kagrumez": ("Temple of Miraak", (20, 310)),   # south of the Temple of Miraak
    "nchardak": ("Tel Mithryn", (100, -400)),      # north-northeast of Tel Mithryn
}

CLAWS = {
    "coral-dragon-claw": "Yngol Barrow", "diamond-claw": ("Skuldafn", 2), "ebony-claw": ("Korvanjund", 1),
    "emerald-dragon-claw": "Reachwater Rock", "glass-claw": ("Forelhost", 2),
    "golden-claw": ("Bleak Falls Sanctum", 1),  # Arvel the Swift has it in Bleak Falls Barrow
    "iron-claw": ("Valthume", 2), "ivory-dragon-claw": ("Folgunthur", 1), "ruby-dragon-claw": ("Dead Men's Respite", 1),
    "sapphire-dragon-claw": "Ivarstead",
}
SOLSTHEIM_CLAWS = {  # both halves are in Vahlok's Tomb (Lost Legacy)
    "amethyst-claw-left-half": ("Thirsk Mead Hall", (30, 400)),
    "amethyst-claw-right-half": ("Thirsk Mead Hall", (210, 400)),
}

BLACK_BOOKS = {  # all on Solstheim, beside the mask, word wall or ruin pins at the same places
    "waking-dreams": ("Temple of Miraak", (-90, 60)),
    "epistolary-acumen": ("Tel Mithryn", (190, -340)),    # Nchardak
    "untold-legends": ("White Ridge Barrow", (650, 40)),  # Benkongerike Great Hall
    "the-winds-of-change": ("Raven Rock", (-90, 60)),     # Raven Rock Mine
    "the-sallow-regent": ("White Ridge Barrow", (-90, 60)),
    "filament-and-filigree": ("Kolbjorn Barrow", (-90, 60)),
    "the-hidden-twilight": ("Tel Mithryn", (-90, 60)),    # the Staff Enchanter's room
}

ELDER_SCROLLS = {
    "elder-scroll-dragon": ("Tower of Mzark", 1),   # the tower in Blackreach, by its lift to the surface
    "elder-scroll-sun": ("Dimhollow Crypt", 1),     # Serana carries it
    "elder-scroll-blood": "Castle Volkihar",        # Valerica, in the Soul Cairn: its portal is in the courtyard
}

AETHERIUM = {  # by the Dwarven ruin pins, fanned off them
    "arkngthamz-shard": ("Arkngthamz", 1), "deep-folk-crossing-shard": ("Deep Folk Crossing", 1),
    "raldbthar-shard": ("Raldbthar", 1), "dwarven-storeroom-shard": ("Mzulft", 1),  # a few feet south of Mzulft
    "aetherium-forge": ("Ruins of Bthalft", 1),
}

HOUSES = {  # a city house by its city's pin; the Hearthfire plots are places of their own
    "breezehome": ("Whiterun", 3), "honeyside": ("Riften", 1), "vlindrel-hall": ("Markarth", 3),
    "hjerim": ("Windhelm", 2), "proudspire-manor": ("Solitude", 2),
    "heljarchen-hall": "Heljarchen Hall", "lakeview-manor": "Lakeview Manor", "windstad-manor": "Windstad Manor",
}
SOLSTHEIM_HOUSES = {"severin-manor": ("Raven Rock", (40, 40))}

STRONGHOLDS = {"dushnikh-yal": "Dushnikh Yal", "largashbur": "Largashbur", "mor-khazgur": ("Mor Khazgur", 1),
               "narzulbur": "Narzulbur"}
GIANT_CAMPS = {k.replace("'", "").replace(" ", "-").lower(): k for k in [
    "Bleakwind Basin", "Blizzard Rest", "Broken Limb Camp", "Cradlecrush Rock", "Guldun Rock", "Red Road Pass",
    "Secunda's Kiss", "Sleeping Tree Camp", "Steamcrag Camp", "Stonehill Bluff", "Talking Stone Camp"]}
GIANT_CAMPS["tumble-arch-pass"] = ("game", 70163, 26768)  # UESP's Map Link on its page

# Dragon lairs: each has a word wall, pinned at the place; the lair's pin sits beside it.
DRAGON_LAIRS = {k.replace("'", "").replace(" ", "-").lower(): (k, 1) for k in [
    "Ancient's Ascent", "Autumnwatch Tower", "Bonestrewn Crest", "Dragontooth Crater", "Eldersblood Peak",
    "Lost Tongue Overlook", "Mount Anthor", "Northwind Summit", "Shearpoint", "Skyborn Altar"]}
SOLSTHEIM_LAIRS = {"saerings-watch": ("White Ridge Barrow", (330, -210))}  # beside its word wall

# Nordic ruins: a place pinned already for something else gets a spot below it; a new place is its own.
_NEW_RUINS = ["Blind Cliff Bastion", "Champion's Rest", "Deepwood Redoubt", "Geirmund's Hall", "Hag Rock Redoubt",
              "Hillgrund's Tomb", "Silent Moons Camp", "Sivdur's Respite", "Twilight Sepulcher"]
NORDIC_RUINS = {re.sub(r"[^a-z0-9]+", "-", k.lower().replace("'", "")).strip("-"): (k if k in _NEW_RUINS else (k, 3))
                for k in _NEW_RUINS + [
    "Angarvunde", "Ansilvund", "Arcwind Point", "Bromjunaar Sanctuary", "Dead Men's Respite", "Dustman's Cairn",
    "Folgunthur", "Forelhost", "Frostmere Crypt", "Hag's End", "High Gate Ruins", "Ironbind Barrow",
    "Kilkreath Ruins", "Korvanjund", "Labyrinthian", "Lost Valley Redoubt", "Ragnvald", "Rannveig's Fast",
    "Saarthal", "Shalidor's Maze", "Shriekwind Bastion", "Shroud Hearth Barrow", "Silverdrift Lair", "Skuldafn",
    "Snow Veil Sanctum", "Ustengrav", "Valthume", "Volskygge", "Volunruud", "Yngol Barrow", "Ysgramor's Tomb"]}
NORDIC_RUINS["bleak-falls-barrow"] = ("Bleak Falls Sanctum", 3)  # the word wall's place
SOLSTHEIM_RUINS_NORDIC = {
    "bloodskal-barrow": ("Bloodskal Barrow", (40, 40)), "kolbjorn-barrow": ("Kolbjorn Barrow", (40, 40)),
    "white-ridge-barrow": ("White Ridge Barrow", (40, 40)), "gyldenhul-barrow": ("Horker Island", (0, 0)),
    "vahloks-tomb": ("Thirsk Mead Hall", (60, 200)),  # south-southeast of Thirsk Mead Hall
}

# Forts: a place pinned already for something else gets a spot below it; a new place is its own.
_OLD_FORTS = ["Fort Neugrad", "Castle Volkihar", "Fellglow Keep", "Gallows Rock", "Morvunskar", "Nightcaller Temple"]
FORTS = {re.sub(r"[^a-z0-9]+", "-", k.lower().replace("'", "")).strip("-"): ((k, 3) if k in _OLD_FORTS else k)
         for k in _OLD_FORTS + [
    "Fort Amol", "Fort Dunstad", "Fort Greenwall", "Fort Greymoor", "Fort Hraggstad", "Fort Kastav", "Fort Snowhawk",
    "Fort Sungard", "Fort Dawnguard", "High Hrothgar", "Bloodlet Throne", "Broken Tower Redoubt", "Cracked Tusk Keep",
    "Darklight Tower", "Driftshade Refuge", "Faldar's Tooth", "Fort Fellhammer", "Harmugstahl", "Ilinalta's Deep",
    "Mistwatch", "Northwatch Keep", "Treva's Watch", "Western Watchtower"]}
SOLSTHEIM_FORTS = {"fort-frostmoth": ("Fort Frostmoth", (40, 40)),
                   "highpoint-tower": ("Fort Frostmoth", (-150, -320)),   # east of Raven Rock, north of the fort
                   "ashfallow-citadel": ("Fort Frostmoth", (150, -470))}  # east of Highpoint Tower

MINES = {re.sub(r"[^a-z0-9]+", "-", k.lower().replace("'", "")).strip("-"): k for k in [
    "Bilegulch Mine", "Cidhna Mine", "Embershard Mine", "Fenn's Gulch Mine", "Sanuarach Mine", "Goldenrock Mine",
    "Halted Stream Camp", "Iron-Breaker Mine", "Quicksilver Mine", "Knifepoint Ridge", "Kolskeggr Mine",
    "Left Hand Mine", "Lost Prospect Mine", "Northwind Mine", "Redbelly Mine", "Rockwallow Mine", "Soljund's Sinkhole",
    "Steamscorch Mine", "Whistling Mine"]}
MINES.update({"dushnikh-mine": ("Dushnikh Yal", 1), "gloombound-mine": ("Narzulbur", 1),
              "mor-khazgur-mine": ("Mor Khazgur", 2), "fort-fellhammer": ("Fort Fellhammer", 3)})
SOLSTHEIM_MINES = {"broken-tusk-mine": ("Raven Rock", (60, -260)),   # north of Raven Rock
                   "damphall-mine": ("Bloodskal Barrow", (20, -130)),  # north of the barrow
                   "raven-rock-mine": ("Raven Rock", (60, 90))}

# Military camps, ships and docks: positions judged from each page's directions (and the places
# those name), except where UESP or a Nirnroot cluster gives game coordinates.
MILITARY_CAMPS = {
    "eastmarch-imperial-camp": (6500, 2850),     # southeast of Mzulft, north of Stony Creek Cave
    "falkreath-imperial-camp": (2950, 3850),     # east-northeast of Glenmoril Coven, north of Knifepoint Ridge
    "hjaalmarch-imperial-camp": (3350, 1350),    # south of Ustengrav, northwest of Stonehills
    "pale-imperial-camp": (3800, 950),           # west of Dawnstar, northwest of Mzinchaleft
    "reach-imperial-camp": (720, 2200),          # south of Bthardamz, west of Karthwasten
    "rift-imperial-camp": (5300, 4350),          # south of Ivarstead, west of the Ruins of Bthalft
    "whiterun-imperial-camp": (2900, 2650),      # east of Rorikstead, west of Whiterun
    "windhelm-military-camp": (5800, 2150),      # east of Brandy-Mug Farm, by Windhelm's stables
    "winterhold-imperial-camp": (4650, 900),     # southeast of Dawnstar, northwest of Frostflow Lighthouse
    "falkreath-stormcloak-camp": (4150, 4100),   # east of Helgen
    "haafingar-stormcloak-camp": (1900, 1050),   # northeast of Dragon Bridge, south of the Statue to Meridia
    "hjaalmarch-stormcloak-camp": (3550, 1200),  # east of Ustengrav, west of Mzinchaleft
    "pale-stormcloak-camp": (5150, 2110),        # southeast of Bronze Water Cave, on Lake Yorgrim's south shore
    "reach-stormcloak-camp": (1320, 1900),       # west of Liar's Retreat, northeast of Karthwasten
    "rift-stormcloak-camp": (5450, 3580),        # northeast of Sarethi Farm, west of Rift Watchtower
    "solitude-military-camp": (2200, 880),       # west of Katla's Farm
    "whiterun-military-camp": (4000, 2920),      # east of Pelagia Farm, west of Honningbrew Meadery
    "whiterun-stormcloak-camp": (4580, 2950),    # south of the Ritual Stone, east of White River Watch
    "winterhold-stormcloak-camp": (6100, 1750),  # northeast of Windhelm, south of Snow Veil Sanctum
}
SHIPS = {
    "dainty-sload": ("Dainty Sload", 1),
    "dead-mans-dread": (1350, 330),              # Blackbone Isle, far west of Orphan's Tear (Creation Club)
    "helas-folly": (4700, 650),                  # northeast of Dawnstar, northwest of the Tower Stone
    "the-katariah": (2650, 900),                 # east of Solitude
    "the-north-wind": (6050, 2000),              # Windhelm's docks
    "northern-maiden": (6080, 2050),             # Windhelm's docks (it sails to Raven Rock)
    "orphans-tear": (1900, 560),                 # west of Ravenscar Hollow
    "pilgrims-trench": ("Pilgrim's Trench", 1),
    "red-wave": (2420, 900),                     # Solitude's docks
    "the-sea-squall": (4200, 780),               # Dawnstar's port
    "wreck-of-the-brinehammer": ("game", -2982, 119860),  # as for its Nirnroot
    "wreck-of-the-icerunner": ("game", -33500, 96500),    # as for its Nirnroot
    "wreck-of-the-pride-of-tel-vos": (5800, 820),  # due east of Winterhold, southwest of the Serpent Stone
    "wreck-of-the-winter-war": (6400, 1600),     # east-southeast of Snow Veil Sanctum, northeast of Yngol Barrow
    # (its page's Map Link lands far out to sea: the fit is weakest at the map's eastern edge)
}
SOLSTHEIM_SHIPS = {"wreck-of-the-strident-squall": ("Raven Rock", (60, 200))}  # south-southeast of Raven Rock
DOCKS = {
    "east-empire-company-warehouse": (2480, 870),  # the docks outside Solitude
    "icewater-jetty": (1350, 450),               # the coast below Castle Volkihar
    "riften-docks": (6716, 4420),                # beneath Riften
    "frostflow-lighthouse": (4900, 950),         # west-southwest of Winterhold, northeast of Driftshade Refuge
    "solitude-lighthouse": ("Solitude Lighthouse", 1),
}
SOLSTHEIM_DOCKS = {"northshore-landing": ("Castle Karstaag", (-200, 0))}  # west of Castle Karstaag

# Daedric shrines, towers and camps, from their pages' directions (and their neighbours' pages)
DAEDRIC_SHRINES = {
    "statue-to-meridia": "Statue to Meridia",
    "shrine-of-mehrunes-dagon": "Shrine of Mehrunes Dagon",
    "shrine-of-azura": "Shrine of Azura",
    "abandoned-house": ("Markarth", 2),          # in Markarth
    "reachcliff-cave": "Reachcliff Cave",
    "shrine-to-peryite": "Shrine to Peryite",
    "sacellum-of-boethiah": "Sacellum of Boethiah",
    "haemars-shame": "Haemar's Shame",
    "giants-grove": (6800, 4050),                # through Fallowstone Cave: northeast of Riften
    "shrine-of-nocturnal": ("Riften", 2),        # the Ragged Flagon's cistern, beneath Riften
}
TOWERS = {
    "pinefrost-tower": (1520, 1080),             # northwest of Dragon Bridge, south of Rimerock Burrow
    "widows-watch-ruins": (2000, 620),           # west-northwest of Solitude, northeast of Fort Hraggstad
    "myrwatch": (3150, 1520),                    # east of Morthal, west of Stonehills
    "snowpoint-beacon": (5000, 1350),            # southwest of Winterhold, east of Fort Fellhammer
    "bleakwind-bluff": (1850, 2300),             # northwest of Rorikstead
    "cradle-stone-tower": (1550, 3150),          # west of Bard's Leap Summit, east of Valthume
    "dead-crone-rock": "Dead Crone Rock",
    "sundered-towers": (1250, 2250),             # southeast of Karthwasten, northeast of Red Eagle Redoubt
    "whitewatch-tower": (4200, 2400),            # north-northeast of Whiterun, south of Loreius Farm
    "valtheim-towers": "Valtheim Towers",
    "abandoned-prison": (5420, 2450),            # southwest of Windhelm, north-northwest of Fort Amol
    "refugees-rest": (6450, 1950),               # east of Windhelm, northeast of the Sacellum of Boethiah
    "falkreath-watchtower": (3080, 3980),        # north of Falkreath, northeast of Roadside Ruins
    "bannermist-tower": (2650, 3900),            # northwest of Falkreath, south of Hunter's Rest
    "peaks-shade-tower": (3300, 4280),           # east of Falkreath, southwest of Pinewatch
    "south-skybound-watch": (3980, 3920),        # northeast of Helgen, west of Orphan Rock
    "rift-watchtower": (5400, 3850),             # east of Ivarstead, southwest of Clearspring Tarn
    "shors-watchtower": (6520, 3550),            # north-northeast of Shor's Stone, south of Cragslane Cavern
    "stendarrs-beacon": (6980, 4480),            # southeast of Riften, south of Black-Briar Lodge
    "nilheim": (5300, 3650),                     # east-northeast of Ivarstead, northwest of Sarethi Farm
}
CAMPS = {
    "robbers-gorge": (2350, 1750),               # west-southwest of Morthal, east-northeast of Broken Tower Redoubt
    "dragon-bridge-overlook": (1760, 1450),      # south of Dragon Bridge, north of Chillwind Depths
    "druadach-redoubt": (1000, 1650),            # south of Mor Khazgur, northeast of Bthardamz
    "karthspire": (1300, 2550),                  # east of Markarth, northwest of Old Hroldan Inn
    "halted-stream-camp": "Halted Stream Camp",
    "serpents-bluff-redoubt": (1850, 2800),      # southwest of Rorikstead, east of Old Hroldan Inn
    "knifepoint-ridge": "Knifepoint Ridge",
    "last-vigil": (7000, 3950),                  # northeast of Riften, southeast of Ruunvald Excavation
}
CAVES = {  # from their pages' directions; where another list already pins a cave, the same place
    "blackbone-isle-grotto": (1400, 360),        # on Blackbone Isle, by the Dead Man's Dread (Creation Club)
    "brinewater-grotto": (2450, 560),            # north of Solitude, southeast of Broken Oar Grotto
    "broken-oar-grotto": (2350, 480),            # north of Solitude, northwest of Brinewater Grotto
    "forebears-holdout": (1900, 1380),           # southeast of Dragon Bridge
    "pinemoon-cave": (1500, 820),                # northwest of Dragon Bridge, east of Volskygge
    "ravenscar-hollow": (2050, 500),             # northwest of Solitude
    "rimerock-burrow": (1150, 900),              # northwest of Dragon Bridge, south of Northwatch Keep
    "shadowgreen-cavern": (2200, 520),           # northwest of Solitude, east of Ravenscar Hollow
    "steepfall-burrow": (1250, 620),             # northwest of Dragon Bridge, east of Northwatch Keep
    "wolfskull-cave": (2000, 760),               # west of Solitude, southeast of Fort Hraggstad
    "brood-cavern": (2700, 1900),                # southwest of Morthal, southeast of Dead Men's Respite
    "chillwind-depths": (1850, 1600),            # south of Dragon Bridge, northwest of Robber's Gorge
    "movarths-lair": (3050, 1350),               # north-northeast of Morthal (as the unique items)
    "orotheim": (2450, 2000),                    # northeast of Rorikstead, southeast of Robber's Gorge
    "bronze-water-cave": (5200, 1950),           # west of Windhelm, east-southeast of Nightgate Inn
    "dimhollow-crypt": "Dimhollow Crypt",
    "duskglow-crevice": (4400, 1350),            # south of Dawnstar, east of Fort Dunstad
    "forsaken-cave": "Forsaken Cave",
    "bleakcoast-cave": (6000, 1000),             # east-southeast of Winterhold, northeast of Journeyman's Nook
    "bloodchill-cavern": (5200, 1400),           # southwest of Winterhold, east-southeast of Snowpoint Beacon
    "hobs-fall-cave": "Hob's Fall Cave",
    "iron-tusk-cave": (6350, 700),               # in Giant's Tooth, far northeast of Winterhold
    "septimus-signuss-outpost": "Septimus Signus's Outpost",
    "sightless-pit": (5400, 1250),               # south-southwest of Winterhold, west of the Shrine of Azura
    "stillborn-cave": (5750, 1300),              # south-southeast of Winterhold, north of Windhelm
    "yngvild": "Yngvild",
    "blind-cliff-cave": (1000, 2120),            # southwest of Karthwasten
    "brucas-leap-redoubt": (1500, 1420),         # southwest of Dragon Bridge, northeast of Harmugstahl
    "darkfall-cave": (1050, 1450),               # south of Mor Khazgur (as the quests)
    "gloomreach": (1700, 2900),                  # southeast of Old Hroldan Inn
    "liars-retreat": (1350, 1850),               # northeast of Karthwasten (as the unique items)
    "purewater-run": (620, 2800),                # south-southeast of Markarth, west of Dushnikh Yal
    "reachcliff-cave": "Reachcliff Cave",
    "reachwater-rock": (1038, 2508),             # east-southeast of Markarth (as the word walls)
    "rebels-cairn": (1550, 2420),                # northwest of Rorikstead, southeast of Sundered Towers
    "red-eagle-redoubt": (900, 2600),            # east of Markarth (as the unique items)
    "runoff-caverns": (1550, 2850),              # east-southeast of Valthume
    "soljunds-sinkhole": "Soljund's Sinkhole",
    "broken-fang-cave": (2700, 2750),            # southeast of Rorikstead, west-northwest of Sleeping Tree Camp
    "cold-rock-pass": (2750, 2100),              # south-southwest of Morthal, north of Rannveig's Fast
    "graywinter-watch": (4560, 2860),            # east of Whiterun (as the unique items)
    "redorans-retreat": (3500, 2550),            # west-northwest of Whiterun, north of Fort Greymoor
    "shimmermist-cave": (4450, 2380),            # northeast of Whiterun, east of Whitewatch Tower
    "swindlers-den": (2650, 2550),               # east of Rorikstead, south of Rannveig's Fast
    "white-river-watch": (4400, 2900),           # east-southeast of Whiterun (as the unique items)
    "cragslane-cavern": (6480, 3400),            # north of Shor's Stone, west of Ansilvund
    "cragwallow-slope": (6400, 2700),            # southeast of Windhelm, south of Narzulbur
    "cronvangr-cave": (5850, 2500),              # southwest of Kynesgrove, east of Mixwater Mill
    "eldergleam-sanctuary": (5750, 2750),        # south-southwest of Windhelm, east of Fort Amol
    "frostroot-cave": (6880, 3150),              # north of Kagrenzel
    "lost-knife-hideout": (5250, 3100),          # northeast of Ivarstead, southwest of Fort Amol
    "maras-eye-den": (5700, 2150),               # southwest of Windhelm, north of Mixwater Mill
    "snapleg-cave": (5400, 3600),                # northwest of Rift Watchtower, south-southeast of Darkwater Pass
    "stony-creek-cave": "Stony Creek Cave",
    "uttering-hills-cave": (5650, 2250),         # southwest of Windhelm (as the unique items)
    "bloated-mans-grotto": "Bloated Man's Grotto",
    "bonechill-passage": (3600, 4250),           # east of Falkreath, southwest of Helgen
    "brittleshin-pass": (3450, 3350),            # southwest of Whiterun, west of Bleak Falls Barrow
    "darkshade": (4800, 2600),                   # east of Whiterun, east of Valtheim Towers
    "glenmoril-coven": (2550, 3780),             # northwest of Falkreath, south of Bilegulch Mine
    "greywater-grotto": (3850, 4300),            # east of Falkreath, south of Helgen
    "haemars-shame": "Haemar's Shame",
    "halldirs-cairn": (2950, 4500),              # southwest of Falkreath, southeast of Cracked Tusk Keep
    "lost-echo-cave": (1350, 720),               # west of Solitude, south of Steepfall Burrow
    "moss-mother-cavern": (2750, 3700),          # northwest of Half-Moon Mill (as the unique items)
    "southfringe-sanctum": (4100, 4500),         # southeast of Helgen, south of Fort Neugrad
    "sunderstone-gorge": "Sunderstone Gorge",
    "boulderfall-cave": (6250, 3950),            # northwest of Riften, southeast of Clearspring Tarn
    "broken-helm-hollow": "Broken Helm Hollow",
    "clearspring-cave": (6300, 3700),            # between Shor's Stone and Snapleg Cave (as the unique items)
    "crystaldrift-cave": (6500, 4550),           # southwest of Riften, northeast of the Ruins of Rkund
    "darkwater-pass": (5500, 3350),              # south-southwest of Darkwater Crossing, northeast of Nilheim
    "fallowstone-cave": (6800, 4050),            # northeast of Riften: the way into Giant's Grove
    "gromms-pass": (6950, 4720),                 # south of Forelhost
    "honeystrand-cave": (5000, 3950),            # south of Ivarstead, northeast of the Alchemist's Shack
    "pinepeak-cavern": (4950, 3600),             # north of Ivarstead
    "red-scar-cavern": (6620, 3870),             # east of Shor's Stone (Creation Club)
    "rielle": (4900, 4300),                      # south of Arcwind Point
    "ruunvald-excavation": (6780, 3850),         # east of Shor's Stone, northeast of Fort Greenwall
    "tolvalds-cave": (6800, 3680),               # northeast of Shor's Stone, south-southeast of Ansilvund
    "nightingale-hall": (6750, 4650),            # directly south of Riften
}
SOLSTHEIM_CAVES = {  # Darkfall Passage is in the Forgotten Vale, which has no map here
    "ashfalls-tear": ("Raven Rock", (160, -180)),       # north of Raven Rock, southeast of Bloodskal Barrow
    "benkongerike": ("Skaal Village", (-700, 180)),     # southeast of Saering's Watch (as the word walls)
    "bristleback-cave": ("Raven Rock", (-40, -330)),    # north of Raven Rock, northwest of Broken Tusk Mine
    "castle-karstaag-caverns": ("Castle Karstaag", (70, 100)),  # northwest of Saering's Watch
    "castle-karstaag-ruins": ("Castle Karstaag", (-20, 40)),    # northwest of the caverns
    "coldcinder-cave": ("Raven Rock", (230, 90)),       # southeast of Raven Rock, north-northwest of Kolbjorn Barrow
    "frossel": ("Skaal Village", (30, -210)),           # north of Skaal Village, east of Haknir's Shoal
    "frostmoon-crag": ("Raven Rock", (480, -580)),      # south of Mount Moesring, north-northeast of Raven Rock
    "glacial-cave": ("Skaal Village", (-720, -60)),     # north of Benkongerike, east of Castle Karstaag Ruins
    "hrothmunds-barrow": ("Skaal Village", (-840, 320)),  # southwest of Benkongerike
}
LANDMARKS = {  # from their pages' directions; the mountain ranges at their labels on the map
    "blackbone-isle": (1300, 300),               # far west of Orphan's Tear
    "clearpine-pond": (1620, 740),               # northeast of Pinemoon Cave, west of the Statue to Meridia
    "weynon-stones": (4200, 1050),               # south of Dawnstar
    "shrouded-grove": (4850, 2000),              # west of Lake Yorgrim
    "giants-tooth": (6350, 700),                 # far northeast of Winterhold
    "wayward-pass": (4950, 1750),                # southwest of Winterhold, between Alftand and Nightgate Inn
    "bards-leap-summit": (1800, 3250),           # halfway between Markarth and Falkreath
    "deep-folk-crossing": (600, 1800),           # north-northwest of Bthardamz (as the quests)
    "druadach-mountains": (745, 1815),           # their label: westernmost Skyrim
    "reachwind-eyrie": (820, 2680),              # east-southeast of Markarth, west of Reachcliff Cave
    "sky-haven-temple": (1400, 2450),            # through the Karthspire cave
    "gjukars-monument": (2450, 2700),            # southeast of Rorikstead, west-northwest of Broken Fang Cave
    "throat-of-the-world": (4590, 3110),         # southeast of Whiterun
    "greenspring-hollow": (3300, 2800),          # west-northwest of Whiterun, southwest of Hamvir's Rest
    "cold-rock-pass": (2750, 2100),              # south-southwest of Morthal (as the caves)
    "velothi-mountains": (6707, 3272),           # their label: Skyrim's eastern border
    "maras-eye-pond": (5600, 2350),              # east of Gallows Rock, by Mara's Eye Den
    "witchmist-grove": (5950, 2600),             # north of Bonestrewn Crest, south of Kynesgrove
    "dunmeth-pass": (6300, 2150),                # east of Windhelm, at its label
    "jerall-mountains": (5054, 4471),            # their label: Skyrim's southern border
    "orphan-rock": (4100, 3900),                 # northeast of Helgen
    "ancestor-glade": (2750, 3700),              # reached through Moss Mother Cavern (as the quests)
    "evergreen-grove": (2750, 4150),             # northwest of Falkreath
    "brittleshin-pass": (3450, 3350),            # southwest of Whiterun (as the caves)
    "skybound-watch-pass": (4000, 3880),         # northeast of Helgen, west of Orphan Rock
    "ruins-of-bthalft": (5824, 4663),            # southeast of Ivarstead (as the quests)
    "ruins-of-rkund": (6380, 4700),              # southwest of Riften
    "autumnshade-clearing": (6200, 4050),        # north of Goldenglow Estate, southwest of Shor's Stone
    "clearspring-tarn": (6100, 3780),            # west of Shor's Stone
    "giants-grove": (6800, 4050),                # through Fallowstone Cave (as the Daedric shrines)
}
SOLSTHEIM_LANDMARKS = {
    "altar-of-thrond": ("Temple of Miraak", (-130, 200)),     # west of the Temple of Miraak
    "brodir-grove": ("Raven Rock", (230, -480)),              # northeast of Raven Rock (as the unique items)
    "frykte-peak": ("White Ridge Barrow", (190, -180)),       # just west of Saering's Watch
    "horker-island": "Horker Island",
    "hvitkald-peak": ("Raven Rock", (40, -560)),              # north of Raven Rock, west of the Abandoned Lodge
    "mortrag-peak": ("White Ridge Barrow", (40, -160)),       # north of White Ridge Barrow
    "mount-moesring": ("Raven Rock", (480, -780)),            # north of Frostmoon Crag
    "stalhrim-source": ("Castle Karstaag", (640, 120)),       # (as the stalhrim deposits)
    "headwaters-of-harstrad": ("Skaal Village", (-570, 290)),  # southeast of Benkongerike
    "moesring-pass": ("Temple of Miraak", (-80, -90)),        # northwest of the Temple of Miraak
}
SETTLEMENTS = {  # from their pages' directions; Japhet's Folly is its own worldspace, off the map
    "dragon-bridge": (1747, 1231),               # the town on the map
    "thalmor-embassy": (2250, 600),              # northwest of Solitude, east of Ironback Hideout
    "katlas-farm": (2300, 900),                  # southwest of Solitude, west of the East Empire Company Warehouse
    "lylvieve-familys-house": (1680, 1200),      # in Dragon Bridge
    "dragon-bridge-lumber-camp": (1800, 1270),   # in Dragon Bridge
    "solitude-sawmill": (2200, 980),             # southwest of Solitude
    "ironback-hideout": (1950, 620),             # west-northwest of Solitude
    "stonehills": (3450, 1500),                  # east of Morthal, west of Dimhollow Crypt
    "abandoned-shack": (2750, 1050),             # east-southeast of Solitude
    "meekos-shack": (2450, 1450),                # west-northwest of Morthal and Fort Snowhawk
    "dawnstar-sanctuary": (4120, 760),           # north of Dawnstar, on the shore (as the quests)
    "nightgate-inn": (5050, 1900),               # west of Windhelm, east of Shrouded Grove
    "loreius-farm": (4300, 2150),                # (as the quests)
    "angas-mill": ("game", 102440, 30783),       # (as the quests)
    "hall-of-the-vigilant": (4100, 1300),        # south-southwest of Dawnstar, northwest of Fort Dunstad
    "whistling-mine": "Whistling Mine",
    "karthwasten": (1220, 2000),                 # the town on the map
    "kolskeggr-mine": "Kolskeggr Mine",
    "left-hand-mine": "Left Hand Mine",
    "old-hroldan-inn": (1550, 2750),             # east of Markarth, southwest of Rorikstead
    "soljunds-sinkhole": "Soljund's Sinkhole",
    "salvius-farm": (720, 2480),                 # east of Markarth, north of Left Hand Mine
    "cliffside-retreat": (1550, 1700),           # south of Dragon Bridge, northeast of Liar's Retreat
    "riverwood": (3975, 3500),                   # the town on the map
    "rorikstead": (2090, 2570),                  # the town on the map
    "high-hrothgar": "High Hrothgar",
    "honningbrew-meadery": (4100, 2950),         # southeast of Whiterun, east of Pelagia Farm
    "cowflop-farmhouse": (2040, 2620),           # in Rorikstead
    "goldenhills-plantation": (2350, 2600),      # east of Rorikstead
    "lemkils-farmhouse": (2140, 2620),           # in Rorikstead
    "battle-born-farm": (4250, 2700),            # east of Whiterun, north of Chillfurrow Farm
    "chillfurrow-farm": (4250, 2820),            # east of Whiterun
    "pelagia-farm": (3900, 2950),                # south of Whiterun's stables (as the quests)
    "crabbers-shanty": (2800, 1720),             # southwest of Morthal
    "drelas-cottage": (3250, 2300),              # northwest of Dustman's Cairn
    "lunds-hut": (2000, 2300),                   # northwest of Rorikstead, east of Bleakwind Bluff
    "darkwater-crossing": (5900, 3100),          # south of Windhelm, west of Mistwatch
    "kynesgrove": (5950, 2400),                  # (as the quests)
    "brandy-mug-farm": (5720, 2120),             # by Windhelm's stables, west of the Windhelm camp
    "hlaalu-farm": (5850, 2080),                 # northeast of Windhelm's stables
    "hollyfrost-farm": (5960, 2100),             # east of Hlaalu Farm
    "mixwater-mill": (5650, 2450),               # southwest of Windhelm, southeast of Gallows Rock
    "riverside-shack": (5800, 2380),             # west-southwest of Kynesgrove
    "traitors-post": (6450, 2100),               # east of Windhelm, north of the Sacellum of Boethiah
    "helgen": (3880, 4060),                      # the town on the map
    "dark-brotherhood-sanctuary": (2650, 4280),  # west of Falkreath (as the quests)
    "corpselight-farm": ("Falkreath", 1),        # in Falkreath, behind Dead Man's Drink
    "half-moon-mill": (2850, 3800),              # (as the quests)
    "angis-camp": (3350, 4450),                  # (as the unique items)
    "anises-cabin": (3700, 3600),                # west-southwest of Riverwood, south of Bleak Falls Barrow
    "hunters-rest": (2750, 3800),                # northwest of Falkreath, west of Half-Moon Mill
    "pinewatch": (3450, 4150),                   # (as the quests)
    "ivarstead": (4950, 3790),                   # the town on the map
    "shors-stone": (6445, 3795),                 # the town on the map
    "black-briar-lodge": "Black-Briar Lodge",
    "goldenglow-estate": (6400, 4420),           # west of Riften, southeast of Faldar's Tooth
    "fellstar-farm": (4990, 3830),               # in Ivarstead
    "merryfair-farm": (6550, 4300),              # west of Riften's stables, north of Lake Honrich
    "sarethi-farm": (5500, 3780),                # east of Ivarstead, west of Shor's Stone
    "snow-shod-farm": (6650, 4700),              # south of Riften, west of Nightingale Hall
    "heartwood-mill": (6150, 4350),              # where the Treva meets Lake Honrich, west of Riften
    "alchemists-shack": (4900, 4050),            # south of Ivarstead, east of Haemar's Shame
    "frokis-shack": (5250, 4150),                # (as the quests)
    "redwater-den": (6050, 4050),                # northwest of Riften, west of Autumnshade Clearing
}
INNS = {  # a town's inn just off its pin (clear of the SPREAD slots); the two roadside inns as the settlements
    "four-shields-tavern": (1700, 1180),         # in Dragon Bridge
    "the-winking-skeever": (2334, 734),          # in Solitude
    "moorside-inn": (2864, 1512),                # in Morthal
    "nightgate-inn": (5050, 1900),               # west of Windhelm, east of Shrouded Grove
    "windpeak-inn": (4124, 797),                 # in Dawnstar
    "the-frozen-hearth": (5491, 824),            # in Winterhold
    "silver-blood-inn": (459, 2535),             # in Markarth
    "old-hroldan-inn": (1550, 2750),             # east of Markarth, southwest of Rorikstead
    "frostfruit-inn": (2090, 2520),              # in Rorikstead
    "sleeping-giant-inn": (3930, 3460),          # in Riverwood
    "the-bannered-mare": (3955, 2678),           # in Whiterun
    "braidwood-inn": (5910, 2360),               # in Kynesgrove
    "candlehearth-hall": (5862, 1936),           # in Windhelm
    "new-gnisis-cornerclub": (5982, 1936),       # in Windhelm, by the docks' Grey Quarter
    "dead-mans-drink": (3001, 4187),             # in Falkreath
    "the-bee-and-barb": (6656, 4293),            # in Riften
    "vilemyr-inn": (4910, 3750),                 # in Ivarstead
}
SOLSTHEIM_INNS = {"the-retching-netch": ("Raven Rock", (-50, -40))}
STABLES = {  # outside each city's gate
    "katlas-farm": (2300, 900),                  # southwest of Solitude, west of the East Empire Company Warehouse
    "solitude-stables": (2350, 870),             # southwest of Solitude, by Katla's Farm
    "markarth-stables": (640, 2610),             # outside Markarth, opposite the entrance
    "whiterun-stables": (3950, 2860),            # outside Whiterun's gates, north of Pelagia Farm
    "windhelm-stables": (5780, 2130),            # outside Windhelm, by Brandy-Mug Farm
    "riften-stables": (6700, 4225),              # outside Riften's northern gate, east of Merryfair Farm
}
SOLSTHEIM_SETTLEMENTS = {
    "skaal-village": "Skaal Village",
    "tel-mithryn-settlement": "Tel Mithryn",
    "thirsk-mead-hall": "Thirsk Mead Hall",
    "old-attius-farm": ("Raven Rock", (50, 110)),          # south-southeast of Raven Rock
    "abandoned-lodge": ("Raven Rock", (300, -380)),        # north-northeast of Raven Rock, southwest of Frostmoon Crag
    "hrodulfs-house": ("Kolbjorn Barrow", (270, 60)),      # southwest of Fort Frostmoth, southeast of Kolbjorn Barrow
    "ramshackle-trading-post": ("Raven Rock", (430, -580)),  # (as the unique items)
}
SOLSTHEIM_CAMPS = {
    "bujolds-retreat": ("Thirsk Mead Hall", (420, -80)),  # east of Thirsk Mead Hall, south-southeast of Skaal Village
    "haknirs-shoal": ("Skaal Village", (-220, -290)),     # north-northwest of Skaal Village
}

TREASURE = {  # where each map's chest is (the map itself is elsewhere: see the notes)
    "treasure-map-i": "Riverwood", "treasure-map-ii": "Valtheim Towers", "treasure-map-iii": "Solitude Lighthouse",
    "treasure-map-iv": "Pelagia Farm", "treasure-map-v": ("Lost Valley Redoubt", 1),
    "treasure-map-vi": ("Korvanjund", 1), "treasure-map-vii": "Gallows Rock", "treasure-map-viii": "Dragon Bridge",
    "treasure-map-ix": "Broken Helm Hollow", "treasure-map-x": ("Lady Stone", 1),
    "fort-neugrad-treasure-map": "Fort Neugrad", "velehk-sains-treasure-map": "Pilgrim's Trench",
}
SOLSTHEIM_TREASURE = {  # the map is at Haknir's Shoal, north-northwest of Skaal Village; its chests across the island
    "deathbrand-treasure-map": ("Skaal Village", (-220, -290)),
}

ARTIFACTS = {
    "azuras-star": "Shrine of Azura", "the-black-star": ("Winterhold", 1),  # Nelacar, at the Frozen Hearth
    "ebony-mail": "Sacellum of Boethiah", "masque-of-clavicus-vile": "Haemar's Shame",
    "oghma-infinium": "Septimus Signus's Outpost", "saviors-hide": "Bloated Man's Grotto",
    "ring-of-hircine": ("Falkreath", 1),  # Sinding hands it over in Falkreath Jail
    "volendrung": "Largashbur", "mehrunes-razor": "Shrine of Mehrunes Dagon",
    "ebony-blade": ("Whiterun", 1),  # Dragonsreach
    "dawnbreaker": "Kilkreath Ruins", "mace-of-molag-bal": ("Markarth", 1),  # the Abandoned House
    "ring-of-namira": "Reachcliff Cave",
    "skeleton-key": "Irkngthand",  # taken from Mercer Frey at the end of Blindsighted
    "spellbreaker": "Shrine to Peryite", "sanguine-rose": "Morvunskar",
    "wabbajack": ("Solitude", 1),  # the Pelagius Wing of the Blue Palace
    "skull-of-corruption": "Nightcaller Temple",
}


# Quest starts: where each quest is picked up (its giver, or where it begins when it follows on
# from another), judged from UESP's quest pages (their Giver and Loc). Names are places drawn
# above, cities, the Solstheim sketch's places, or other pins' names (a house, a camp, a ship).
# Quests that start anywhere or outside the map (Sovngarde, the Soul Cairn, Apocrypha, any
# tavern, the first Unusual Gem) get no pin. Pins at one place fan out around it (quest_ring).
QUEST_PLACE = {
    "College of Winterhold": (5560, 790),  # the college's island north of Winterhold
    "Helgen": (3880, 4060),              # the town Bart draws, south of Riverwood
    "Kynesgrove": (5950, 2400),          # south of Windhelm, west of Narzulbur
    "Sky Haven Temple": (1400, 2450),    # east of Markarth, through Karthspire
    "Karthwasten": (1220, 2000),         # the town Bart draws, northeast of Markarth
    "Dawnstar Sanctuary": (4120, 760),   # north of Dawnstar, on the shore
    "Loreius Farm": (4300, 2150),        # north of Whitewatch Tower, south of Blizzard Rest
    "Half-Moon Mill": (2850, 3800),      # southwest shore of Lake Ilinalta, west of the Lady Stone
    "Ancestor Glade": (2750, 3700),      # through Moss Mother Cavern, northwest of Half-Moon Mill
    "Froki's Shack": (5250, 4150),       # southeast of Ivarstead, east of Autumnwatch Tower
    "Darkfall Cave": (1050, 1450),       # south of Mor Khazgur
    "Anga's Mill": ("game", 102440, 30783),
}
QUEST_STARTS = {
    "civil-war-imperial": {
        "imperial-introductions": "Solitude", "joining-the-legion": "Solitude", "get-outfitted": "Solitude",
        "the-jagged-crown-imperial": "Solitude", "message-to-whiterun-imperial": "Solitude",
        "battle-for-whiterun-imperial": "Whiterun", "report-to-the-jarl-of-whiterun": "Whiterun",
        "a-false-front-imperial": "Pale Imperial Camp",
        "the-battle-for-fort-dunstad-imperial": "Pale Imperial Camp",
        "compelling-tribute-imperial": "Rift Imperial Camp",
        "the-battle-for-fort-greenwall-imperial": "Rift Imperial Camp",
        "rescue-from-fort-kastav": "Winterhold Imperial Camp",
        "the-battle-for-fort-snowhawk-imperial": "Hjaalmarch Imperial Camp",
        "the-battle-for-fort-neugrad": "Falkreath Imperial Camp",
        "the-battle-for-fort-sungard-imperial": "Reach Imperial Camp",
        "the-battle-for-fort-amol": "Eastmarch Imperial Camp", "battle-for-windhelm": "Eastmarch Imperial Camp",
    },
    "civil-war-stormcloak": {
        "joining-the-stormcloaks": "Windhelm", "the-jagged-crown-stormcloaks": "Windhelm",
        "message-to-whiterun-stormcloaks": "Windhelm", "battle-for-whiterun-stormcloaks": "Windhelm",
        "rescue-from-fort-neugrad": "Falkreath Stormcloak Camp",
        "compelling-tribute-stormcloaks": "Reach Stormcloak Camp",
        "the-battle-for-fort-sungard-stormcloaks": "Reach Stormcloak Camp", "a-false-front-stormcloaks": "Morthal",
        "the-battle-for-fort-snowhawk-stormcloaks": "Hjaalmarch Stormcloak Camp",
        "the-battle-for-fort-dunstad-stormcloaks": "Pale Stormcloak Camp",
        "the-battle-for-fort-kastav": "Winterhold Stormcloak Camp",
        "the-battle-for-fort-greenwall-stormcloaks": "Rift Stormcloak Camp",
        "the-battle-for-fort-hraggstad": "Haafingar Stormcloak Camp",
        "battle-for-solitude": "Haafingar Stormcloak Camp",
    },
    "college-of-winterhold": {
        "college-objective-quest": "College of Winterhold", "first-lessons": "College of Winterhold",
        "under-saarthal": "College of Winterhold", "hitting-the-books": "College of Winterhold",
        "good-intentions": "College of Winterhold", "revealing-the-unseen": "College of Winterhold",
        "containment": "Winterhold", "the-staff-of-magnus": "College of Winterhold",
        "the-eye-of-magnus": "College of Winterhold", "arniels-endeavor": "College of Winterhold",
        "brelynas-practice": "College of Winterhold", "jzargos-experiment": "College of Winterhold",
        "onmunds-request": "College of Winterhold", "out-of-balance": "College of Winterhold",
        "enchanting-pick-up": "College of Winterhold", "restocking-soul-gems": "College of Winterhold",
        "aftershock": "College of Winterhold", "rejoining-the-college": "College of Winterhold",
        "tolfdir-the-absent-minded": "College of Winterhold", "fetch-me-that-book": "College of Winterhold",
        "shalidors-insights": "College of Winterhold", "alteration-ritual-spell": "College of Winterhold",
        "conjuration-ritual-spell": "College of Winterhold", "destruction-ritual-spell": "College of Winterhold",
        "illusion-ritual-spell": "College of Winterhold", "restoration-ritual-spell": "College of Winterhold",
    },
    "companions": {
        "take-up-arms": "Jorrvaskr", "proving-honor": "Jorrvaskr", "the-silver-hand": "Jorrvaskr",
        "bloods-honor": "Jorrvaskr", "purity-of-revenge": "Jorrvaskr", "glory-of-the-dead": "Jorrvaskr",
    },
    "daedric-quests": {
        "the-black-star": "Shrine of Azura", "boethiahs-calling": "Sacellum of Boethiah",
        "a-daedras-best-friend": "Falkreath", "discerning-the-transmundane": "Septimus Signus's Outpost",
        "ill-met-by-moonlight": "Falkreath", "the-cursed-tribe": "Largashbur", "pieces-of-the-past": "Dawnstar",
        "the-whispering-door": "Whiterun", "the-break-of-dawn": "Statue to Meridia",
        "the-house-of-horrors": "Markarth", "the-taste-of-death": "Markarth", "the-only-cure": "Shrine to Peryite",
        "the-mind-of-madness": "Solitude", "waking-nightmare": "Dawnstar",
    },
    "dark-brotherhood": {
        "delayed-burial": "Loreius Farm", "innocence-lost": "Windhelm",
        "with-friends-like-these": "Dark Brotherhood Sanctuary", "sanctuary": "Dark Brotherhood Sanctuary",
        "mourning-never-comes": "Dark Brotherhood Sanctuary", "whispers-in-the-dark": "Dark Brotherhood Sanctuary",
        "the-silence-has-been-broken": "Volunruud", "bound-until-death": "Solitude",
        "breaching-security": "Dragon Bridge", "the-cure-for-madness": "Dawnstar Sanctuary",
        "recipe-for-disaster": "Markarth", "to-kill-an-empire": "Dark Brotherhood Sanctuary",
        "death-incarnate": "Dark Brotherhood Sanctuary", "hail-sithis": "Dawnstar Sanctuary",
        "kill-narfi": "Ivarstead", "kill-beitild": "Dawnstar", "kill-ennodius-papius": "Anga's Mill",
        "kill-hern": "Half-Moon Mill", "kill-lurbuk": "Morthal", "kill-deekus": "Hela's Folly",
        "kill-marandru-jo": "Dark Brotherhood Sanctuary", "kill-anoriath": "Whiterun",
        "kill-agnis": "Fort Greymoor", "kill-maluril": "Mzinchaleft", "kill-helvard": "Falkreath",
        "kill-safia": "East Empire Company Warehouse", "destroy-the-dark-brotherhood": "Dragon Bridge",
        "where-you-hang-your-enemys-head": "Dawnstar Sanctuary",
    },
    "dawnguard": {
        "dawnguard": "Fort Dawnguard", "awakening": "Dimhollow Crypt", "bloodline": "Dimhollow Crypt",
        "a-new-order": "Fort Dawnguard", "prophet-dawnguard": "Fort Dawnguard",
        "the-bloodstone-chalice": "Castle Volkihar", "prophet-vampire": "Castle Volkihar",
        "seeking-disclosure": "Fort Dawnguard", "scroll-scouting": "Septimus Signus's Outpost",
        "chasing-echoes": "Castle Volkihar", "unseen-visions": "Ancestor Glade",
        "touching-the-sky": "Darkfall Cave", "kindred-judgment": "Fort Dawnguard",
        "ancient-technology": "Fort Dawnguard", "bolstering-the-ranks": "Fort Dawnguard",
        "cleansing-light": "Fort Dawnguard", "hide-and-seek": "Fort Dawnguard",
        "hunting-the-monster": "Fort Dawnguard", "a-jarls-justice": "Fort Dawnguard",
        "lost-relic": "Fort Dawnguard", "preemptive-strike": "Fort Dawnguard", "rescue": "Fort Dawnguard",
        "amulets-of-night-power": "Castle Volkihar", "ancient-power": "Castle Volkihar",
        "culling-the-beast": "Castle Volkihar", "deceiving-the-herd": "Castle Volkihar",
        "destroying-the-dawnguard": "Castle Volkihar", "the-gift": "Castle Volkihar", "the-hunt": "Castle Volkihar",
        "new-allegiances": "Castle Volkihar", "protecting-the-bloodline": "Castle Volkihar",
        "rings-of-blood-magic": "Castle Volkihar", "lost-to-the-ages": "Arkngthamz",
    },
    "dragonborn": {
        "dragonborn": "Northern Maiden", "the-temple-of-miraak": "Temple of Miraak",
        "the-fate-of-the-skaal": "Skaal Village", "cleansing-the-stones": "Skaal Village",
        "the-path-of-knowledge": "Skaal Village", "the-gardener-of-men": "Skaal Village",
        "black-book-the-winds-of-change": "Raven Rock Mine",
        "the-final-descent": "Raven Rock Mine", "march-of-the-dead": "Raven Rock", "a-new-debt": "Raven Rock",
        "served-cold": "Raven Rock", "filial-bonds": "Raven Rock", "lost-legacy": "Skaal Village",
        "a-new-source-of-stalhrim": "Skaal Village", "azras-staffs": "Tel Mithryn",
        "black-book-the-hidden-twilight": "Tel Mithryn", "briarheart-necropsy": "Tel Mithryn",
        "experimental-subject-a": "Tel Mithryn", "from-the-ashes": "Tel Mithryn", "healing-a-house": "Tel Mithryn",
        "heart-stones": "Tel Mithryn", "lost-knowledge": "Tel Mithryn", "old-friends": "Tel Mithryn",
        "reluctant-steward": "Tel Mithryn", "telvanni-research": "Tel Mithryn", "wind-and-sand": "Tel Mithryn",
        "the-chief-of-thirsk-hall": "Thirsk Mead Hall", "retaking-thirsk": "Thirsk Mead Hall",
        "black-book-filament-and-filigree": "Kolbjorn Barrow", "black-book-the-sallow-regent": "White Ridge Barrow",
        "deathbrand": "Gyldenhul Barrow",
        "unearthed": "Kolbjorn Barrow",
    },
    "main-quest": {
        "unbound": "Helgen", "before-the-storm": "Riverwood", "bleak-falls-barrow": "Whiterun",
        "dragon-rising": "Whiterun", "the-way-of-the-voice": "Whiterun",
        "the-horn-of-jurgen-windcaller": "High Hrothgar", "a-blade-in-the-dark": "Riverwood",
        "diplomatic-immunity": "Riverwood", "a-cornered-rat": "Riften", "alduins-wall": "Riften",
        "the-throat-of-the-world": "High Hrothgar", "elder-knowledge": "Throat of the World",
        "alduins-bane": "Throat of the World", "the-fallen": "Throat of the World", "season-unending": "Whiterun",
        "paarthurnax": "Sky Haven Temple", "the-world-eaters-eyrie": "Whiterun",
       
    },
    "side-quests": {
        "no-one-escapes-cidhna-mine": "Cidhna Mine", "the-forsworn-conspiracy": "Markarth",
        "the-heart-of-dibella": "Karthwasten", "the-lost-expedition": "Nchuand-Zel", "laid-to-rest": "Morthal",
        "rising-at-dawn": "Morthal", "promises-to-keep": "Riften", "the-book-of-love": "Riften",
        "unfathomable-depths": "Riften", "lights-out": "Solitude", "tending-the-flames": "Solitude",
        "the-man-who-cried-wolf": "Solitude", "the-wolf-queen-awakened": "Solitude",
        "in-my-time-of-need": "Whiterun", "missing-in-action": "Whiterun", "the-blessings-of-nature": "Whiterun",
        "blood-on-the-ice": "Windhelm", "repairing-the-phial": "Windhelm", "rise-in-the-east": "Windhelm",
        "the-white-phial": "Windhelm", "the-golden-claw": "Riverwood", "kynes-sacred-trials": "Froki's Shack",
        "a-scroll-for-anska": "High Gate Ruins", "ancestral-worship": "Hillgrund's Tomb",
        "evil-in-waiting": "Valthume", "infiltration": "Treva's Watch", "repentance": "Darklight Tower",
        "siege-on-the-dragon-cult": "Forelhost", "silenced-tongues": "Volunruud",
        "the-pale-lady": "Frostmere Crypt", "forbidden-legend": "Folgunthur",
    },
    "thieves-guild": {
        "a-chance-arrangement": "Riften", "taking-care-of-business": "Riften", "loud-and-clear": "Riften",
        "dampened-spirits": "Riften", "scoundrels-folly": "Riften", "speaking-with-silence": "Snow Veil Sanctum",
        "hard-answers": "Understone Keep", "the-pursuit": "Riften", "trinity-restored": "Riften",
        "blindsighted": "Irkngthand", "darkness-returns": "Twilight Sepulcher", "under-new-management": "Riften",
        "the-numbers-job": "Riften", "the-fishing-job": "Riften", "the-bedlam-job": "Riften",
        "the-burglary-job": "Riften", "the-shill-job": "Riften", "the-sweep-job": "Riften",
        "the-heist-job": "Riften", "silver-lining": "Riften", "the-dainty-sload": "Riften",
        "imitation-amnesty": "Riften", "summerset-shadows": "Riften", "meet-the-family": "Riften",
        "reparations": "Riften", "the-litany-of-larceny": "Riften",
        "toying-with-the-dead": "Riften", "thieves-guild-caravan-fence-quest": "Riften", "valds-debt": "Riften",
        "paid-in-full": "Raven Rock",
    },
}


# Unique weapons and armour: where each lies or who has it, from its UESP page's description; places
# named as for quest starts. A set's pieces fan out around their place. No pin for the arrows (made
# in the Forgotten Vale), Karliah's Bow, General Tullius' Armor and Ulfric's Bracers (worn by their
# owners), the Dragon Priest Dagger (in several places) and the Woodsman's Friend (by a dead
# woodcutter the page doesn't place).
UNIQUE_PLACE = {
    "Angi's Camp": (3350, 4450),          # the mountains southeast of Falkreath
    "Clearspring Cave": (6300, 3700),     # between Shor's Stone and Snapleg Cave
    "Graywinter Watch": (4560, 2860),     # east of Whiterun, under the Ritual Stone
    "White River Watch": (4400, 2900),    # east-southeast of Whiterun, southwest of the Ritual Stone
    "Journeyman's Nook": ("game", 125603, 86720),
    "Rundi's camp": (5800, 950),          # east-southeast of Winterhold
    "Orphan Rock": (4100, 3900),          # northeast of Helgen
    "Red Eagle Redoubt": (900, 2600),     # east of Markarth
    "Movarth's Lair": (3050, 1350),       # north-northeast of Morthal
    "Uttering Hills Cave": (5650, 2250),  # southwest of Windhelm, east of Raldbthar
    "Liar's Retreat": (1350, 1850),       # northeast of Karthwasten
    "Moss Mother Cavern": (2750, 3700),   # northwest of Half-Moon Mill
    "Ramshackle Trading Post": ("solstheim", 1250, 1750),  # south of Kagrumez, which is south of Miraak's temple
    "Brodir Grove": ("solstheim", 1050, 1850),  # northeast of Raven Rock, west of the trading post
    "Fahlbtharz": ("solstheim", 1100, 2150),    # east of the Water Stone
}
UNIQUE = {
    "drainblood-battleaxe": "Labyrinthian", "the-rueful-axe": "Haemar's Shame",
    "steel-battleaxe-of-fiery-souls": "Ironbind Barrow",
    "angis-bow": "Angi's Camp", "bow-of-the-hunt": "Clearspring Cave", "drainspell-bow": "Labyrinthian",
    "firiniels-end": "Solitude", "frokis-bow": "Graywinter Watch", "glass-bow-of-the-stag-prince": "Ramshackle Trading Post",
    "zephyr": "Arkngthamz",
    "blade-of-sacrifice": "Sacellum of Boethiah", "blade-of-woe": "Dark Brotherhood Sanctuary", "bloodthorn": "Hag's End",
    "borvirs-dagger": "Journeyman's Nook", "nettlebane": "Orphan Rock", "rundis-dagger": "Rundi's camp",
    "shiv": "Cidhna Mine", "valdrs-lucky-dagger": "Moss Mother Cavern",
    "stormfang": "Brodir Grove", "horksbane": "Horker Island", "hoarfrost": "Kolbjorn Barrow",
    "notched-pickaxe": "Throat of the World",
    "bloodscythe": "Gyldenhul Barrow", "bolars-oathblade": "Bloated Man's Grotto", "drainheart-sword": "Labyrinthian",
    "eduj": "Volunruud", "ghostblade": "Ansilvund", "master-sword": "Throat of the World",
    "red-eagles-bane": "Red Eagle Redoubt", "soulrender": "Gyldenhul Barrow", "windshear": "The Katariah",
    "okin": "Volunruud", "poachers-axe": "Halted Stream Camp",
    "aegisbane": "Windhelm", "champions-cudgel": "Fort Frostmoth", "the-longhammer": "Liar's Retreat",
    "trollsbane": "Valthume",
    **{f"ahzidals-{p}": "Kolbjorn Barrow" for p in
       ["armor-of-retribution", "boots-of-waterwalking", "gauntlets-of-warding", "helm-of-vision"]},
    "ancient-helmet-of-the-unburned": "Labyrinthian",
    **{f"ancient-shrouded-{p}": "Hag's End" for p in ["armor", "boots", "cowl", "gloves"]},
    **{f"blackguards-{p}": "Raven Rock" for p in ["armor", "boots", "gloves", "hood"]},
    **{f"deathbrand-{p}": "Earth Stone" for p in ["armor", "boots", "gauntlets", "helm"]},
    "diadem-of-the-savant": "Shalidor's Maze", "gilded-wristguards": "The Katariah", "gloves-of-the-pugilist": "Riften",
    **{f"guild-masters-{p}": "Riften" for p in ["armor", "boots", "gloves", "hood"]},
    "helm-of-yngol": "Yngol Barrow", "ironhand-gauntlets": "White River Watch",
    **{f"linwes-{p}": "Uttering Hills Cave" for p in ["armor", "boots", "gloves", "hood"]},
    "movarths-boots": "Movarth's Lair",
    **{f"{p}-of-the-old-gods": "Cidhna Mine" for p in ["armor", "boots", "gauntlets", "helmet"]},
    "predators-grace": "Hag's End",
    **{f"shrouded-{p}": "Dark Brotherhood Sanctuary" for p in ["armor", "boots", "cowl", "gloves"]},
    **{f"thieves-guild-{p}": "Riften" for p in ["armor", "boots", "gloves", "hood"]},
    "torturers-hood": "Helgen", "tumblerbane-gloves": "Dawnstar Sanctuary", "visage-of-mzund": "Fahlbtharz",
}

SPREAD = [(0, 0), (90, 60), (-90, 60), (0, 110)]


def where(spec, places: dict | None = None) -> tuple[float, float]:
    if places is not None:
        if isinstance(spec, tuple):  # (place, (dx, dy))
            (x, y), (dx, dy) = places[spec[0]], spec[1]
            return x + dx, y + dy
        return places[spec]
    if isinstance(spec, tuple) and spec[0] == "game":  # ("game", x, y): game coordinates
        return game_to_map(spec[1], spec[2])
    if isinstance(spec, tuple) and all(isinstance(v, (int, float)) for v in spec):  # (x, y): map units
        return spec
    if isinstance(spec, tuple):
        name, n = spec
        x, y = CITY.get(name) or PLACE[name]
        dx, dy = SPREAD[n]
        return x + dx, y + dy
    return PLACE[spec]


def pins(checklist: Path, placed: dict, map_id: str | None = None, places: dict | None = None) -> list[dict]:
    data = yaml.safe_load(checklist.read_text(encoding="utf-8"))
    items = {i["id"]: i for s in data["sections"] for i in s["items"]}
    unknown = set(placed) - set(items)
    if unknown:
        raise SystemExit(f"{checklist.name}: no entries {sorted(unknown)}")
    out = []
    for item_id, spec in placed.items():
        x, y = where(spec, places)
        item = items[item_id]
        pin = {"id": item_id, "name": item["name"]}
        if map_id:
            pin["map"] = map_id
        pin["pos"] = [-float(y), float(x)]
        if item.get("notes"):
            pin["notes"] = item["notes"]
        if item.get("links"):
            pin["links"] = item["links"]
        out.append(pin)
    return out


def quest_ring(k: int) -> tuple[float, float]:
    """The k-th quest pin's offset from its place: rings of 8, 16, 24... pins, each wider."""
    ring = 0
    while k >= 8 * (ring + 1):
        k -= 8 * (ring + 1)
        ring += 1
    angle = 2 * math.pi * k / (8 * (ring + 1))
    r = 45 + 35 * ring
    return r * math.sin(angle), -r * math.cos(angle)


def find_place(name: str, named: dict[str, tuple[str | None, float, float]]) -> tuple[str | None, float, float]:
    """(map, x, y) for a place name: a city, a place above, one added for quests or unique items
    (("game", x, y) for game coordinates, ("solstheim", x, y) on the Solstheim sketch), a place
    the Solstheim sketch draws, or another pin's name."""
    if name in CITY or name in PLACE:
        return (None, *(CITY.get(name) or PLACE[name]))
    spec = QUEST_PLACE.get(name) or UNIQUE_PLACE.get(name)
    if spec:
        if spec[0] == "game":
            return (None, *game_to_map(*spec[1:]))
        return ("solstheim", *spec[1:]) if spec[0] == "solstheim" else (None, *spec)
    if name in solstheim.PLACES:
        return ("solstheim", *solstheim.PLACES[name])
    if name in named:
        return named[name]
    raise SystemExit(f"no place {name!r}")


def ring_pins(checklist: Path, placed: dict[str, str], named: dict, used: dict, lead: str) -> list[dict]:
    """A pin per entry at its named place, fanned out around places with several (quest_ring);
    the notes start with lead and the place ("Starts at Riften.")."""
    data = yaml.safe_load(checklist.read_text(encoding="utf-8"))
    items = {i["id"]: i for s in data["sections"] for i in s["items"]}
    if unknown := set(placed) - set(items):
        raise SystemExit(f"{checklist.name}: no entries {sorted(unknown)}")
    out = []
    for item_id, name in placed.items():
        map_id, x, y = find_place(name, named)
        k = used.get((map_id, x, y), 0)
        used[(map_id, x, y)] = k + 1
        dx, dy = quest_ring(k)
        item = items[item_id]
        pin = {"id": item_id, "name": item["name"]}
        if map_id:
            pin["map"] = map_id
        pin["pos"] = [-float(y + dy), float(x + dx)]
        pin["notes"] = f"{lead} {name}." + (f" {item['notes']}" if item.get("notes") else "")
        if item.get("links"):
            pin["links"] = item["links"]
        out.append(pin)
    return out


def quest_pins(mode: Path, named: dict[str, tuple[str | None, float, float]]) -> dict[str, list[dict]]:
    """Quest start pins by quest line. named holds the other pins' places by name, for the
    houses, camps and ships quests start at."""
    used: dict[tuple, int] = {}
    return {line: ring_pins(mode / "checklists" / f"quests-{line}.yaml", starts, named, used, "Starts at")
            for line, starts in QUEST_STARTS.items()}

def _solve(m: list[list[float]], v: list[float]) -> list[float]:
    """Solve m x = v (3 x 3) by Gaussian elimination."""
    a = [row[:] + [b] for row, b in zip(m, v)]
    for i in range(3):
        p = max(range(i, 3), key=lambda r: abs(a[r][i]))
        a[i], a[p] = a[p], a[i]
        for r in range(i + 1, 3):
            f = a[r][i] / a[i][i]
            a[r] = [x - f * y for x, y in zip(a[r], a[i])]
    x = [0.0] * 3
    for i in (2, 1, 0):
        x[i] = (a[i][3] - sum(a[i][j] * x[j] for j in range(i + 1, 3))) / a[i][i]
    return x


def _fit() -> tuple[list[float], list[float], dict[str, tuple[float, float]]]:
    """The least-squares affine map from game coordinates to map units over GAME_ANCHORS, and what
    it misses each anchor by."""
    rows = [(gx, gy, 1.0) for gx, gy in GAME_ANCHORS.values()]
    to = [CITY.get(n) or PLACE[n] for n in GAME_ANCHORS]
    m = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    fx = _solve(m, [sum(r[i] * t[0] for r, t in zip(rows, to)) for i in range(3)])
    fy = _solve(m, [sum(r[i] * t[1] for r, t in zip(rows, to)) for i in range(3)])
    miss = {n: (t[0] - (fx[0] * r[0] + fx[1] * r[1] + fx[2]), t[1] - (fy[0] * r[0] + fy[1] * r[1] + fy[2]))
            for n, r, t in zip(GAME_ANCHORS, rows, to)}
    return fx, fy, miss


_FIT = _fit()
FALLOFF = 40000.0  # game units over which an anchor's correction fades


def game_to_map(gx: float, gy: float) -> tuple[float, float]:
    """Map units for game coordinates: the affine fit, bent towards each anchor's own position
    (inverse-distance weights) because the map is drawn, not surveyed. At an anchor it gives the
    anchor's position, so a copy at a place lands where that place's other pins are."""
    fx, fy, miss = _FIT
    x, y = fx[0] * gx + fx[1] * gy + fx[2], fy[0] * gx + fy[1] * gy + fy[2]
    wsum, cx, cy = 1 / FALLOFF ** 2, 0.0, 0.0
    for n, (ax, ay) in GAME_ANCHORS.items():
        w = 1 / ((gx - ax) ** 2 + (gy - ay) ** 2 + 1.0)
        wsum += w
        cx += w * miss[n][0]
        cy += w * miss[n][1]
    return x + cx / wsum, y + cy / wsum


# Shrines of the Divines and dragon mounds: UESP gives game coordinates for most (fitted through
# game_to_map). The rest are inside a temple, Hall of the Dead or dungeon, so they go at that
# place (fanned out where several share it), or on the Solstheim sketch by hand.
SHRINE_AT = {
    "akatosh-fort-sungard-shrine": "Fort Sungard", "kynareth-fort-sungard": "Fort Sungard",
    "talos-fort-sungard": "Fort Sungard",
    "arkay-falkreath-hall-of-the-dead": "Falkreath", "arkay-markarth-hall-of-the-dead": "Markarth",
    "arkay-riften-hall-of-the-dead": "Riften", "arkay-solitude-hall-of-the-dead": "Solitude",
    "arkay-whiterun-hall-of-the-dead": "Whiterun", "arkay-windhelm-hall-of-the-dead": "Windhelm",
    "arkay-druadach-redoubt": "Druadach Redoubt", "auriel-darkfall-cave": "Darkfall Cave",
    "dibella-temple-of-dibella": "Markarth", "dibella-broken-tower-redoubt": "Broken Tower Redoubt",
    "dibella-morvunskar": "Morvunskar", "dibella-haelgas-bunkhouse": "Riften",
    "julianos-fellglow-keep": "Fellglow Keep", "talos-fellglow-keep": "Fellglow Keep",
    "julianos-harmugstahl": "Harmugstahl", "kynareth-temple-of-kynareth": "Whiterun",
    "kynareth-wreck-of-the-brinehammer": "Wreck Of The Brinehammer",
    "kynareth-crystaldrift-cave": "Crystaldrift Cave", "mara-nightcaller-temple": "Nightcaller Temple",
    "mara-temple-of-mara": "Riften", "stendarr-fort-greenwall": "Fort Greenwall",
    "stendarr-stendarrs-beacon": "Stendarr's Beacon", "stendarr-hall-of-the-vigilant": "Hall of the Vigilant",
    "talos-windhelm-temple-of-talos": "Windhelm", "talos-riften": "Riften", "talos-whiterun": "Whiterun",
    "talos-markarth-shrine-of-talos": "Markarth",
}
SHRINE_SPOT = {  # (map, x, y) by hand
    "zenithar-four-skull-lookout": (None, 750, 2200),  # northeast of Markarth, west of Four Skull Lookout
    "kynareth-wilderness-shrine": ("solstheim", 760, 2390),  # north of the Earth Stone, behind Severin Manor
    "zenithar-solstheim-shrine": ("solstheim", 1400, 1650),  # northeast of Frostmoon Crag
}
NO_SHRINE_PIN = {"auriel-inner-sanctum"}  # in the Forgotten Vale, which has no map here
MOUND_SPOT = {
    "frozen-shoals": ("solstheim", 2450, 600),     # the frozen shoals off the northeast coast, by Horker Island
    "temple-foothills": ("solstheim", 1450, 1180),  # the foothills by the Temple of Miraak
}


def located_pins(checklist: Path, entries: list[dict], at: dict, spot: dict, skip: set, named: dict) -> list[dict]:
    """A pin per checklist entry: at its game coordinates, else at a named place (fanned out),
    else at a hand position. Every entry must be placed or in skip."""
    data = yaml.safe_load(checklist.read_text(encoding="utf-8"))
    items = {i["id"]: i for s in data["sections"] for i in s["items"]}
    used: dict[tuple, int] = {}
    out = []
    for e in entries:
        if e["id"] in skip:
            continue
        if "game" in e:
            map_id, (x, y) = None, game_to_map(*e["game"])
        elif e["id"] in spot:
            map_id, x, y = spot[e["id"]]
        elif e["id"] in at:
            map_id, x, y = find_place(at[e["id"]], named)
            k = used.get((map_id, x, y), 0)
            used[(map_id, x, y)] = k + 1
            dx, dy = quest_ring(k)
            x, y = x + dx, y + dy
        else:
            raise SystemExit(f"{checklist.name}: no place for {e['id']}")
        item = items[e["id"]]
        pin = {"id": e["id"], "name": item["name"]}
        if map_id:
            pin["map"] = map_id
        pin["pos"] = [-round(float(y), 1), round(float(x), 1)]
        if item.get("notes"):
            pin["notes"] = item["notes"]
        pin["links"] = item["links"]
        out.append(pin)
    return out


def fan(k: int) -> tuple[float, float]:
    """The k-th offset (k >= 1) of a sunflower spiral, for pins sharing one place."""
    r, a = 55 * math.sqrt(k), k * 2.39996
    return r * math.cos(a), r * math.sin(a)


def _importer():
    spec = importlib.util.spec_from_file_location("import_skyrim_uesp", Path(__file__).parent / "import_skyrim_uesp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# Places a copy names that sit at a position above under another name.
ALIASES = {"College of Winterhold": "Winterhold", "The Midden": "Winterhold", "The Midden Dark": "Winterhold"}


def copy_spot(t, part: str) -> tuple[str | None, object]:
    """Where one copy of a book goes: (map id or None for the main map, (x, y)) or (None, None)."""
    if m := re.search(r"\{\{Map Link\|([^}]*)\}\}", part):
        kv = dict(x.split("=", 1) for x in m.group(1).split("|") if "=" in x)
        if not kv.get("map") and "x" in kv and "y" in kv:
            return None, ("game", game_to_map(float(kv["x"]), float(kv["y"])))
    names = [m.group(1).split(":", 1)[-1].strip() for m in t.LINK.finditer(part)]
    names = [ALIASES.get(n, n) for n in names]
    if names and names[0] in PLACE:
        return None, ("place", names[0])
    if city := next((n for n in names if n in CITY), None):
        return None, ("place", city)
    if place := next((n for n in names if n in solstheim.PLACES), None):
        return "solstheim", ("place", place)
    return None, None


def book_pins(uesp: Path) -> tuple[list[dict], int, int]:
    """A pin per copy of each skill book that can be placed; returns (pins, copies, books pinned)."""
    t = _importer()
    data = t.Data(uesp)
    out, copies, books, crowd = [], 0, set(), {}
    for name in data.book_titles():
        title = f"Skyrim:{name}"
        loc = t.template_field(data.page(title), "loc") or ""
        book = t.slug(t.book_name(name))
        n = 0
        for part in re.split(r"^\*", loc, flags=re.M):
            if not t.plain(part):
                continue
            copies += 1
            map_id, spot = copy_spot(t, part)
            if spot is None:
                continue
            if spot[0] == "game":
                x, y = spot[1]
            else:
                places = solstheim.PLACES if map_id else {**CITY, **PLACE}
                k = crowd[(map_id, spot[1])] = crowd.get((map_id, spot[1]), 0) + 1
                (x, y), (dx, dy) = places[spot[1]], fan(k)
                x, y = x + dx, y + dy
            n += 1
            pin = {"id": f"{book}-{n}", "name": t.book_name(name)}
            if map_id:
                pin["map"] = map_id
            pin |= {"pos": [-round(y, 1), round(x, 1)], "notes": t.plain(part), "links": [t.link(title)], "item": book}
            out.append(pin)
            books.add(book)
    return out, copies, len(books)


# Shadowmarks are in cities, which Bart's map draws as a crest. UESP places Whiterun's and Riften's
# on its own city maps (pixels); those keep their layout, shrunk to MARK_SCALE map units a pixel and
# centred on the crest. Marks off those maps, and every other place's, fan out around the crest.
MARK_SCALE = 0.5
MARK_PLACES = {"Raven Rock (Dragonborn)": ("solstheim", "Raven Rock")}


def mark_pins(uesp: Path, checklist: Path) -> list[dict]:
    """A pin per Shadowmark (two for an entry UESP marks twice on its map, the second naming the
    entry with item:)."""
    t = _importer()
    sections, spots = t.shadowmarks(t.Data(uesp, pages=False))
    entries = {i["id"]: i for s in yaml.safe_load(checklist.read_text(encoding="utf-8"))["sections"]
               for i in s["items"]}
    out = []
    for section in sections:
        map_id, place = MARK_PLACES.get(section["name"], (None, section["name"]))
        cx, cy = (solstheim.PLACES if map_id else {**CITY, **PLACE})[place]
        mapped = [xy for i in section["items"] for xy in spots.get(i["id"], [])]
        mx = sum(x for x, _ in mapped) / len(mapped) if mapped else 0
        my = sum(y for _, y in mapped) / len(mapped) if mapped else 0
        # Fanned pins start just outside the laid-out ones (fan(k) is 55 * sqrt(k) out).
        reach = max((math.hypot(x - mx, y - my) * MARK_SCALE for x, y in mapped), default=-40)
        k = math.ceil(((reach + 40) / 55) ** 2) - 1
        for item in section["items"]:
            entry = entries[item["id"]]
            where = [(cx + (x - mx) * MARK_SCALE, cy + (y - my) * MARK_SCALE) for x, y in spots.get(item["id"], [])]
            if not where:
                k += 1
                dx, dy = fan(k)
                where = [(cx + dx, cy + dy)]
            for n, (x, y) in enumerate(where):
                pin = {"id": item["id"] if n == 0 else f"{item['id']}-mark-{n + 1}", "name": entry["name"]}
                if map_id:
                    pin["map"] = map_id
                pin["pos"] = [-round(y, 1), round(x, 1)]
                pin |= {"notes": entry["notes"], "links": entry["links"]}
                if n:
                    pin["item"] = item["id"]
                out.append(pin)
    return out


MARK_HEADER = ("# Generated by tools/skyrim_pins.py from UESP's Skyrim:Shadowmarks (Thieves Guild): around each\n"
               "# city's crest, Whiterun's and Riften's laid out as on UESP's city maps (see the tool). Notes and\n"
               "# links adapted from UESP (CC BY-SA 2.5). Re-running the tool overwrites this file.\n")


HEADER = ("# Generated by tools/skyrim_pins.py: approximate positions placed by hand on Bart's map and the\n"
          "# Solstheim sketch (see the tool); notes and links from the checklist, adapted from UESP\n"
          "# (CC BY-SA 2.5). Re-running the tool overwrites this file.\n")


# Nirnroot: the clusters UESP's Skyrim:Nirnroot page names (3 or more plants; 78 of the 166 plants,
# in 19 of 85 places). (id, place as UESP names it, plants, where): where is a position in map
# units judged from UESP's directions, or ("game", x, y) for game coordinates from a skill book
# copy's Map Link at or near the place. UESP gives Map Links for the Mor Khazgur and Rimerock
# clusters, but the fit puts them off the coast there, so those are placed by hand.
NIRNROOT = [
    ("northwatch-keep", "Northwatch Keep", 13, (1000, 600)),  # the northwest coast, north of Rimerock Burrow
    ("sarethi-farm", "Sarethi Farm", 9, ("game", 95000, -63000)),           # east of Ivarstead
    ("steepfall-burrow", "Steepfall Burrow", 6, ("game", -128500, 113500)),  # northwest of a tower a copy names
    ("dawnstar-sanctuary", "Dawnstar Sanctuary", 5, (4120, 690)),          # north of Dawnstar, on the shore
    ("brucas-leap-redoubt", "Bruca's Leap Redoubt", 4, ("game", -122000, 66000)),  # southwest of Dragon Bridge
    ("evergreen-grove", "Evergreen Grove", 4, ("game", -50688, -67524)),    # a copy at its altar
    ("abandoned-shack", "Abandoned Shack", 3, ("game", -33500, 90500)),     # northwest of a copy southeast of it
    ("bleakcoast-cave", "Bleakcoast Cave", 3, ("game", 147241, 91135)),     # 420 ft north of a copy
    ("bleakwind-basin", "Bleakwind Basin", 3, (3800, 2700)),               # west of Whiterun
    ("brinewater-grotto", "Brinewater Grotto", 3, (2400, 540)),            # north of Solitude
    ("broken-oar-grotto", "Broken Oar Grotto", 3, (2290, 500)),            # northwest of Brinewater Grotto
    ("gloomreach", "Gloomreach", 3, ("game", -100000, -12000)),             # southeast of Old Hroldan Inn
    ("heartwood-mill", "Heartwood Mill", 3, (5980, 4330)),                 # where the Treva meets Lake Honrich
    ("mor-khazgur", "1120 feet northwest of Mor Khazgur", 3, (960, 1100)),  # Bart's map squeezes the far west: by hand
    ("ravenscar-hollow", "Ravenscar Hollow", 3, (2050, 560)),              # northwest of Solitude
    ("redorans-retreat", "Redoran's Retreat", 3, (3400, 2560)),            # south of Dustman's Cairn
    ("rimerock-burrow", "870 feet west-northwest of Rimerock Burrow", 3, (980, 800)),  # south of Northwatch Keep, by hand
    ("wreck-of-the-brinehammer", "Wreck Of The Brinehammer", 3, ("game", -2982, 119860)),  # a copy in its hold
    ("wreck-of-the-icerunner", "Wreck of the Icerunner", 3, ("game", -33500, 96500)),  # north of the Abandoned Shack
]


def nirnroot_pins() -> list[dict]:
    out = []
    for pid, place, n, where in NIRNROOT:
        x, y = game_to_map(where[1], where[2]) if where[0] == "game" else where
        page = re.sub(r"^\d+ feet [a-z-]+ of ", "", place)
        out.append({"id": pid, "name": f"Nirnroot ({n})", "pos": [-round(y, 1), round(x, 1)],
                    "notes": f"{n} Nirnroot plants around {place}.",
                    "links": ["https://en.uesp.net/wiki/Skyrim:" + page.replace(" ", "_"),
                              "https://en.uesp.net/wiki/Skyrim:Nirnroot"]})
    return out


# Stalhrim: the deposits UESP's Skyrim:Stalhrim lists, all on Solstheim (19 in 7 places). They
# regrow, so like Nirnroot they're a layer that isn't counted. (id, place, deposits, details,
# where on the Solstheim sketch: a place there and an offset).
STALHRIM = [
    ("stalhrim-source", "Stalhrim Source", 10, "Found in a hollow at the site.",
     ("Castle Karstaag", (640, 120))),   # east of Broken Tusk Mine, southwest of Mortrag Peak
    ("gyldenhul-barrow", "Gyldenhul Barrow", 2, "In the entrance chamber; one must be mined to go further in.",
     ("Horker Island", (0, 0))),
    ("kolbjorn-barrow", "Kolbjorn Barrow", 2, "One just before the chambers of Ahzidal's fight, one in the chamber "
     "with the rising staircase, after Ahzidal's and the Black Book's chambers.", ("Kolbjorn Barrow", (0, -90))),
    ("horker-stalhrim-island", "an unnamed island northeast of Northshore Landing", 2,
     "Two sarcophagi, a deposit in each, half sunk in the ice.", ("Castle Karstaag", (120, -220))),
    ("benkongerike", "Benkongerike", 1, "In a sarcophagus in the bottom west corner of the room before the word "
     "wall's; it's very dark there, so bring a light.", ("White Ridge Barrow", (560, -110))),
    ("bloodskal-barrow", "Bloodskal Barrow", 1, "In a hidden room behind the waterfall in Raven Rock Mine.",
     ("Bloodskal Barrow", (0, -90))),
    ("raven-rock-mine", "Raven Rock Mine", 1, "In a room at the bottom of the mine shaft.", ("Raven Rock", (0, -90))),
]


def stalhrim_pins() -> list[dict]:
    out = []
    for pid, place, n, details, (near, (dx, dy)) in STALHRIM:
        x, y = solstheim.PLACES[near]
        page = "Unmarked_Places#Horker_Stalhrim_Island" if place.startswith("an ") else place.replace(" ", "_")
        out.append({"id": pid, "name": f"Stalhrim ({n})", "map": "solstheim", "pos": [-(y + dy), x + dx],
                    "notes": f"{n} stalhrim deposit{'s' if n > 1 else ''} at {place}. {details} Mine with an "
                             f"ancient Nordic pickaxe.",
                    "links": ["https://en.uesp.net/wiki/Skyrim:" + page, "https://en.uesp.net/wiki/Skyrim:Stalhrim"]})
    return out


STALHRIM_HEADER = ("# Generated by tools/skyrim_pins.py: the stalhrim deposits UESP's Skyrim:Stalhrim lists, placed\n"
                   "# approximately on the Solstheim sketch (see the tool); notes adapted from UESP (CC BY-SA 2.5).\n"
                   "# Re-running the tool overwrites this file.\n")


NIRNROOT_HEADER = ("# Generated by tools/skyrim_pins.py: the Nirnroot clusters UESP's Skyrim:Nirnroot names, placed\n"
                   "# approximately (see the tool); notes adapted from UESP (CC BY-SA 2.5). Re-running the tool\n"
                   "# overwrites this file.\n")


LOCATED_HEADER = ("# Generated by tools/skyrim_pins.py from UESP's Skyrim:Shrines or Skyrim:Dragon Mounds: a pin\n"
                  "# at UESP's game coordinates fitted to Bart's map, or at the place it is in (see the tool).\n"
                  "# Notes and links adapted from UESP (CC BY-SA 2.5). Re-running the tool overwrites this file.\n")
BOOK_HEADER = ("# Generated by tools/skyrim_pins.py from UESP's skill book pages: a pin per copy, at UESP's game\n"
               "# coordinates fitted to Bart's map, or at the place or city the copy is in (see the tool). Notes and\n"
               "# links adapted from UESP (CC BY-SA 2.5). Re-running the tool overwrites this file.\n")


def main(argv: list[str]) -> None:
    if len(argv) not in (1, 2):
        raise SystemExit(__doc__)
    mode = Path(argv[0]) / "skyrim" / "main"
    named: dict[str, tuple[str | None, float, float]] = {}
    for cat, checklist, placed, on_solstheim in [
            ("dragon_priest_masks", "dragon-priest-masks", MASKS, SOLSTHEIM_MASKS),
            ("stones_of_barenziah", "stones-of-barenziah", STONES, {}),
            ("word_walls", "word-walls", WALLS, SOLSTHEIM_WALLS),
            ("standing_stones", "standing-stones", STANDING_STONES, ALL_MAKER_STONES),
            ("dwarven_ruins", "dwarven-ruins", RUINS, SOLSTHEIM_RUINS),
            ("dragon_claws", "dragon-claws", CLAWS, SOLSTHEIM_CLAWS),
            ("daedric_artifacts", "daedric-artifacts", ARTIFACTS, {}),
            ("black_books", "black-books", {}, BLACK_BOOKS),
            ("elder_scrolls", "elder-scrolls", ELDER_SCROLLS, {}),
            ("aetherium", "aetherium", AETHERIUM, {}),
            ("houses", "houses", HOUSES, SOLSTHEIM_HOUSES),
            ("orc_strongholds", "orc-strongholds", STRONGHOLDS, {}),
            ("giant_camps", "giant-camps", GIANT_CAMPS, {}),
            ("dragon_lairs", "dragon-lairs", DRAGON_LAIRS, SOLSTHEIM_LAIRS),
            ("nordic_ruins", "nordic-ruins", NORDIC_RUINS, SOLSTHEIM_RUINS_NORDIC),
            ("forts", "forts", FORTS, SOLSTHEIM_FORTS),
            ("mines", "mines", MINES, SOLSTHEIM_MINES),
            ("military_camps", "military-camps", MILITARY_CAMPS, {}),
            ("ships", "ships", SHIPS, SOLSTHEIM_SHIPS),
            ("docks", "docks-and-lighthouses", DOCKS, SOLSTHEIM_DOCKS),
            ("daedric_shrines", "daedric-shrines", DAEDRIC_SHRINES, {}),
            ("towers", "towers", TOWERS, {}),
            ("camps", "camps", CAMPS, SOLSTHEIM_CAMPS),
            ("caves", "caves", CAVES, SOLSTHEIM_CAVES),
            ("landmarks", "landmarks", LANDMARKS, SOLSTHEIM_LANDMARKS),
            ("settlements", "settlements", SETTLEMENTS, SOLSTHEIM_SETTLEMENTS),
            ("inns", "inns", INNS, SOLSTHEIM_INNS),
            ("stables", "stables", STABLES, {}),
            ("treasure_maps", "treasure-maps", TREASURE, SOLSTHEIM_TREASURE)]:
        out = pins(mode / "checklists" / f"{checklist}.yaml", placed)
        if on_solstheim:
            out += pins(mode / "checklists" / f"{checklist}.yaml", on_solstheim, "solstheim", solstheim.PLACES)
        for pin in out:
            named.setdefault(pin["name"], (pin.get("map"), pin["pos"][1], -pin["pos"][0]))
        path = mode / "markers" / f"{cat}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
        print(f"wrote {len(out)} pins to {path}")
    out = ring_pins(mode / "checklists" / "unique-weapons-and-armour.yaml", UNIQUE, named, {}, "At")
    path = mode / "markers" / "unique_items.yaml"
    path.write_text(HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
    print(f"wrote {len(out)} unique weapon and armour pins to {path}")
    for line, out in quest_pins(mode, named).items():
        path = mode / "markers" / f"quests_{line.replace('-', '_')}.yaml"
        path.write_text(HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
        print(f"wrote {len(out)} quest start pins to {path}")
    path = mode / "markers" / "nirnroot.yaml"
    out = nirnroot_pins()
    path.write_text(NIRNROOT_HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000),
                    encoding="utf-8")
    print(f"wrote {len(out)} Nirnroot pins to {path}")
    path = mode / "markers" / "stalhrim.yaml"
    out = stalhrim_pins()
    path.write_text(STALHRIM_HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000),
                    encoding="utf-8")
    print(f"wrote {len(out)} stalhrim pins to {path}")
    if len(argv) == 2:
        out, copies, books = book_pins(Path(argv[1]))
        path = mode / "markers" / "skill_books.yaml"
        path.write_text(BOOK_HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000),
                        encoding="utf-8")
        print(f"wrote {len(out)} pins for {copies} copies of {books} skill books to {path}")
        out = mark_pins(Path(argv[1]), mode / "checklists" / "shadowmarks.yaml")
        path = mode / "markers" / "shadowmarks.yaml"
        path.write_text(MARK_HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000),
                        encoding="utf-8")
        print(f"wrote {len(out)} Shadowmark pins to {path}")
        imp = _importer()
        page = imp.Data(Path(argv[1]), pages=False).text
        for cat, checklist, entries, at, spot, skip in [
                ("divine_shrines", "shrines", imp.shrine_entries(page("Skyrim:Shrines")), SHRINE_AT, SHRINE_SPOT,
                 NO_SHRINE_PIN),
                ("dragon_mounds", "dragon-mounds", imp.mound_entries(page("Skyrim:Dragon Mounds")), {}, MOUND_SPOT,
                 set())]:
            out = located_pins(mode / "checklists" / f"{checklist}.yaml", entries, at, spot, skip, named)
            path = mode / "markers" / f"{cat}.yaml"
            path.write_text(LOCATED_HEADER + yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=1000),
                            encoding="utf-8")
            print(f"wrote {len(out)} pins to {path}")


if __name__ == "__main__":
    main(sys.argv[1:])
