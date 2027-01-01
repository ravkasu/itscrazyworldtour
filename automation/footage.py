"""Keep stock clips honest: every clip must come from the country the video is about.

Pixabay's search is fuzzy (a search for "golden temple" also returns Kyoto), so
each result is checked against its own tags. A clip is used only when its tags
name the video's country (or a place in it) and no other country. Clips that
passed the tag check but look wrong go in youtube/blocked_clips.json.
"""
import json
import re

from common import ROOT

BLOCKED = ROOT / "youtube" / "blocked_clips.json"


class NoFootage(RuntimeError):
    """Not enough clips from the right country: hold the video back."""


# Words that prove a clip was filmed in the country. Countries not listed use their own name.
PLACES = {
    "India": """india|indian|bharat|hindustan|ganga|ganges|yamuna|narmada|godavari|kaveri|brahmaputra|alaknanda|
        bhagirathi|tungabhadra|varanasi|banaras|benares|kashi|haridwar|rishikesh|uttarakhand|kedarnath|badrinath|
        gangotri|yamunotri|tungnath|chopta|devprayag|laxman jhula|lakshman jhula|dehradun|mussoorie|nainital|amritsar|
        punjab|harmandir sahib|himachal|shimla|manali|spiti|ladakh|leh|kashmir|srinagar|jammu|katra|vaishno devi|delhi|
        akshardham|agra|taj mahal|mathura|vrindavan|ayodhya|uttar pradesh|lucknow|prayagraj|madhya pradesh|omkareshwar|
        ujjain|khajuraho|bhopal|rajasthan|jaipur|jodhpur|udaipur|jaisalmer|bikaner|pushkar|gujarat|dwarka|somnath|
        modhera|ahmedabad|maharashtra|mumbai|pune|ellora|ajanta|nashik|shirdi|goa|karnataka|hampi|bangalore|bengaluru|
        mysore|mysuru|kerala|munnar|thiruvananthapuram|trivandrum|kochi|tamil nadu|tamilnadu|chennai|madurai|meenakshi|
        rameshwaram|rameswaram|dhanushkodi|pamban|thanjavur|tanjore|brihadeeswarar|kanyakumari|mahabalipuram|srirangam|
        andhra|andhra pradesh|tirupati|tirumala|visakhapatnam|vizag|telangana|hyderabad|odisha|orissa|konark|
        jagannath|kolkata|west bengal|darjeeling|assam|guwahati|meghalaya|sikkim|arunachal""",
    "Australia": """australia|australian|sydney|melbourne|brisbane|perth|adelaide|hobart|tasmania|queensland|victoria|
        new south wales|great barrier reef|whitsunday|whitsundays|whitehaven|bondi|uluru|great ocean road|
        twelve apostles|blue mountains|gold coast|cairns|darwin|canberra""",
    "Cambodia": "cambodia|cambodian|angkor|angkor wat|siem reap|bayon",
    "Indonesia": "indonesia|indonesian|bali|java|borobudur|yogyakarta",
    "Greece": "greece|greek|santorini|oia|fira|athens",
    "Turkey": "turkey|turkish|turkiye|cappadocia|goreme|istanbul",
    "Vietnam": "vietnam|vietnamese|hanoi|ha long|halong|ha long bay|halong bay",
    "Canada": "canada|canadian|ontario|quebec|niagara|niagara falls",
    "Egypt": "egypt|egyptian|cairo|giza",
    "Iceland": "iceland|icelandic|seljalandsfoss|skogafoss|gullfoss|reykjavik",
    "Switzerland": "switzerland|swiss|alps|matterhorn|zermatt|lauterbrunnen|europe",
    "France": "france|french|paris|europe",
    "Italy": "italy|italian|venice|rome|europe",
    "Japan": "japan|japanese|tokyo|mount fuji|fuji",
    "China": "china|chinese|beijing|great wall",
    "Brazil": "brazil|brazilian|rio de janeiro",
    "Germany": "germany|german|bavaria|neuschwanstein|europe|alps",
    "Norway": "norway|norwegian|lofoten|europe",
    "Maldives": "maldives|maldivian|indian ocean",
    "UAE": "uae|emirates|dubai|abu dhabi|sharjah|burj khalifa",
}
PLACES["Dubai"] = PLACES["UAE"]

