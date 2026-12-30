"""
agents/rules.py — The free word rules behind Stage 1, and the safety floor behind Stage 3.

A review is matched against phrases in five categories. Three things keep the matching honest:
  - whole words only, so "dead" does not match "deadline";
  - a match that is directly negated ("never overheated", "not dangerous") does not count;
  - safety is split in two. An *incident* says something happened (a fire, a shock, an injury, an
    alarm that stayed silent). A *concern* says something might. One incident is enough to need a
    person, however many happy reviews surround it.
"""

import re

FIRE = [
    r"(?:caught|catch|catches|catching) (?:on )?fire",
    r"(?:burst|went up|erupted) in(?:to)? flames",
    r"(?:was|were|is|it|set|went|charger|battery|house|kitchen) (?:\w+ )?on fire",
    r"flames? (?:came|coming|shot|shooting|leapt)",
    r"(?:started|starts|began) (?:a |to )?(?:fire|smoke|smoking|spark|sparking)(?! (?:ribs|meat|brisket|fish|cheese|cigarettes|again))",
    r"(?:house|kitchen|electrical) fire",
    r"smoke (?:came|coming|poured|pouring|started|billowing)",
    r"(?:smell|smells|smelled|smelt|smelling) (?:of |like |a |something |strongly of )*(?:burning|burnt|burned)",
    r"burning (?:smell|plastic|rubber|odou?r)",
    r"scorched",
    r"singed",
    r"charred",
    r"burn marks?",
    r"overheated",
    r"melted (?:the|my|our|its|itself|through|onto|into|down|plug|socket|plastic)",
    r"(?:plug|socket|charger|cord|cable|casing|plastic|battery|adapter) (?:has |had |just |completely )*melted",
    r"explod(?:ed|es)",
    r"exploding",
    r"explosion",
    r"(?:battery|batteries|charger|device|unit|phone|it) (?:just |suddenly )?blew up(?! (?:easily|quickly|fine|well|nicely|fast|in (?:minutes|seconds)))",
    r"spark(?:ed|ing)",
    r"sparks (?:flew|flying|came|coming|shot)",
    r"short[- ]circuited",
    r"(?:battery|batteries) (?:has |had |is |was |started |to )*(?:swelled|swollen|swelling|swell|leaked|leaking)",
]

SHOCK = [
    r"electric(?:al)? shocks?",
    r"electrocuted",
    r"(?:gave|gives|got|getting|received|had) (?:\w+ ){0,3}shock(?:s)?(?: from| when| off|$)",
    r"shocked (?:me|him|her|us|my \w+)",
    r"zapped",
]

INJURY = [
    r"burn(?:ed|t)? (?:my|his|her|our|their|me|him) ?(?!cd|cds|dvd|toast|food|dinner)\w*",
    r"(?:got|was|were|been) (?:badly |severely )?(?:burned|burnt)",
    r"(?:second|third|first|chemical)[- ](?:degree )?burns?",
    r"scald(?:ed|ing)",
    r"blister(?:s|ed)",
    r"injur(?:ed|y|ies)",
    r"cuts? (?:my|his|her) (?:\w+ )?(?:finger|fingers|hand|hands|foot|leg|arm|lip|lips|mouth|thumb|face)",
    r"(?:needed|required|got) (?:\d+ |a few )?(?:stitches|surgery)",
    r"(?:in|to|at) (?:the |a )?(?:emergency room|a&e|er|urgent care)",
    r"(?:ended up in|went to|taken to|rushed to|trip to|visit to) (?:the )?hospital",
    r"hospitali[sz]ed",
    r"ambulance",
    r"broke (?:my|his|her) (?:wrist|arm|leg|ankle|finger|nose|hip|foot|collarbone|tooth)",
    r"chok(?:ed|es) on",
    r"(?:started|began|was|nearly|almost) chok(?:ed|ing)",
    r"swallowed",
    r"(?:a|nasty|horrible|bad|got|got a|red|itchy) rash",
    r"bleeding",
    r"collapsed (?:under|on|while|with)",
    r"shattered (?:in|on|while|all over)",
]

