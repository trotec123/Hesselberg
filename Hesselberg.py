import argparse
import email
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:132.0) Gecko/20100101 Firefox/132.0",
    "Accept-Language": "de-DE,de;q=0.9",
}
TIMEOUT = 15
MAX_PAGES = 6

# Redaktions-Zeitfenster: ca. 1 Woche rückwirkend bis 5 Wochen (1 Monat) im Voraus
KEEP_SINCE_DAYS = 7
MAX_AHEAD_DAYS = 35

KOMMUNEN_ORTSTEILE = {
    "Arberg": ["Arberg", "Großlellenfeld", "Kleinlellenfeld", "Kemnathen", "Goldbühl", "Mörsach", "Georgenhaag"],
    "Auhausen": ["Auhausen", "Dornstadt", "Hirschbrunn", "Lohmühle", "Wachfeld"],
    "Aurach": ["Aurach", "Weinberg", "Westheim", "Hilsbach", "Dietersbronn"],
    "Bechhofen": ["Bechhofen", "Großenried", "Kaudorf", "Königshofen", "Liebersdorf", "Mörlach", "Rottnersdorf", "Sachsbach", "Thann", "Waizendorf"],
    "Burgoberbach": ["Burgoberbach", "Claffheim", "Gerersdorf", "Neuses", "Sommersdorf"],
    "Burk": ["Burk", "Meierndorf"],
    "Dentlein am Forst": ["Dentlein am Forst", "Dentlein", "Angerhof", "Fetschendorf", "Großohrenbronn", "Kleinohrenbronn", "Leichsenhof", "Zinselhof"],
    "Dombühl": ["Dombühl", "Binsenmühle", "Höfen", "Kloster Sulz", "Ziegelhütte"],
    "Dürrwangen": ["Dürrwangen", "Halsbach", "Haslach", "Labersricht", "Rapperath", "Sulzach", "Witzmannsmühle"],
    "Ehingen": ["Ehingen", "Beyerberg", "Dambach", "Lentersheim", "Riedern"],
    "Gerolfingen": ["Gerolfingen", "Aufkirchen", "Irsingen"],
    "Herrieden": ["Herrieden", "Birkach", "Elbersroth", "Heuberg", "Hohenberg", "Lammelbach", "Leutenbuch", "Neunstetten", "Rauenzell", "Roth", "Schernberg", "Stadel", "Velden"],
    "Langfurth": ["Langfurth", "Ammelbruch", "Dorfkemmathen", "Matzmannsdorf", "Oberkemmathen"],
    "Leutershausen": ["Leutershausen", "Büchelberg", "Eckartsweiler", "Ehrlich", "Frommetsfelden", "Görchsheim", "Höchstetten", "Jochsberg", "Kressenhof", "Lengenfeld", "Mitteldachstetten", "Oberrammersdorf", "Pfetzendorf", "Rammersdorf", "Saxenhofen", "Weißenkirchberg", "Wiedersbach"],
    "Merkendorf": ["Merkendorf", "Bammersdorf", "Gerbersdorf", "Großbreitenbronn", "Hegar", "Hirschlach", "Kleinbreitenbronn", "Weißbach"],
    "Mönchsroth": ["Mönchsroth", "Diederstetten", "Winnetten"],
    "Ornbau": ["Ornbau", "Gern", "Haag", "Oberndorf", "Taugenroth"],
    "Röckingen": ["Röckingen", "Cronheim"],
    "Unterschwaningen": ["Unterschwaningen", "Oberschwaningen", "Dennenlohe", "Kröttenbach"],
    "Wassertrüdingen": ["Wassertrüdingen", "Altentrüdingen", "Fürnheim", "Geilsheim", "Obermögersheim", "Reichenbach", "Schobdach"],
    "Weidenbach": ["Weidenbach", "Triesdorf", "Irrebach", "Leidendorf", "Rosenbach", "Wöltendorf"],
    "Weiltingen": ["Weiltingen", "Frankenhofen", "Ruffenhofen", "Veitsweiler", "Wornfeld"],
    "Wieseth": ["Wieseth", "Deffersdorf", "Forndorf", "Höfstetten", "Kellerhaus"],
    "Wilburgstetten": ["Wilburgstetten", "Greiselbach", "Rühlingstetten", "Villersbronn", "Wittenbach"],
    "Wittelshofen": ["Wittelshofen", "Gelshofen", "Illenschwang", "Obermichelbach", "Untermichelbach"],
    "Wolframs-Eschenbach": ["Wolframs-Eschenbach", "Adelmannsdorf", "Biederbach", "Bleimerschloß", "Reutern", "Selgenstadt", "Utzenmühle", "Wägenhof"],
}

