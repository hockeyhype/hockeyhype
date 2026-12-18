"""Hittar alla ungdomsserier (grupper) för en säsong i valda distrikt på stats.swehockey.se.

    python hitta_serier.py                    # region Öst, skriver serier.json
    python hitta_serier.py --distrikt Stockholm Uppland
    python hitta_serier.py --lagg-till        # lägger bara till nya serier i befintliga serier.json
                                              # (används av morgonkörningen)

Går igenom distriktets meny på swehockey, plockar ut ungdomsligorna (U13-U16 pojkar och flickor)
och listar säsongens grupper i varje liga. Cuper, träningsmatcher och yngre åldrar hoppas över.
Resultatet sparas i serier.json och läses av uppdateringen.
"""
import argparse, html, json, os, re
import hockeydata, swehockey

# Distriktens startsidor på swehockey (en liga i distriktet - menyn är densamma på alla dess sidor)
DISTRIKT = {
    "Stockholm": {"region": "Öst", "id": "22117"},
    "Uppland": {"region": "Öst", "id": "22022"},
    "Södermanland": {"region": "Öst", "id": "22017"},
    "Gotland": {"region": "Öst", "id": "11256"},  # inga egna ungdomsserier 2026-27 - lagen spelar i Stockholm
    "Skåne": {"region": "Syd", "id": "22405"},
    "Småland": {"region": "Syd", "id": "20996"},
    "Västergötland": {"region": "Syd", "id": "20981"},
    "Göteborg": {"region": "Syd", "id": "22190"},
    "Östergötland": {"region": "Syd", "id": "21224"},
    "Bohuslän-Dal": {"region": "Syd", "id": "22175"},
    "Blekinge": {"region": "Syd", "id": "22125"},
    "Jämtland/Härjedalen": {"region": "Norr", "id": "22112"},
    "Medelpad": {"region": "Norr", "id": "15191"},
    "Norrbotten": {"region": "Norr", "id": "21570"},
    "Västerbotten": {"region": "Norr", "id": "15165"},
    "Ångermanland": {"region": "Norr", "id": "15167"},
    "Dalarna": {"region": "Väst", "id": "21663"},
    "Gästrikland": {"region": "Väst", "id": "21815"},
    "Hälsingland": {"region": "Väst", "id": "22065"},
    "Värmland": {"region": "Väst", "id": "22024"},
    "Västmanland": {"region": "Väst", "id": "21846"},
    "Örebro": {"region": "Väst", "id": "21690"},  # bara DM från tidigare säsonger 2026-27 - lagen spelar i Skåne/Småland
}
# Serier som ligger under regionen och inte under något distrikt, men som hör till region Öst
REGIONSERIER = {"Öst": ["21274", "21271", "22243", "22242", "21267", "21742", "21741"]}
# Regionens juniorligor per åldersklass (U18/U20 Div 1 och Regional i regionmenyn). Varje ligas sida
# listar ligans alla grupper - nya grupper där läggs till av sig själva. Byts ut när säsongen byts.
REGIONLIGOR = {
    "Öst": {"U18H": ["21274", "22243"], "U20H": ["22447", "22446"], "U19F": ["21268"]},
    # Syd: U18 Ettan/Div 1, Regional och Div 2, U20 Div 1 och U16 Regional Pojk. Menyns "U20 Regional"
    # pekar på en äldre säsong (J20) och är inte med.
    "Syd": {"U18H": ["22497", "22558", "22536"], "U20H": ["21566"], "U16P": ["21144"], "U19F": ["21788"]},
    # Norr: U13-U16 spelas i regionens egna ligor. Ingen U15-serie 2026-27 (menyn pekar på 2025-26).
    "Norr": {"U18H": ["22549", "22601"], "U20H": ["22453"], "U16P": ["21678", "22438"], "U14P": ["21684"],
             "U13P": ["21668"], "U16F": ["21975"], "U19F": ["21778"]},
    # Väst: ingen U19 Dam Regional 2026-27 (menyn pekar på 2025-26)
    "Väst": {"U18H": ["21555", "22267"], "U20H": ["21552", "21053"], "U16P": ["21235"], "U16F": ["21546"]},
    # Nationella serier (swehockeys meny "Nationell"): U20 och U18 Nationell med SM-slutspel, U16 SM-slutspel
    # och U19 Dam Nationell
    "Nationell": {"U20H": ["20964"], "U18H": ["22474"], "U16P": ["22432"], "U19F": ["21000"]},
}
# Serier vars namn inte säger åldern - id: (kategori, namn på sidan). TV-pucken spelas av distriktslag
# med 16-åringar (födda 2011 säsongen 2026-27).
NAMNGIVNA_SERIER = {"Nationell": {
    "22401": ("U20H", "Play Off till U20 Nationell"),
    "21878": ("U16P", "TV-pucken Pojkar Grupp A"), "21879": ("U16P", "TV-pucken Pojkar Grupp B"),
    "21880": ("U16P", "TV-pucken Pojkar Grupp C"), "21881": ("U16P", "TV-pucken Pojkar Grupp D"),
    "21882": ("U16P", "TV-pucken Pojkar Slutspel"),
    "21932": ("U16F", "TV-pucken Flickor Grupp A"), "21933": ("U16F", "TV-pucken Flickor Grupp B"),
    "21934": ("U16F", "TV-pucken Flickor Grupp C"), "21935": ("U16F", "TV-pucken Flickor Grupp D"),
    "21936": ("U16F", "TV-pucken Flickor Slutspel"),
}}
# Yngsta åldern som tas med, och åldrar utan spelarstatistik på swehockey (bara tabell och schema)
YNGST = 13
ENDAST_TABELL = ("U13", "U14")