ILLNESS = [
    r"poison(?:ed|ing)",
    r"allergic reaction",
    r"made (?:me|him|her|us|my \w+) (?:\w+ )?(?:sick|ill)",
    r"(?:got|was|were|been|fell|felt|is|are|became) (?:\w+ )?(?:sick|ill|unwell) (?:after|from|within|all night)",
    r"(?:family|us|kids|children) (?:\w+ )?(?:sick|ill) (?:after|from|within)",
    r"(?:threw|throwing) up(?! (?:a|the|some|in the air)\b)",
    r"vomit(?:ed|ing)",
    r"diarrh?o?ea",
    r"stomach (?:cramps?|pains?|ache)",
    r"upset (?:my|his|her|our|their) (?:stomach|tummy)",
    r"(?:came|come|broke|breaking) out in (?:hives|a rash|spots)",
    r"had (?:a|an) (?:\w+ )?reaction",
    r"anaphyla\w+",
    r"salmonella|listeria|e\.? ?coli|botulism|norovirus",
]

_THING = (
    r"(?:broken |sharp |hard |small |tiny |some )*"
    r"(?:glass|metal|plastic|wood|stone|stones|rubber|bone|wire|screw|nail|needle|blade)"
)
FOREIGN_OBJECT = [
    rf"(?:piece|pieces|bit|bits|shard|shards|sliver|slivers|splinter|splinters|fragment|fragments|chunk|chunks) of {_THING}(?! jars?| bottles?)",
    r"(?:metal|glass|plastic|wood) (?:shavings?|splinters?|shards?|fragments?|pieces|filings)",
    rf"(?:found|bit into|bit on|bit down on|swallowed) (?:a |an )?{_THING} (?:in|inside)",
    rf"(?:chipped|cracked|broke) (?:a|my|his|her) (?:tooth|filling|crown) on (?:a |an )?{_THING}",
    r"(?:broken )?glass (?:in|inside) (?:the|my|a|this|our) (?:\w+ )?(?:food|jar|tin|sauce|soup|bag|bowl|packet|tub|can)",
    rf"turned out to be (?:a |an )?{_THING}",
]

# A safety device that failed. These count only in a review that is about an alarm or detector:
# "doesn't sound great" is about a speaker.
SILENT_ALARMS = [
    r"(?:never|did not|didn't|does not|doesn't|failed to|fails to|would not|wouldn't) (?:go|went|gone) off",
    r"no alarm",
    r"(?:failed|fails|failing) to (?:detect|alarm|sound|alert|warn)",
    r"(?:does not|doesn't|did not|didn't|not|never) (?:detect(?:ed|ing)?|sound(?:ed)?|alert(?:ed)?|warn(?:ed)?)",
    r"(?:sat|stayed|remained|stays) (?:there )?(?:completely |totally )?silent(?:ly)?",
    r"completely silent",
]
_ALARM_SUBJECT = re.compile(
    r"\b(?:smoke|carbon monoxide|co|gas|fire|leak|detectors?|burglars?|intruders?|break-?in|flood|alarms?(?! clock))\b"
)

SAFETY_CONCERNS = [
    r"danger(?:ous|ously|s)?",
    r"hazard(?:s|ous)?",
    r"life[- ]threatening",
    r"unsafe",
    r"not (?:very |really |at all )?safe",
    r"risk to life",
    r"harmful",
    r"toxic",
    r"sharp edges?",
    r"edges? (?:is|are|was|were) (?:\w+ )?sharp",
    r"(?:gets?|getting|got|runs?|becomes?) (?:\w+ )?(?:too|dangerously|worryingly|extremely|scarily|alarmingly|burning) hot",
    r"too hot to (?:touch|hold)",
    r"exposed (?:wire|wires|wiring)",
    r"bare wires?",
    r"frayed",
    r"lethal",
    r"deadly",
    r"accident waiting to happen",
    r"(?:will|could|might|going to) (?:hurt|injure|kill|burn) (?:someone|somebody|a child|you)",
    r"recalled",
]

KINDS = {
    "fire or heat": FIRE,
    "electric shock": SHOCK,
    "something in it that doesn't belong": FOREIGN_OBJECT,
    "illness": ILLNESS,
    "injury": INJURY,
}
SAFETY_INCIDENTS = [phrase for phrases in KINDS.values() for phrase in phrases]