SOURCES = [
    {"place": "Arberg", "url": "https://www.arberg.de/freizeit-tourismus/veranstaltungen/seite-1/suche-none", "schedule": "yearly"},
    {"place": "Auhausen", "url": "https://www.auhausen.info/Termine/"},
    {"place": "Aurach", "url": "https://www.heimat-info.de/gemeinden/aurach/veranstaltungen"},
    {"place": "Bechhofen", "url": "https://www.markt-bechhofen.de/freizeit-gaeste/veranstaltungskalender/seite-1/suche-none"},
    {"place": "Burgoberbach", "url": "https://api.cross-7.de/public/calendar/1619/events/ics"},
    {"place": "Burk", "url": "https://www.gemeinde-burk.de/kultur-freizeit/veranstaltungen/seite-1/suche-none"},
    {"place": "Dentlein am Forst", "url": "https://www.dentlein.de/Events-in-Dentlein-a-Forst.html"},
    {"place": "Dombühl", "url": "https://www.dombuehl.de/unsere-gemeinde/veranstaltungskalender/seite-1/suche-none"},
    {"place": "Dürrwangen", "url": "https://www.heimat-info.de/gemeinden/duerrwangen"},
    {"place": "Ehingen", "url": "https://www.heimat-info.de/gemeinden/ehingen-mittelfranken"},
    {"place": "Gerolfingen", "url": "https://www.heimat-info.de/gemeinden/gerolfingen"},
    {"place": "Herrieden", "url": "https://www.herrieden.de/leben-freizeit/veranstaltungen/veranstaltungskalender/seite-1/suche-none"},
    {"place": "Langfurth", "url": "https://www.langfurth.de/veranstaltungen", "schedule": "yearly"},
    {"place": "Leutershausen", "url": "https://www.leutershausen.de/freizeit-tourismus/kunst-kultur/veranstaltungen-im-ueberblick/"},
    {"place": "Merkendorf", "url": "https://www.merkendorf.de/Tourismus-Freizeit/Veranstaltungen-Highlights.html"},
    {"place": "Mönchsroth", "url": "https://www.moenchsroth.de/freizeit-erholung/veranstaltungen/seite-1/suche-none"},
    {"place": "Ornbau", "url": "https://www.ornbau.de/aktuelles/veranstaltungen/kalenderansicht"},
    {"place": "Röckingen", "url": "https://www.heimat-info.de/gemeinden/roeckingen"},
    {"place": "Unterschwaningen", "url": "https://www.heimat-info.de/gemeinden/unterschwaningen"},
    {"place": "Wassertrüdingen", "url": "https://www.wassertruedingen.de/Termine"},
    {"place": "Weidenbach", "url": "https://www.weidenbach-triesdorf.de/aktuelles/veranstaltungen/kalenderansicht"},
    {"place": "Weiltingen", "url": "https://www.weiltingen.de/tourismus-kultur/veranstaltungskalender/seite-1/suche-none"},
    {"place": "Wieseth", "url": "https://www.wieseth.de/Veranstaltungen-in-Wieseth.html"},
    {"place": "Wilburgstetten", "url": "https://www.wilburgstetten.de/startseite", "crawl_subpages": True, "schedule": "yearly"},
    {"place": "Wittelshofen", "url": "https://www.wittelshofen.de/kultur-und-freizeit/termine"},
    {"place": "Wolframs-Eschenbach", "url": "https://www.wolframs-eschenbach.de/Kultur-Tourismus-Geschichte/Veranstaltungen.html"},
    {
        "place": "A6-Altmühl",
        "url": "https://www.altmuehlland-a6.de/Aktuelles/Veranstaltungskalender.html?lang=1&sel=&sid=&wann_von={from_date}&wann_bis={to_date}&selsort1=0&senden=anzeigen",
        "split_places": True,
    },
    # Umkreis (Ansbach wurde gestrichen)
    {"place": "Dinkelsbühl", "url": "https://www.dinkelsbuehl.de/deutsch/alle/kultur-freizeit/veranstaltungen/veranstaltungskalender/seite-1/suche-none"},
]