SASONG = "2026-27"
NAVORD = {"Schedule & Results", "Live", "Overview", "Schedule", "Standings", "Tot/H/A"}
SKIPPA = re.compile(r"cup|trophy|games|träning|preseas|camp|turnering|poolspel|vårcup|elitcup|kom in|anpassad", re.I)


def kategori(namn):
    """Som _kategori, men serier som heter "Flickor" är flickserier, och U18 och U20 (juniorer) är
    annars alltid herr."""
    k = _kategori(namn)
    if k and k[-1] == "P" and re.search(r"flick|\bdam\b", namn, re.I):
        return f"{k[:3]}F"
    return f"{k[:3]}H" if k and k[-1] == "P" and int(k[1:3]) >= 17 else k


def _kategori(namn):
    """'U15P Blå Grupp 1' -> U15P, 'U16 P Södermanland' -> U16P, 'F14 ...' -> U14F, 'U14' -> U14P."""
    n = namn.replace("\xa0", " ")
    # Åldersspann ('U16 - U13F', 'U13-16 Flick'): den äldsta åldern
    m = re.match(r"\s*U\s?(\d{2})\s?-\s?U?\s?(\d{2})\s?([PF]\b)?", n)
    if m:
        return f"U{max(m.group(1), m.group(2))}{m.group(3) or 'P'}"
    m = re.match(r"\s*U\s?(\d{2})\s?([PF])\b", n) or re.match(r"\s*U\s?(\d{2})\b()", n)
    if m:
        return f"U{m.group(1)}{m.group(2) or 'P'}"
    m = re.match(r"\s*F\s?(\d{2})\b", n)
    if m:
        return f"U{m.group(1)}F"
    m = re.match(r"\s*U\s?(\d{2})\s?H\b", n)
    return f"U{m.group(1)}H" if m else None


def text(s):
    return re.sub(r"\s+", " ", html.unescape(s).replace("\xa0", " ")).strip()


def lankar(t):
    return [(typ, gid, text(namn)) for typ, gid, namn in
            re.findall(r'<a href="/ScheduleAndResults/(\w+)/(\d+)"[^>]*>\s*([^<]*?)\s*</a>', t)]


def distriktsmeny(did):
    """Distriktets ligor: rullgardinslistan på distriktets sidor (säsongslistan hoppas över)."""
    t = swehockey.get(f"/ScheduleAndResults/Overview/{did}")
    if "<option" not in t:  # vissa distrikt länkas till en ren schemasida
        t = swehockey.get(f"/ScheduleAndResults/Schedule/{did}")
    meny = []
    for gid, namn in re.findall(r'<option[^>]*value="/ScheduleAndResults/\w+/(\d+)"[^>]*>([^<]*)</option>', t):
        namn = text(namn)
        if not re.fullmatch(r"\d{4}-\d{2}", namn) and (gid, namn) not in meny:
            meny.append((gid, namn))
    return meny


def ligans_grupper(gid, foljd=True):
    """Grupperna i ligans trädmeny för säsongen, t.ex. 'U15P Blå Grupp 1', 'U15P DM Röd Grupp 2'."""
    t = swehockey.get(f"/ScheduleAndResults/Overview/{gid}")
    poster = re.findall(r'<li class="(\w+Item) list-group-item[^"]*">\s*(?:<[^a][^>]*>\s*)*'
                        r'<a href="/ScheduleAndResults/(\w+)/(\d+)">\s*([^<]*?)\s*</a>', t)
    grupper, i_sasong = [], False
    for klass, typ, id_, namn in poster:
        namn = text(namn)
        if re.fullmatch(r"\d{4}-\d{2}", namn):
            if i_sasong:
                break
            if namn == SASONG and klass != "openItem":
                # Menyn pekade på en äldre säsong - följ länken till den aktuella
                return ligans_grupper(id_, False) if foljd else []
            i_sasong = namn == SASONG
            continue
        # Mellannivåer i trädet heter bara som kategorin ("U15P") och är inga egna grupper
        if not i_sasong or namn in NAVORD or re.fullmatch(r"(U\s?\d{2}\s?[PFH]?|F\s?\d{2})", namn):
            continue
        if id_ not in [g[0] for g in grupper]:
            grupper.append((id_, namn))
    return grupper


