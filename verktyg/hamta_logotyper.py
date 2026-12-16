"""Hämtar klubblogotyper från swehockeys klubbsidor per distrikt (stats.swehockey.se/District/<namn>).

    python verktyg/hamta_logotyper.py              # alla distrikt i DISTRIKTSIDOR
    python verktyg/hamta_logotyper.py Skane Smaland
    python verktyg/hamta_logotyper.py --alla Dalarna Varmland   # alla klubbar, även utan lag i datan
                                                                # (ny region innan datan är hämtad)

Bara klubbar som har ett lag i säsongens data tas med (matchas som på sidan: lagBas/klubbForLag i
index.html). Nya loggor skalas ner till 48x48 (PNG, genomskinlig kant) och sparas i logos/, och
LOGOTYPER i index.html fylls på. Befintliga loggor och namn rörs inte. Kräver Pillow (pip install pillow).
Körs för hand när en ny region läggs till - inte i den dagliga uppdateringen.
"""
import io, json, os, re, sys, unicodedata, urllib.request

MAPP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, MAPP)
import hockeydata, swehockey
from PIL import Image, ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True  # några av swehockeys bilder är avkortade men går att visa

# Distriktens klubbsidor på swehockey (sökvägen efter /District/)
DISTRIKTSIDOR = ["Stockholm", "Uppland", "Sodermanland", "Gotland",
                 "Skane", "Smaland", "Vastergotland", "Goteborg", "Ostergotland", "BohuslanDals", "Blekinge",
                 "Dalarna", "Gastrikland", "Halsingland", "Varmland", "Vastmanland", "Orebro",
                 "JamtlHarjedalen", "Medelpad", "Norrbotten", "Vasterbotten", "Angermanland"]
FARGORD = re.compile(r"\s+(?:\d+|blå|vit|röd|svart|gul|grön|orange|lila|rosa|grå)$")


def norm(s):
    """Gemener, utan parenteser och skiljetecken, och utan genitiv-s ('Trångsunds IF' = 'Trångsund IF')."""
    s = re.sub(r"\(.*?\)", " ", s.lower())
    s = re.sub(r"[^a-zåäöéü0-9]+", " ", s).strip()
    return " ".join(re.sub(r"(?<=\w\w\w)s$", "", w) for w in s.split())


def lag_bas(namn):
    """'Brinkens IF1' -> 'brinkens if', 'AIK gul' -> 'aik', 'Bålsta HC/Almtuna IS' -> 'bålsta hc'."""
    s = re.sub(r"(\D)\d+$", r"\1", norm(namn.split("/")[0]))
    while True:
        f = FARGORD.sub("", s)
        if f == s:
            return s.strip()
        s = f


def klubb_for(lag, klubbar):
    """Klubbnamnet (ur klubbar) som laget hör till, eller None. Längsta träff vinner."""
    b, hel = lag_bas(lag), norm(lag.split("/")[0])  # hel: med siffror och färg ('HV 71 Blå', 'HA74')
    bast = None
    for k in klubbar:
        c = norm(k)
        if (b == c or b.startswith(c + " ") or (len(b) >= 4 and c.startswith(b + " "))
                or hel == c or hel.startswith(c + " ")):
            if not bast or len(c) > len(norm(bast)):
                bast = k
    return bast


def slug(s):
    s = "".join(c for c in unicodedata.normalize("NFKD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def klubbsida(distrikt):
    t = swehockey.get(f"/District/{distrikt}")
    par = re.findall(r'<img[^>]+src="(https://blob\.api\.swehockey\.net/blob/[^"]+)"[^>]*>\s*'
                     r'<figcaption[^>]*>\s*([^<]+?)\s*</figcaption>', t)
    return [(re.sub(r"\s+", " ", swehockey.clean(namn)), url) for url, namn in par]


def skala(data):
    bild = Image.open(io.BytesIO(data)).convert("RGBA")
    bild.thumbnail((48, 48), Image.LANCZOS)
    ut = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    ut.paste(bild, ((48 - bild.width) // 2, (48 - bild.height) // 2), bild)
    buf = io.BytesIO()
    ut.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def main():
    alla_klubbar = "--alla" in sys.argv
    distrikt = [a for a in sys.argv[1:] if a != "--alla"] or DISTRIKTSIDOR
    _, grupper = hockeydata.las_sasong(hockeydata.las_index()["senaste"])
    lagnamn = {r[1] for g in grupper for r in (g.get("tabell") or []) + (g.get("spelare") or [])}

    sida = os.path.join(MAPP, "index.html")
    html = open(sida, encoding="utf8").read()
    m = re.search(r"const LOGOTYPER = (\{.*?\});", html)
    logotyper = json.loads(m.group(1))
    # Lagnamn som redan är kopplade för hand (LAG_TILL_KLUBB), även i varianter ("Nacka HK blå")
    handkopplade = {lag_bas(k): v for k, v in json.loads(re.search(r"const LAG_TILL_KLUBB = (\{.*?\});", html).group(1)).items()}
    def klubb(lag, klubbar):
        return handkopplade.get(lag_bas(lag)) or klubb_for(lag, klubbar)

    kandidater = {}
    for d in distrikt:
        try:
            for namn, url in klubbsida(d):
                kandidater.setdefault(namn, url)
        except Exception as e:
            print(f"{d}: kunde inte läsas ({e})")
    # Klubbar med minst ett lag i datan, som inte redan har en logga
    alla = list(logotyper) + [k for k in kandidater if k not in logotyper]
    anvanda = ({klubb(l, alla) for l in lagnamn} | (set(kandidater) if alla_klubbar else set())) - {None}
    nya = sorted(k for k in anvanda if k not in logotyper and k in kandidater)
    for namn in nya:
        try:
            req = urllib.request.Request(kandidater[namn], headers={"User-Agent": "Mozilla/5.0"})
            data = skala(urllib.request.urlopen(req, timeout=60).read())
        except Exception as e:
            print(f"  {namn}: hoppas över ({e})")
            continue
        fil = f"logos/{slug(namn)}.png"
        open(os.path.join(MAPP, fil), "wb").write(data)
        logotyper[namn] = fil
        print(f"  ny: {namn} -> {fil}")
    utan = sorted(l for l in lagnamn if not klubb(l, list(logotyper)))
    ny_rad = "const LOGOTYPER = " + json.dumps(dict(sorted(logotyper.items(), key=lambda x: x[0].lower())),
                                               ensure_ascii=False, separators=(", ", ": ")) + ";"
    open(sida, "w", encoding="utf8", newline="").write(html[:m.start()] + ny_rad + html[m.end():])
    print(f"{len(nya)} nya loggor. Lag utan logga: {len(utan)}")
    for l in utan:
        print("   ", l)


if __name__ == "__main__":
    main()