MONTHS = {
    "januar": 1, "februar": 2, "märz": 3, "maerz": 3, "april": 4, "mai": 5, "juni": 6,
    "juli": 7, "august": 8, "september": 9, "oktober": 10, "november": 11, "dezember": 12,
}

BLOCK_WORDS = (
    "bauhof", "rathaus", "wertstoffhof", "bauschutt", "bücherei", "bibliothek",
    "hallenbad", "standesamt", "sprechstunde", "stellenausschreibung", "geschlossen",
    "amtsblatt", "satzung", "wahlbekanntmachung", "wasserversorgung",
    "pdf-dokument", ".pdf", "mitteilungsblatt", "geschenk-idee:", "herunterladen",
    "einwohner:", "marktgemeinderat", "gemeinderat", "sitzung des", "stadtratssitzung",
    "mikrozensus", "bauabnahme", "weihnachtsgrüße", "projektaufruf", "unterstützung bürgerengagement",
    "herbstferien", "weihnachtsferien", "faschingsferien", "osterferien",
    "pfingstferien", "sommerferien", "maifeiertag", "christi himmelfahrt",
    "öffnungszeiten", "anmeldetage",
)

EXCLUDE_KEYWORDS = (
    "stadtführung", "themenführung", "krippenführung", "nachtwächter", "rundgang",
    "gottesdienst", "hl. messe", "andacht", "rosenkranz", "weltfriedensgebet",
    "neujahrsläuten", "altjahresabend", "jahresschluss", "christmette", "christvesper",
    "kinderbibelwoche", "bibeltag", "bibelwoche", "impuls",
    "kaffee und kuchen", "kaffeetrinken", "kaffeenachmittag", "orgelmusik", "orgel um halb",
    "100 jahre segelflug", "kunstausstellung", "fotoausstellung",
    "theater", "musical", "schauspiel", "dinkelsbühler tisch",
    "jahresabschluss", "jahreshauptversammlung", "generalversammlung", "hauptversammlung",
    "freizeittreff", "seniorennachmittag", "seniorenstammtisch", "senioren-wandern",
    "digital-treff", "spielenachmittag", "bürgerfragestunde", "ausschuss",
    "alpakawanderung", "schlemmerbuffet", "fondue special",
)

KEEP_OVERRIDE_KEYWORDS = (
    "kirchweih", "kerwa", "after show", "aftershow", "barbetrieb", "party", "fete",
    "fasching", "faschingsball", "kappenabend", "festival", "dorffest", "altstadtfest",
    "weinfest", "bierzelt", "weinzelt", "glühwein", "schafkopf",
)

GENERIC_TITLES = {
    "termin", "termine", "ort", "details", "mehr", "veranstaltungen",
    "hauptbereich", "infobereich", "kontakt", "impressum", "datenschutz",
}

DATE_FULL_RE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})\b")
DATE_WORD_RE = re.compile(
    r"\b(\d{1,2})\.\s*(januar|februar|märz|maerz|april|mai|juni|juli|august|september|oktober|november|dezember)\s*(20\d{2})?\b",
    re.IGNORECASE,
)
TIME_STRICT_RE = re.compile(
    r"(?:(?:ab|um|von|beginn[:\s]+)\s*)?\b([01]?\d|2[0-3])[:.]([0-5]\d)\s*(?:Uhr)\b",
    re.IGNORECASE,
)
LINK_KEYWORDS = ("veranstaltung", "termin", "kalender", "event", "kultur", "feste")


def repair_mojibake(text: str) -> str:
    if not text:
        return ""
    for enc in ("latin1", "cp1252"):
        try:
            fixed = text.encode(enc).decode("utf-8")
            if fixed.count("\ufffd") < text.count("\ufffd") or ("Ã" in text and "Ã" not in fixed):
                return fixed
        except Exception:
            pass
    return text