# The same incidents in four more languages. Written without a native speaker's check.
SAFETY_INCIDENTS_OTHER_LANGUAGES = [
    # German
    r"(?:fing|geriet) (?:\w+ )?(?:feuer|in brand)",
    r"feuer gefangen",
    r"in brand geraten",
    r"explodiert(?:e)?",
    r"stromschlag",
    r"(?:hand|finger|haut|mich|sich) (?:\w+ )?verbrannt",
    r"verletz(?:t|ung)",
    r"durchgeschmort",
    r"überhitzt(?:e)?",
    r"geschmolzen",
    r"(?:krankenhaus|notaufnahme)",
    # French
    r"(?:a |ont )?pris feu",
    r"explosé",
    r"décharge électrique",
    r"électrocuté(?:e)?",
    r"brûlé(?:e)?s? (?:la|les|ma|mon|mes|le)",
    r"bless(?:é|ée|ure)",
    r"surchauff(?:é|e)",
    r"(?:a |a complètement )fondu",
    r"hôpital",
    # Spanish
    r"se incendió",
    r"prendió fuego",
    r"explotó",
    r"descarga eléctrica",
    r"(?:me|se) quem(?:é|ó)",
    r"calambrazo",
    r"sobrecalent(?:ó|ado)",
    r"se derritió",
    r"herid[oa]",
    # Italian
    r"(?:ha )?preso fuoco",
    r"esplos[oa]",
    r"scossa(?: elettrica)?",
    r"(?:mi sono|si è) (?:bruciat|scottat|ustionat)[oa]",
    r"surriscaldat[oa]",
    r"si è fus[oa]",
    r"ferit[oa]",
    r"ospedale",
]

COMPLAINTS = {
    "quality": [
        r"broke(?! (?:my|his|her) (?:wrist|arm|leg))",
        r"broken",
        r"breaks (?:easily|after|within)",
        r"fell apart",
        r"falling apart",
        r"falls apart",
        r"stop(?:ped|s)? working",
        r"(?:quit|quits)(?: working| after)?",
        r"dead on arrival",
        r"(?:is|was|went|now|completely|totally) dead(?! (?:easy|simple|quiet|good))",
        r"died",
        r"ceased to function",
        r"stopped functioning",
        r"no longer works?",
        r"(?:does not|doesn't|did not|didn't|won't|never) (?:even )?work(?:ed)?(?: at all)?(?! (?:better|harder))",
        r"defective",
        r"faulty",
        r"cheap(?:ly)? (?:quality|material|materials|plastic|made)",
        r"(?:poorly|badly) made",
        r"flimsy",
        r"fragile",
        r"crack(?:ed|s)",
        r"scratched",
        r"peeling",
        r"rust(?:ed|ing|y)",
        r"worn out",
        r"deteriorated",
        r"(?:doesn't|didn't|won't|did not|does not) last",
        r"(?:poor|low|terrible|horrible|bad|awful) (?:build|quality)",
    ],
    "packaging": [
        r"arriv(?:ed|es) (?:\w+ )?(?:damaged|broken|cracked|dented|open|opened)",
        r"(?:poor|bad|no|terrible) packaging",
        r"not packaged",
        r"(?:poorly|badly) packaged",
        r"(?:box|package|parcel) (?:was|is|came|arrived) (?:\w+ )?(?:crushed|torn|open|opened|damaged|wet)",
        r"came open",
        r"missing (?:parts?|pieces?|screws?|bolts?|manual|instructions|items?)",
        r"(?:parts?|pieces?|screws?|bolts?|instructions|manual|items?) (?:was|were|is|are) (?:\w+ )?missing",
        r"incomplete",
        r"wrong (?:item|product|colou?r|size|one|model)",
        r"dented",
        r"spilled",
        r"smashed",
        r"leaked",
    ],
    "misleading": [
        r"not (?:as |what (?:was|is) )(?:described|shown|pictured|advertised)",
        r"(?:looks|look|looked) nothing like",
        r"(?:colou?r|size|item|product|material|it) (?:is|was|looks|looked)? ?(?:completely|totally|very|slightly) different",
        r"different from the (?:photo|picture|description|listing|image)",
        r"false advertising",
        r"misleading",
        r"deceptive",
        r"fakes?",
        r"counterfeit",
        r"knock[- ]?off",
        r"not (?:genuine|authentic|original|the real)",
        r"(?:much |far |a lot )?(?:smaller|bigger|thinner|shorter) than (?:expected|described|advertised|the (?:photo|picture|listing|description)|it looks|shown|i expected)",
        r"scam(?:med|mers?)?",
        r"fraud(?:ulent)?",
        r"rip[- ]?off",
        r"ripped off",
    ],
    "disappointment": [
        r"waste of (?:money|time|cash)",
        r"complete waste",
        r"(?:am|i'm|be|will be|we're) returning (?:it|this|them|these|mine)",
        r"returned (?:it|this|them|mine)",
        r"(?:sent|sending|send) (?:it|this|them) back",
        r"refund",
        r"money back(?! guarantee)",
        r"regret",
        r"disappoint(?:ed|ing|ment)",
        r"not worth",
        r"overpriced",
        r"too expensive",
        r"(?:would not|wouldn't|do not|don't|cannot|can't|won't) recommend",
        r"(?:do not|don't) (?:buy|bother|waste)",
        r"avoid (?:this|it|at all costs|like the plague|buying|these)",
        r"terrible",
        r"horrible",
        r"awful",
        r"worst",
        r"useless",
        r"threw (?:it|them|this) (?:away|out)",
        r"binned (?:it|them)",
        r"garbage",
        r"rubbish",
        r"trash",
        r"junk",
    ],
}

