"""Audited Palladium Fantasy RPG canonical lexicon & medieval/RPG vocabulary.

Used by the lexical data-quality auditor to distinguish verified Palladium Fantasy
lore terms, proper nouns, medieval weapons/armor, and RPG terminology from genuine
OCR corruptions, broken hyphenations, merged words, and typos.

Strict rule: Only terms confirmed in Palladium Fantasy RPG 1e/2e sourcebooks or
standard medieval/RPG English belong here. Never add an OCR corruption here.
"""

from __future__ import annotations

# Verified Palladium Fantasy races, creatures, monsters, supernatural beings
CANON_CREATURES_AND_RACES: frozenset[str] = frozenset({
    "adram", "algor", "arbolyte", "arbolytes", "avian", "avians", "baal-rog", "baal-rogs",
    "baalizad", "bearman", "bearmen", "beedle", "beedles", "brodkil", "catoblepa", "catoblepas",
    "changeling", "changelings", "cherru", "chiang-ku", "coyle", "coyles", "cyclops",
    "deevil", "deevils", "devilkin", "devilkins", "dogre", "dogres", "drakin", "dragondactyl",
    "dragonman", "dragonmen", "drayback", "dwarvling", "dwarvlings", "eandroth", "earthshaker",
    "faerie", "faeries", "fenry", "gallu", "gargoylite", "gargoylites", "ghoul", "ghouls",
    "gigante", "gigantes", "gobblely", "godling", "godlings", "goron", "gorons", "gosai",
    "grimbor", "gromek", "gromeks", "gruunor", "gruunors", "gurgoyle", "gurgoyles",
    "hob-goblin", "hob-goblins", "hytril", "immortalus", "infernal", "infernals",
    "insectoid", "insectoids", "jotan", "jotans", "kankoran", "kankorans", "kinnie",
    "kinnie-ger", "kkairojan", "kobold", "kobolds", "krel", "kreel-lok", "kukulcan",
    "labassu", "lasae", "lazretheg", "loogaroo", "magot", "manticore", "mares",
    "maxpary", "minotaur", "mologoth", "nasu", "nimro", "ogre", "orcish", "peryton",
    "phoenixi", "quillback", "quillbacks", "quorian", "quorians", "raksasha", "rakshasa",
    "ratling", "ratlings", "ratton", "rattons", "sallan", "shapechanger", "shapechangers",
    "shedim", "silonar", "splugorth", "spriggan", "spriggans", "syvan", "syvans",
    "tauton", "tautons", "tezcat", "tezcats", "troglodyte", "ultucan", "vyle",
    "waternix", "werebeast", "werebeasts", "werejaguar", "werejaguars", "werepanther",
    "werepanthers", "werepeople", "weretiger", "werewolf", "wolfen", "yema", "yendari",
    "zavor", "zavors", "awk-awk", "eershee", "haghsholoth", "kaarghuzen",
    "laangaar", "siltihegh", "yaarhkaat", "baalrogs", "trogs", "manlings",
    "elvenkind", "ur-tosk", "utazni-krot", "ne'klosh", "ariel-rapere-kyn",
    "iceborn", "eoten", "beastla", "grackyn", "wyrms",
})

# Verified Palladium Fantasy places, kingdoms, islands, cities, regions
CANON_LOCATIONS: frozenset[str] = frozenset({
    "acoroc", "adraodan", "amoria", "anan", "aracho", "baalgor", "barraduk", "basst",
    "belimar", "bext", "bizantium", "bletherad", "bruu-ga-belimar", "caer", "calra",
    "cassandra", "clypss", "credia", "danzi", "doragon", "dyval", "enry", "floenry",
    "fracts", "gazad", "gedro", "gurthasi", "haelor", "honogarth", "isib", "itom",
    "iyancine", "jepzin", "kadriel", "khejas", "kighfalton", "kiridia", "kiridin",
    "kurgas", "lemaria", "lopan", "lyrd", "maginsa", "marmana", "mekla", "milaszc",
    "nargash-tor", "netebbe", "nibis", "nisi", "northolme", "obrod", "ophid", "ophidia",
    "osto", "ozoerod", "pendaltor", "phi", "raag", "ramsbottom", "relar", "rurga",
    "rystrom", "seabright", "shadowfall", "shrr-ta", "smia", "sulanok", "syanda",
    "syrefald", "ta'palladia", "terellia", "timiro", "tirr", "tomoro", "totugo",
    "troker", "tsckense", "valoris", "vergis", "vikorn", "y-oda", "yin-sloth", "yria",
    "zantos", "zy", "tohatha", "baeghag", "northmoor", "kaojin",
    "ay-ezan", "algorian", "bizantian", "bizantians", "borich", "wrijin", "gersidi",
})