def is_unwanted_event(title: str, note: str = "") -> bool:
    hay = f"{title} {note}".lower()
    if any(k in hay for k in KEEP_OVERRIDE_KEYWORDS):
        if "gottesdienst" in hay and not any(x in hay for x in ("festzelt", "party", "kirchweihbetrieb", "markt")):
            return True
        return False
    if re.search(r"\b(messe|sitzung|ausstellung)\b", hay):
        return True
    return any(k in hay for k in EXCLUDE_KEYWORDS)


def detect_place_from_text(fallback_place: str, *texts: str) -> str:
    combined = " ".join(repair_mojibake(t or "") for t in texts).lower()
    candidates = []
    for kommune, orte in KOMMUNEN_ORTSTEILE.items():
        for ort in orte:
            candidates.append((len(ort), ort.lower(), kommune))
    candidates.sort(reverse=True)
    for _, needle, kommune in candidates:
        if re.search(rf"(?<!\w){re.escape(needle)}(?!\w)", combined):
            return kommune
    return fallback_place


def extract_html_from_mhtml_or_text(raw: str) -> str:
    if "Content-Type: multipart/related" in raw or "Snapshot-Content-Location:" in raw:
        msg = email.message_from_string(raw)
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if payload is not None:
                    return payload.decode("utf-8", errors="replace")
    return raw


def fetch_raw(url: str) -> tuple[str, int, str]:
    clean_url = re.sub(r"^webcal://", "https://", url.strip(), flags=re.I)
    for verify in (True, False):
        try:
            r = requests.get(clean_url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True, verify=verify)
            r.raise_for_status()
            if not r.encoding or r.encoding.lower() in ("iso-8859-1", "windows-1252"):
                r.encoding = "utf-8"
            return r.text, r.status_code, r.url
        except requests.exceptions.SSLError:
            continue
        except requests.RequestException as exc:
            code = getattr(getattr(exc, "response", None), "status_code", 0)
            return "", code, clean_url
    return "", 0, clean_url


def is_noise(text: str) -> bool:
    low = text.lower()
    return any(w in low for w in BLOCK_WORDS)


def guess_year(month: int, ref_date: datetime) -> int:
    return ref_date.year + 1 if month < ref_date.month - 2 else ref_date.year


def extract_dates(text: str, ref_date: datetime) -> list[str]:
    found = []
    for d, m, y in DATE_FULL_RE.findall(text):
        found.append(f"{int(y):04d}-{int(m):02d}-{int(d):02d}")
    for d, m_name, y in DATE_WORD_RE.findall(text):
        month = MONTHS.get(m_name.lower())
        if month:
            year = int(y) if y else guess_year(month, ref_date)
            found.append(f"{year:04d}-{month:02d}-{int(d):02d}")
    valid = []
    for iso in found:
        try:
            datetime.strptime(iso, "%Y-%m-%d")
            valid.append(iso)
        except ValueError:
            pass
    return sorted(set(valid))


def parse_ics_dt(raw_dt: str) -> tuple[str, str]:
    m = re.search(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2}))?", raw_dt or "")
    if not m:
        return "", ""
    y, mo, d, hh, mm = m.groups()
    date_iso = f"{y}-{mo}-{d}"
    try:
        datetime.strptime(date_iso, "%Y-%m-%d")
    except ValueError:
        return "", ""
    time_str = f"{hh}:{mm} Uhr" if hh and mm else ""
    return date_iso, time_str