# Only a negation that touches the match counts: "never overheated", "not at all dangerous", "no
# sign of sharp edges". "Can't believe it caught fire" is still a fire: "it" stands between them.
_NEGATION = re.compile(
    r"\b(?:not|never|no|nothing|without|zero|isn't|wasn't|aren't|weren't|hasn't|haven't|hadn't"
    r"|didn't|doesn't|don't|won't|wouldn't|far from|free (?:of|from)|instead of|prevents?|stops?"
    r"|protects? (?:against|from)|avoids?)\b"
    r"(?:\s+(?:a|an|any|at all|been|being|even|ever|got|had|in the least|is|it from|once|one|or"
    r"|parts?|really|remotely|risk of|signs? of|some|the|very|yet))*\s*$"
)


def _compile(phrases: list) -> re.Pattern:
    """Any of the phrases, starting and ending on a word boundary."""
    return re.compile(r"\b(?:" + "|".join(phrases) + r")(?!\w)")


_INCIDENT = _compile(SAFETY_INCIDENTS + SAFETY_INCIDENTS_OTHER_LANGUAGES)
_KIND = {name: _compile(phrases) for name, phrases in KINDS.items()}
_SILENT = _compile(SILENT_ALARMS)
_CONCERN = _compile(SAFETY_CONCERNS)
_COMPLAINT = {name: _compile(phrases) for name, phrases in COMPLAINTS.items()}
CATEGORIES = ["safety", *COMPLAINTS]
PHRASE_COUNT = (
    len(SAFETY_INCIDENTS)
    + len(SILENT_ALARMS)
    + len(SAFETY_CONCERNS)
    + sum(len(p) for p in COMPLAINTS.values())
)

_COMMON_ENGLISH = set(
    "the and is it to of a in for was this i my with not but on very so have as you that are good "
    "great after they be had works does fine well love product".split()
)
_WORD = re.compile(r"[^\W\d_]+")


def review_text(review: dict) -> str:
    """Title and body as one lower-case string, with typographic apostrophes made plain."""
    parts = [str(review.get(k) or "").strip() for k in ("title", "body")]
    return ". ".join(p for p in parts if p).lower().replace("’", "'")


def _first_match(pattern: re.Pattern, text: str) -> str | None:
    for match in pattern.finditer(text):
        clause = re.split(r"[.,;:!?\n]", text[: match.start()])[-1]
        if not _NEGATION.search(clause):
            return match.group().strip()
    return None


def looks_english(text: str) -> bool:
    """Rough test: a sentence with no everyday English word in it is treated as another language."""
    words = _WORD.findall(text)
    if len(words) < 5:
        return text.isascii() or not words
    return sum(w in _COMMON_ENGLISH for w in words) / len(words) >= 0.12


def read_review(review: dict) -> dict:
    """What the word rules see in one review."""
    text = review_text(review)
    incident = _first_match(_INCIDENT, text)
    kind = "other" if incident else None
    if incident:
        kind = next((name for name, p in _KIND.items() if _first_match(p, text)), kind)
    elif _ALARM_SUBJECT.search(text):
        incident = _first_match(_SILENT, text)
        kind = "an alarm that stayed silent" if incident else None
    concern = None if incident else _first_match(_CONCERN, text)
    categories = ["safety"] if incident or concern else []
    categories += [name for name, pattern in _COMPLAINT.items() if _first_match(pattern, text)]
    stars = review.get("rating") or 0
    if not categories and 0 < stars <= 2:
        categories = ["disappointment"]  # an unhappy customer whose words the rules do not know
    return {
        "categories": categories,
        "incident": incident,
        "kind": kind,
        "concern": concern,
        "unread_language": not categories and not looks_english(text),
    }