# Verified Palladium Fantasy deities, lords, legendary figures, items, spells
CANON_DEITIES_AND_LORE: frozenset[str] = frozenset({
    "abdul-ra", "aco", "ammit", "andras", "ceradze", "chantico", "charun", "chuna-cloth",
    "cirga", "dain-rurga", "deathkiss", "dragonwright", "epim", "firewick", "frostfoil",
    "ippotomi", "issurron", "ithan", "jihal", "kava", "keremond", "kirgi", "kout",
    "kubera-loe", "kym-nark-mar", "lictalon", "michla-da", "mictla", "modeus", "moord-sith",
    "mormo", "od'eanwll", "brggson", "palladiumbooks", "rabdos", "rhada", "sebek",
    "shazni-kratos", "siembieda", "skyre", "sladjin", "so'bath", "succor-bemoth",
    "succor-benoth", "syth", "thoth", "tolmet", "toltanna", "utu", "vald-tegor",
    "vaspasseon", "yeahk-nark", "ilhak", "d'kal",
    "brgg", "nar-rabium", "knights-fossar", "knight-fossar", "fossarian",
    "necroilus", "gnagawa", "blueheart",
})

# Verified Palladium RPG classes, psionics, magic, medieval arms/armor & valid English variants
CANON_RPG_AND_MEDIEVAL: frozenset[str] = frozenset({
    "arbalest", "arbalests", "arcanist", "arcanists", "ballistas", "barding", "berdiche",
    "bipennis", "blackroot", "boogiemen", "boomslang", "chsuba", "diabolist", "diabolists",
    "dragonese", "electrokinesis", "flamberge", "footbow", "giantkind", "goupillon",
    "guildmaster", "guildmasters", "herbologist", "humanish", "hydrokinesis", "lepod",
    "lepods", "magick", "magicks", "megadamage", "megaverse", "metamorphosized",
    "motheaten", "nightbane", "nightlands", "nightsight", "occs", "palladin", "palladins",
    "psionically", "punji-stake", "punji-stick", "pyrokinesis", "rematerialize", "runka",
    "shurikens", "spellshield", "stonewood", "stonewoods", "superpowerful", "unfriendlies",
    "voulge", "wandercamp", "weaponsmith", "weaponsmiths",
    "foreclaws", "polearm", "polearms", "gamemaster", "nonmagical",
    "longbowmen", "undercity", "undeath", "metalsmiths", "springal", "springals",
    "telekinetically", "goldware", "fernwoods", "summonings", "metamorphosize",
    "metamorphed", "doorless", "shearstorm", "shadesword", "animatron", "animatrons",
    "giantese", "e'dheko",
    "waterskin", "waterskins", "bioregenerate", "speartip", "surefootedness",
    "convincingness", "unrelatable", "unsanctified", "daringdo", "chameleonlike",
    "multi-tendrilled", "skinbinder", "waterchanter",
    # Phonetic / pronunciation strings verified verbatim in sourcebooks
    "mhhhuhhhhyaauhhh", "nayyyy", "mee-lahtch", "kyool",
})

ALL_CANON_TERMS: frozenset[str] = (
    CANON_CREATURES_AND_RACES
    | CANON_LOCATIONS
    | CANON_DEITIES_AND_LORE
    | CANON_RPG_AND_MEDIEVAL
)


def is_canon_term(token: str) -> bool:
    """Return True if token (or its possessive/prefix-stripped form) is verified Palladium canon."""
    t = token.strip("'-'\u2019").replace("\u2019", "'").lower()
    if not t:
        return True
    if t in ALL_CANON_TERMS:
        return True
    if t.endswith("'s") and t[:-2] in ALL_CANON_TERMS:
        return True
    if t.endswith("s") and len(t) > 3 and t[:-1] in ALL_CANON_TERMS:
        return True
    for prefix in ("non-", "anti-", "semi-", "half-", "sub-", "pseudo-", "pre-", "post-"):
        if t.startswith(prefix) and is_canon_term(t[len(prefix):]):
            return True
    if t.endswith("-style") and is_canon_term(t[:-6]):
        return True
    return False