def make_event(
    place: str, url: str, title: str, start_date: str,
    end_date: str = "", time_str: str = "", note: str = "", source_tag: str = "",
) -> dict | None:
    title = repair_mojibake(" ".join(title.split()).strip(" ·|-–:,"))
    note = repair_mojibake(" ".join(note.split()))
    letters_only = re.findall(r"[a-zA-ZäöüÄÖÜß]", re.sub(r"\b(bis|uhr)\b", "", title, flags=re.I))
    if len(title) < 5 or len(letters_only) < 3 or title.lower() in GENERIC_TITLES or is_noise(title) or is_unwanted_event(title, note):
        return None
    if end_date and end_date < start_date:
        end_date = ""
    uid = int(hashlib.sha1(f"{place}|{start_date}|{title}".encode()).hexdigest()[:12], 16)
    ev = {
        "id": uid,
        "title": title[:140],
        "place": place,
        "startDate": start_date,
        "endDate": end_date,
        "time": time_str,
        "type": "Fest / Markt",
        "note": note[:140],
        "sourceUrl": url,
    }
    if source_tag:
        ev["sourceLabel"] = source_tag
    return ev


def parse_ics_text(place: str, url: str, raw: str, split_places: bool = False) -> list[dict]:
    unfolded = raw.replace("\r\n ", "").replace("\r\n\t", "").replace("\n ", "")
    events, block, in_ev = [], [], False
    for line in unfolded.splitlines():
        line = line.strip()
        if line == "BEGIN:VEVENT":
            in_ev, block = True, []
        elif line == "END:VEVENT":
            in_ev = False
            data = {}
            for row in block:
                if ":" not in row:
                    continue
                k, v = row.split(":", 1)
                cleaned_val = v.replace("\\n", " ").replace("\\,", ",").replace("\\;", ";").strip()
                data[k.split(";", 1)[0].upper()] = cleaned_val
            start_date, time_str = parse_ics_dt(data.get("DTSTART", ""))
            if not start_date:
                continue
            end_date, _ = parse_ics_dt(data.get("DTEND", ""))
            summary = data.get("SUMMARY", "")
            location = data.get("LOCATION", "")
            resolved_place = detect_place_from_text(place, location, summary) if split_places else place
            tag = "A6-Altmühl" if split_places else ""
            ev = make_event(resolved_place, url, summary, start_date, end_date, time_str, location, tag)
            if ev:
                events.append(ev)
        elif in_ev:
            block.append(line)
    return events


def extract_altmuehlland_a6(place: str, url: str, soup: BeautifulSoup, ref_date: datetime) -> list[dict]:
    events = []
    for dt in soup.find_all("dt"):
        box = dt.find("div", class_="events")
        if not box:
            continue
        left = box.find("div", class_="leftGallery")
        right = box.find("div", class_="rechts")
        h2 = right.find("h2") if right else None
        p_loc = right.find("p") if right else None
        if not left or not h2:
            continue
        date_raw = repair_mojibake(left.get_text(" ", strip=True))
        title = repair_mojibake(h2.get_text(" ", strip=True))
        loc_text = repair_mojibake(p_loc.get_text(" ", strip=True)) if p_loc else ""
        dates = extract_dates(date_raw, ref_date)
        if not dates:
            continue
        tm = TIME_STRICT_RE.search(date_raw)
        time_str = f"{int(tm.group(1)):02d}:{tm.group(2)} Uhr" if tm else ""
        resolved_place = detect_place_from_text(place, loc_text, title)
        note = loc_text if resolved_place == place else f"{loc_text} (via A6-Altmühl)".strip()
        ev = make_event(
            resolved_place,
            url,
            title,
            dates[0],
            dates[-1] if len(dates) > 1 else "",
            time_str,
            note,
            source_tag="A6-Altmühl",
        )
        if ev:
            events.append(ev)
    return events


def extract_json_ld(place: str, url: str, soup: BeautifulSoup) -> list[dict]:
    items = []
    for script in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            node = stack.pop()
            if isinstance(node, list):
                stack.extend(node)
                continue
            if not isinstance(node, dict):
                continue
            if isinstance(node.get("@graph"), list):
                stack.extend(node["@graph"])
            types = node.get("@type", [])
            types = [types] if isinstance(types, str) else (types or [])
            if any("event" in str(t).lower() for t in types):
                name = str(node.get("name") or "")
                start_raw = str(node.get("startDate") or "")
                end_raw = str(node.get("endDate") or "")
                m_date = re.match(r"(\d{4}-\d{2}-\d{2})", start_raw)
                if m_date and name:
                    m_end = re.match(r"(\d{4}-\d{2}-\d{2})", end_raw)
                    m_time = re.search(r"T(\d{2}:\d{2})", start_raw)
                    loc = node.get("location")
                    note = loc.get("name", "") if isinstance(loc, dict) else ""
                    ev = make_event(
                        place, url, name, m_date.group(1),
                        m_end.group(1) if m_end else "",
                        f"{m_time.group(1)} Uhr" if m_time else "",
                        str(note),
                    )
                    if ev:
                        items.append(ev)
    return items


