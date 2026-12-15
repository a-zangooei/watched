import re

IMDB_RE = re.compile(r"tt\d{7,9}")

NAME_TO_ISO2 = {
    "united states": "US", "usa": "US", "united kingdom": "GB", "uk": "GB", "japan": "JP",
    "china": "CN", "south korea": "KR", "korea": "KR", "new zealand": "NZ", "france": "FR",
    "germany": "DE", "west germany": "DE", "canada": "CA", "australia": "AU", "india": "IN",
    "italy": "IT", "spain": "ES", "hong kong": "HK", "taiwan": "TW", "russia": "RU",
    "mexico": "MX", "brazil": "BR", "sweden": "SE", "denmark": "DK", "norway": "NO",
    "ireland": "IE", "belgium": "BE", "netherlands": "NL", "poland": "PL", "thailand": "TH",
    "turkey": "TR", "iran": "IR", "argentina": "AR", "austria": "AT", "switzerland": "CH",
    "czech republic": "CZ", "finland": "FI", "greece": "GR", "hungary": "HU", "israel": "IL",
    "south africa": "ZA", "united arab emirates": "AE", "iceland": "IS", "portugal": "PT",
}
ISO3_TO_ISO2 = {
    "usa": "US", "gbr": "GB", "jpn": "JP", "chn": "CN", "kor": "KR", "nzl": "NZ", "fra": "FR",
    "deu": "DE", "can": "CA", "aus": "AU", "ind": "IN", "ita": "IT", "esp": "ES", "hkg": "HK",
    "twn": "TW", "rus": "RU", "mex": "MX", "bra": "BR", "swe": "SE", "dnk": "DK", "nor": "NO",
    "irl": "IE", "bel": "BE", "nld": "NL", "pol": "PL", "tha": "TH", "tur": "TR", "irn": "IR",
    "arg": "AR", "aut": "AT", "che": "CH", "cze": "CZ", "fin": "FI", "grc": "GR", "hun": "HU",
    "isr": "IL", "zaf": "ZA", "are": "AE", "isl": "IS", "prt": "PT",
}


def year_of(text):
    m = re.match(r"\s*(\d{4})", str(text or ""))
    return int(m.group(1)) if m else None


def mask(secret):
    if not secret:
        return "(none)"
    if len(secret) <= 8:
        return "*" * len(secret)
    return f"{secret[:2]}{'*' * 6}{secret[-2:]}"


def split_imdb_ids(text):
    """All IMDb ids in text (commas, spaces, newlines or URLs), in order, without duplicates."""
    seen, out = set(), []
    for m in IMDB_RE.finditer(text or ""):
        if m.group(0) not in seen:
            seen.add(m.group(0))
            out.append(m.group(0))
    return out


def extract_imdb_id(text):
    m = IMDB_RE.search(text or "")
    return m.group(0) if m else None