# Any of these in the tags means the clip is from somewhere else (unless it is the video's own country).
FOREIGN = """japan|japanese|kyoto|tokyo|osaka|nara|china|chinese|beijing|shanghai|hong kong|taiwan|korea|korean|seoul|
    thailand|thai|bangkok|phuket|chiang mai|vietnam|vietnamese|hanoi|cambodia|angkor|angkor wat|laos|myanmar|burma|bagan|
    indonesia|bali|java|borobudur|malaysia|kuala lumpur|batu caves|singapore|philippines|nepal|nepali|kathmandu|pokhara|
    annapurna|everest|bhutan|tibet|sri lanka|ceylon|pakistan|pakistani|karachi|lahore|bangladesh|dhaka|maldives|iran|iraq|israel|jerusalem|turkey|
    istanbul|egypt|cairo|morocco|kenya|south africa|africa|europe|germany|german|bavaria|france|paris|italy|rome|venice|
    spain|portugal|england|london|scotland|ireland|united kingdom|uk|netherlands|amsterdam|belgium|switzerland|swiss|
    austria|alps|greece|greek|santorini|poland|czech|prague|hungary|budapest|romania|bulgaria|croatia|slovenia|norway|
    sweden|finland|denmark|iceland|russia|moscow|ukraine|georgia|usa|united states|america|american|new york|california|
    florida|texas|hawaii|oregon|washington|arizona|utah|colorado|alaska|pacific ocean|atlantic ocean|canada|ontario|quebec|mexico|brazil|argentina|chile|peru|colombia|ecuador|cuba|new zealand|
    mauritius|fiji"""

# Not real footage of a place, or nothing to do with one.
UNFIT = """ai generated|digital art|digital illustration|illustration|cartoon|3d cartoon|animation|3d animation|3d render|
    map|outer space|money|currency|banknotes|food|street food|cooking|cuisine|breakfast|snack|tea vendor|wedding|
    new year|happy new year|metro|railway|railway station|rodent|lizard|reptile"""

# "Indian" in these phrases does not mean India.
NOT_PLACES = re.compile(r"\b(american indian|native indian|indian summer|indian ocean|indian beach|west indian|red indian)s?\b")


def _regex(words):
    alts = [w.strip() for w in words.replace("\n", " ").split("|") if w.strip()]
    return re.compile(r"\b(" + "|".join(re.escape(a) for a in alts) + r")\b")


_FOREIGN_WORDS = {w.strip() for w in FOREIGN.replace("\n", " ").split("|")}


def _own_words(country):
    return {w.strip() for w in PLACES.get(country, country.lower()).replace("\n", " ").split("|") if w.strip()}


def from_country(tags, country):
    """True when the clip's tags name this country, no other one, and real footage of a place."""
    text = NOT_PLACES.sub(" ", re.sub(r"[-_]", " ", tags.lower()))
    if _regex(UNFIT).search(text):
        return False
    own = _own_words(country)
    foreign = set(_FOREIGN_WORDS)
    for other in PLACES:
        foreign |= _own_words(other)
    if not _regex("|".join(own)).search(text):
        return False
    return not _regex("|".join(sorted(foreign - own))).search(text)


def place_names(script):
    """The temple (or place) of a script and its own area: town, district, local river. Not the state."""
    if script.get("place_tags"):
        return script["place_tags"]
    return [script["topic"].replace("-", " ")] if script.get("topic") else []


def shows_place(tags, places):
    """True when the clip's tags name one of these places."""
    return bool(_regex("|".join(p.lower() for p in places)).search(re.sub(r"[-_]", " ", tags.lower())))


def blocked_ids():
    return set(json.loads(BLOCKED.read_text())) if BLOCKED.exists() else set()