def extract_wassertruedingen(place: str, url: str, soup: BeautifulSoup, ref_date: datetime) -> list[dict]:
    items = []
    for node in soup.find_all(string=re.compile(r"^\s*Termin:\s*$")):
        row = node.find_parent(["tr", "div", "p", "li"])
        if not row:
            continue
        row_text = " ".join(row.get_text(" ", strip=True).split())
        dates = extract_dates(row_text, ref_date)
        if not dates:
            continue
        tm = TIME_STRICT_RE.search(row_text)
        time_str = f"{int(tm.group(1)):02d}:{tm.group(2)} Uhr" if tm else ""
        heading = row.find_previous(["h1", "h2", "h3", "h4"])
        title = " ".join(heading.get_text(" ", strip=True).split()) if heading else ""
        note = ""
        ort_label = row.find_next(string=re.compile(r"^\s*Ort:\s*$"))
        if ort_label:
            ort_row = ort_label.find_parent(["tr", "div", "p"])
            if ort_row:
                note = " ".join(ort_row.get_text(" ", strip=True).replace("Ort:", "").split())
        ev = make_event(place, url, title, dates[0], dates[-1] if len(dates) > 1 else "", time_str, note)
        if ev:
            items.append(ev)
    return items


def extract_burgoberbach_cross7(place: str, url: str, soup: BeautifulSoup, ref_date: datetime) -> list[dict]:
    items = []
    for row in soup.find_all("c7-row"):
        title_el = row.find("c7-row-title")
        date_el = row.find("c7-row-date")
        if not title_el or not date_el:
            continue
        title = " ".join(title_el.get_text(" ", strip=True).split())
        date_text = " ".join(date_el.get_text(" ", strip=True).split())
        dates = extract_dates(date_text, ref_date)
        if not dates:
            continue
        tm = TIME_STRICT_RE.search(date_text)
        time_str = f"{int(tm.group(1)):02d}:{tm.group(2)} Uhr" if tm else ""
        loc_el = row.find("c7-address-location")
        note = " ".join(loc_el.get_text(" ", strip=True).split()) if loc_el else ""
        link_el = row.find("a", href=re.compile(r"c7-item="))
        ev_url = urljoin(url, link_el["href"]) if link_el else url
        ev = make_event(place, ev_url, title, dates[0], "", time_str, note)
        if ev:
            items.append(ev)

    info_box = soup.find(id="infoboxbereich")
    if info_box:
        txt = repair_mojibake(info_box.get_text("\n", strip=True))
        for m in re.finditer(r"(\d{2}\.\d{2}\.20\d{2})\s*um\s*(\d{1,2})[.:](\d{2})\s*Uhr", txt):
            d_str, hh, mm = m.groups()
            dd, mm_d, yyyy = d_str.split(".")
            iso = f"{yyyy}-{mm_d}-{dd}"
            ev = make_event(place, url, "Bauerntheater: Brautschau im Irrenhaus", iso, "", f"{int(hh):02d}:{mm} Uhr", "Turnhalle Burgoberbach")
            if ev:
                items.append(ev)
    return items


def extract_cms_cards(place: str, url: str, soup: BeautifulSoup, ref_date: datetime) -> list[dict]:
    items, seen_local = [], set()
    for heading in soup.find_all(["h2", "h3", "h4"]):
        title = " ".join(heading.get_text(" ", strip=True).split())
        if len(title) < 5 or is_noise(title):
            continue
        block, block_text = heading, ""
        for _ in range(4):
            if not block.parent:
                break
            block = block.parent
            txt = " ".join(block.get_text(" ", strip=True).split())
            if extract_dates(txt, ref_date) and len(txt) < 1500:
                block_text = txt
                break
        if not block_text:
            continue
        dates = extract_dates(block_text, ref_date)
        tm = TIME_STRICT_RE.search(block_text)
        time_str = f"{int(tm.group(1)):02d}:{tm.group(2)} Uhr" if tm else ""
        a = heading.find("a", href=True) or heading.find_parent("a", href=True)
        ev_url = urljoin(url, a["href"]) if a else url
        sig = (dates[0], title.lower())
        if sig in seen_local:
            continue
        seen_local.add(sig)
        ev = make_event(place, ev_url, title, dates[0], dates[-1] if len(dates) > 1 else "", time_str)
        if ev:
            items.append(ev)
    return items