def regionligans_grupper(gid, kat="U18H"):
    """Grupperna i åldersklassen kat i en regionligas trädmeny (regionsidorna saknar säsongsrubriker i
    trädet). Ligans egen sida kan vara länkad som Live eller Schedule i stället för Overview."""
    t = swehockey.get(f"/ScheduleAndResults/Overview/{gid}")
    grupper = []
    for typ, id_, namn in re.findall(r'<li class="\w+Item list-group-item[^"]*">\s*(?:<[^a][^>]*>\s*)*'
                                     r'<a href="/ScheduleAndResults/(\w+)/(\d+)">\s*([^<]*?)\s*</a>', t):
        namn = text(namn)
        if namn in NAVORD or SKIPPA.search(namn) or kategori(namn) != kat:
            continue
        if id_ not in [g[0] for g in grupper]:
            grupper.append((id_, namn))
    return grupper


def skriv_ut(namn, grupper, extra=""):
    print(f"{namn}: {extra}{len(grupper)} grupper")
    for g in grupper:
        print(f"   {g['id']}  {g['kategori']:5} {'(tabell) ' if g['endast_tabell'] else ''}{g['serie']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--distrikt", nargs="*", default=list(DISTRIKT))
    ap.add_argument("--ut", default="serier.json")
    ap.add_argument("--lagg-till", action="store_true",
                    help="behåll befintliga serier och lägg bara till nya (inget tas bort automatiskt)")
    args = ap.parse_args()

    resultat = {"sasong": SASONG, "distrikt": {}}
    for d in args.distrikt:
        info = DISTRIKT[d]
        ligor = [(gid, namn) for gid, namn in distriktsmeny(info["id"])
                 if kategori(namn) and not SKIPPA.search(namn) and int(kategori(namn)[1:3]) >= YNGST]
        grupper = []
        for gid, liganamn in ligor:
            for id_, namn in ligans_grupper(gid):
                kat = kategori(namn) or kategori(liganamn)
                if not kat or SKIPPA.search(namn) or id_ in [g["id"] for g in grupper]:
                    continue
                grupper.append({"id": id_, "serie": namn, "kategori": kat,
                                "endast_tabell": kat.startswith(ENDAST_TABELL)})
        if grupper:
            resultat["distrikt"][d] = {"region": info["region"], "grupper": grupper}
        skriv_ut(d, grupper, f"{len(ligor)} ligor, ")

    # U18- och U20-serierna spelas på regionnivå och ligger inte under något distrikt
    kanda = {g["id"]: g["serie"] for g in hockeydata.las_sasong(SASONG)[1]}
    for region in sorted(set(REGIONSERIER) | set(REGIONLIGOR) | set(NAMNGIVNA_SERIER)):
        hittade, kat_for = {}, {id_: "U18H" for id_ in REGIONSERIER.get(region, [])}
        for id_, (kat, namn) in NAMNGIVNA_SERIER.get(region, {}).items():
            hittade[id_], kat_for[id_] = namn, kat
        for kat, ligor in REGIONLIGOR.get(region, {}).items():
            for liga in ligor:
                try:
                    for id_, namn in regionligans_grupper(liga, kat):
                        hittade.setdefault(id_, namn)
                        kat_for.setdefault(id_, kat)
                except Exception as fel:
                    print(f"Kunde inte läsa regionligan {liga}: {fel}")
        ids = list(REGIONSERIER.get(region, [])) + [i for i in hittade if i not in REGIONSERIER.get(region, [])]
        grupper = []
        for id_ in ids:
            # Behåll namnet vi redan har; nya grupper får namnet från swehockeys meny
            namn = kanda.get(id_) or hittade.get(id_) or dict(ligans_grupper(id_)).get(id_) or id_
            grupper.append({"id": id_, "serie": namn, "kategori": kat_for[id_],
                            "endast_tabell": kat_for[id_].startswith(ENDAST_TABELL)})
        resultat["distrikt"][f"Region {region}"] = {"region": region, "grupper": grupper}
        skriv_ut(f"Region {region}", grupper)
    if args.lagg_till and os.path.exists(args.ut):
        # Lägger bara till. En serie som saknas i menyn (eller en sida som inte gick att läsa)
        # ska inte få serier att försvinna från sidan - borttagning görs för hand.
        gamla = json.load(open(args.ut, encoding="utf8"))
        kanda_id = {g["id"] for v in gamla["distrikt"].values() for g in v["grupper"]}
        nya = []
        for d, v in resultat["distrikt"].items():
            mal = gamla["distrikt"].setdefault(d, {"region": v["region"], "grupper": []})
            for g in v["grupper"]:
                if g["id"] not in kanda_id:
                    mal["grupper"].append(g)
                    nya.append(f"{d}: {g['serie']} ({g['id']})")
        resultat = gamla
        print(f"\nNYA SERIER: {len(nya)}")
        print("\n".join("  " + n for n in nya))
    open(args.ut, "w", encoding="utf8").write(json.dumps(resultat, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