def extract_generic_containers(place: str, url: str, soup: BeautifulSoup, ref_date: datetime) -> list[dict]:
    items = []
    for tag in ("article", "tr", "li", "section", "div"):
        for el in soup.find_all(tag):
            if tag == "div" and not (
                el.find("time")
                or (el.get("class") and any(k in " ".join(el.get("class")).lower() for k in ("event", "termin", "cal", "item", "card")))
            ):
                continue
            text = " ".join(el.get_text(" ", strip=True).split())
            if len(text) < 12 or len(text) > 420 or is_noise(text):
                continue
            dates = extract_dates(text, ref_date)
            if not dates:
                continue
            tm = TIME_STRICT_RE.search(text)
            time_str = f"{int(tm.group(1)):02d}:{tm.group(2)} Uhr" if tm else ""
            cleaned = re.sub(r"\bmehr anzeigen\b", "", text, flags=re.I)
            cleaned = DATE_FULL_RE.sub("", cleaned)
            cleaned = DATE_WORD_RE.sub("", cleaned)
            cleaned = TIME_STRICT_RE.sub("", cleaned)
            cleaned = re.sub(r"\bTermin:\s*[-–]?\s*(?:bis)?\s*", "", cleaned, flags=re.I)
            ev = make_event(place, url, cleaned, dates[0], dates[-1] if len(dates) > 1 else "", time_str)
            if ev:
                items.append(ev)
    return items


def find_subpage_links(base_url: str, html: str, limit: int = 3) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    base_host = urlparse(base_url).netloc.lower()
    found, seen = [], {base_url.rstrip("/")}
    for a in soup.find_all("a", href=True):
        href = urljoin(base_url, a["href"]).split("#")[0]
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https") or parsed.netloc.lower() != base_host:
            continue
        hay = f"{href} {a.get_text(' ', strip=True)}".lower()
        if any(k in hay for k in LINK_KEYWORDS) and not any(x in hay for x in ("grundschule", "mkd/")):
            norm = href.rstrip("/")
            if norm not in seen:
                seen.add(norm)
                found.append(href)
                if len(found) >= limit:
                    break
    return found


def parse_page(place: str, url: str, raw_html: str, ref_date: datetime, split_places: bool = False) -> list[dict]:
    if "BEGIN:VCALENDAR" in raw_html or url.lower().endswith(".ics"):
        return parse_ics_text(place, url, raw_html, split_places=split_places)

    html = extract_html_from_mhtml_or_text(raw_html)
    soup = BeautifulSoup(html, "html.parser")
    ld_events = extract_json_ld(place, url, soup)
    for tag in soup(["nav", "footer", "header", "script", "style", "noscript"]):
        tag.decompose()

    if "altmuehlland-a6.de" in url.lower():
        res = extract_altmuehlland_a6(place, url, soup, ref_date)
    elif "wassertruedingen.de" in url.lower():
        res = extract_wassertruedingen(place, url, soup, ref_date)
    elif "burgoberbach.de" in url.lower() or soup.find("c7-row"):
        res = extract_burgoberbach_cross7(place, url, soup, ref_date)
    elif ("/seite-" in url.lower() and "suche-none" in url.lower()) or "kalenderansicht" in url.lower():
        res = extract_cms_cards(place, url, soup, ref_date)
    else:
        res = extract_generic_containers(place, url, soup, ref_date)

    return ld_events + res


def is_similar_event(ev1: dict, ev2: dict) -> bool:
    if ev1["id"] == ev2["id"]:
        return True
    if ev1["place"].lower() != ev2["place"].lower() or ev1["startDate"] != ev2["startDate"]:
        return False
    if ev1["title"].lower() == ev2["title"].lower():
        return True
    if ev1["time"] and ev2["time"] and ev1["time"] != ev2["time"]:
        return False
    w1 = {w for w in re.findall(r"[a-zäöüß]{5,}", ev1["title"].lower())}
    w2 = {w for w in re.findall(r"[a-zäöüß]{5,}", ev2["title"].lower())}
    stop = {"veranstaltungen", "heimat", "öffentliches", "vereine", "jugend", "gewerbe", "gemeinde"}
    return bool((w1 - stop) & (w2 - stop))


def main():
    parser = argparse.ArgumentParser(description="Hesselberg Event-Scraper")
    parser.add_argument("--yearly", action="store_true", help="Auch Jahreskalender-Orte sofort prüfen")
    args = parser.parse_args()

    ref_date = datetime.now()
    include_yearly = args.yearly or ref_date.month == 1

    cutoff_past = (ref_date - timedelta(days=KEEP_SINCE_DAYS)).strftime("%Y-%m-%d")
    cutoff_future = (ref_date + timedelta(days=MAX_AHEAD_DAYS)).strftime("%Y-%m-%d")

    all_events, missing, skipped_yearly = [], [], []
    seen_ids = set()
    print(f"Zeitfenster: {cutoff_past} bis {cutoff_future} | Jahreskalender-Abruf: {'JA' if include_yearly else 'NEIN'}\n")

    for src in SOURCES:
        place = src["place"]
        base_url = src["url"].format(from_date=cutoff_past, to_date=cutoff_future)
        if src.get("schedule") == "yearly" and not include_yearly:
            skipped_yearly.append(place)
            print(f"[--] {place:<20} pausiert (jährlicher Kalender)")
            continue

        page_events = []
        status_code, total_bytes = 0, 0
        split_places = bool(src.get("split_places"))

        if "/seite-1/suche-none" in base_url:
            for page_num in range(1, MAX_PAGES + 1):
                page_url = base_url.replace("/seite-1/suche-none", f"/seite-{page_num}/suche-none")
                raw, code, _ = fetch_raw(page_url)
                if page_num == 1:
                    status_code = code
                if not raw:
                    break
                total_bytes += len(raw)
                found = parse_page(place, page_url, raw, ref_date, split_places=split_places)
                if not found and page_num > 1:
                    break
                page_events.extend(found)
        else:
            raw, status_code, _ = fetch_raw(base_url)
            if raw:
                total_bytes = len(raw)
                page_events.extend(parse_page(place, base_url, raw, ref_date, split_places=split_places))
                if not page_events or src.get("crawl_subpages"):
                    for sub_url in find_subpage_links(base_url, raw):
                        sub_raw, _, _ = fetch_raw(sub_url)
                        if sub_raw:
                            page_events.extend(parse_page(place, sub_url, sub_raw, ref_date, split_places=split_places))

        added = 0
        for ev in page_events:
            eff_start = ev["startDate"]
            eff_end = ev["endDate"] or ev["startDate"]
            if eff_end < cutoff_past or eff_start > cutoff_future:
                continue
            if ev["id"] in seen_ids or any(is_similar_event(ev, existing) for existing in all_events):
                continue
            seen_ids.add(ev["id"])
            all_events.append(ev)
            added += 1

        if added == 0 and not split_places:
            missing.append(place)
        print(f"[{added:2d}] {place:<20} HTTP {status_code} | {total_bytes:6d} B")

    all_events.sort(key=lambda e: (e["startDate"], e["time"], e["place"]))

    out = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "window": {"from": cutoff_past, "to": cutoff_future},
        "sourcesChecked": len(SOURCES) - len(skipped_yearly),
        "skippedYearly": skipped_yearly,
        "events": all_events,
    }
    with open("events.json", "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    print(f"\nGesamt gespeichert: {len(all_events)} Termine in events.json")
    if missing:
        print("Ohne Treffer im aktuellen 1-Monats-Fenster:", ", ".join(missing))


if __name__ == "__main__":
    main()
