"""
pdf_druck.py -- edle PDFs (WeasyPrint): Jahreshoroskop und Geburtshoroskop (Tiefen-Analyse).

Design wie das Soraya-Logo: Nachtviolett, Gold, Cormorant Garamond + Cinzel + Inter (alle OFL, Ordner druck/).
Die Texte kommen fertig aus der Engine; hier wird nur gesetzt (keine KI).
"""
from __future__ import annotations

import html
import os
import re
from datetime import date

import namen

ORDNER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "druck")
GLYPHE = {"Ari": "♈", "Tau": "♉", "Gem": "♊", "Can": "♋", "Leo": "♌", "Vir": "♍", "Lib": "♎", "Sco": "♏",
          "Sag": "♐", "Cap": "♑", "Aqu": "♒", "Pis": "♓"}

T = {
    "de": {"monate": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
                      "November", "Dezember"],
           "jahr_titel": "Persönliches Jahreshoroskop", "fuer": "für {name}", "geboren": "Geboren", "sonne": "Sonne",
           "mond": "Mond", "aszendent": "Aszendent", "kurz": "Dein Jahr in Kürze", "sternstunden": "Die Sternstunden des Jahres",
           "langsam": "Hier langsamer", "blick": "Das Jahr auf einen Blick", "monatweise": "Monat für Monat",
           "spalte": ["Monat", "Wort des Monats", "Liebe", "Arbeit", "Energie"], "legende": "●●● = besonders günstige Zeit",
           "himmel": "Am Himmel", "liebe": "Liebe & Familie", "arbeit": "Arbeit & Geld", "tipp": "Für dich", "tag": "Besonderer Tag",
           "weg": "Für deinen Weg", "app": "Jeden Tag: Soraya",
           "app_text": "In der Soraya-App bekommst du jeden Tag dein persönliches Horoskop aus deinem eigenen Geburtshoroskop – und kannst den Sternen jederzeit Fragen stellen.",
           "app_link": "Kostenlos bei Google Play: „Soraya Astro“",
           "hinweis": "Dieses Horoskop wurde aus deinem Geburtshoroskop und dem Lauf der Planeten {jahr} berechnet. Es dient der Selbsterkenntnis und Unterhaltung und ersetzt keine medizinische, rechtliche oder finanzielle Beratung.",
           "haus": "Haus", "portrait": "Dein Horoskop in Kürze", "qr": "Scannen und gratis starten", "radix_titel": "Dein Geburtshoroskop", "radix_unter": "Persönliche Tiefen-Analyse", "planeten": "Deine Planeten",
           "spalte_pl": ["Planet", "Zeichen", "Haus"],
           "radix_hinweis": "Diese Deutung wurde aus deinem Geburtshoroskop berechnet. Sie dient der Selbsterkenntnis und Unterhaltung und ersetzt keine medizinische, rechtliche oder finanzielle Beratung.",
           "fuss": "Soraya · {was}"},
    "en": {"monate": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                      "November", "December"],
           "jahr_titel": "Personal yearly horoscope", "fuer": "for {name}", "geboren": "Born", "sonne": "Sun", "mond": "Moon",
           "aszendent": "Ascendant", "kurz": "Your year at a glance", "sternstunden": "Your star moments",
           "langsam": "Time to slow down", "blick": "The year at a glance", "monatweise": "Month by month",
           "spalte": ["Month", "Word of the month", "Love", "Work", "Energy"], "legende": "●●● = especially favourable",
           "himmel": "In the sky", "liebe": "Love & family", "arbeit": "Work & money", "tipp": "For you", "tag": "Key day",
           "weg": "For your journey", "app": "Every day: Soraya",
           "app_text": "In the Soraya app you get your personal horoscope every day, calculated from your own birth chart – and you can ask the stars anything, any time.",
           "app_link": "Free on Google Play: “Soraya Astro”",
           "hinweis": "This horoscope was calculated from your birth chart and the movement of the planets in {jahr}. It is meant for self-reflection and entertainment and does not replace medical, legal or financial advice.",
           "haus": "House", "portrait": "Your chart in brief", "qr": "Scan to start for free", "radix_titel": "Your birth chart", "radix_unter": "Personal in-depth reading", "planeten": "Your planets",
           "spalte_pl": ["Planet", "Sign", "House"],
           "radix_hinweis": "This reading was calculated from your birth chart. It is meant for self-reflection and entertainment and does not replace medical, legal or financial advice.",
           "fuss": "Soraya · {was}"},
    "hu": {"monate": ["Január", "Február", "Március", "Április", "Május", "Június", "Július", "Augusztus", "Szeptember",
                      "Október", "November", "December"],
           "jahr_titel": "Személyes éves horoszkóp", "fuer": "{name} részére", "geboren": "Született", "sonne": "Nap",
           "mond": "Hold", "aszendent": "Aszcendens", "kurz": "Az éved röviden", "sternstunden": "Az év csillagórái",
           "langsam": "Ilyenkor lassíts", "blick": "Az év egy pillantással", "monatweise": "Hónapról hónapra",
           "spalte": ["Hónap", "A hónap szava", "Szerelem", "Munka", "Energia"], "legende": "●●● = különösen kedvező időszak",
           "himmel": "Az égen", "liebe": "Szerelem és család", "arbeit": "Munka és pénz", "tipp": "Neked", "tag": "Kiemelt nap",
           "weg": "Útravaló", "app": "Minden napra: Soraya",
           "app_text": "A Soraya appban minden nap személyes horoszkópot kapsz a saját születési képletedből – és bármikor kérdezhetsz a csillagokról.",
           "app_link": "Ingyenes a Google Playen: „Soraya Astro”",
           "hinweis": "Ez a horoszkóp a születési képleted és a bolygók {jahr}-es járása alapján készült. Önismereti és szórakoztató célt szolgál, nem helyettesít orvosi, jogi vagy pénzügyi tanácsot.",
           "haus": "ház", "portrait": "A horoszkópod röviden", "qr": "Olvasd be, és kezdd el ingyen", "radix_titel": "A születési horoszkópod", "radix_unter": "Személyes mélyelemzés", "planeten": "A bolygóid",
           "spalte_pl": ["Bolygó", "Jegy", "Ház"],
           "radix_hinweis": "Ez az elemzés a születési képleted alapján készült. Önismereti és szórakoztató célt szolgál, nem helyettesít orvosi, jogi vagy pénzügyi tanácsot.",
           "fuss": "Soraya · {was}"},
    "it": {"monate": ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto", "Settembre",
                      "Ottobre", "Novembre", "Dicembre"],
           "jahr_titel": "Oroscopo annuale personale", "fuer": "per {name}", "geboren": "Nata/o", "sonne": "Sole",
           "mond": "Luna", "aszendent": "Ascendente", "kurz": "Il tuo anno in breve", "sternstunden": "I tuoi momenti magici",
           "langsam": "Quando rallentare", "blick": "L'anno in un colpo d'occhio", "monatweise": "Mese per mese",
           "spalte": ["Mese", "Parola del mese", "Amore", "Lavoro", "Energia"], "legende": "●●● = periodo particolarmente favorevole",
           "himmel": "Nel cielo", "liebe": "Amore e famiglia", "arbeit": "Lavoro e denaro", "tipp": "Per te", "tag": "Giorno chiave",
           "weg": "Per il tuo cammino", "app": "Ogni giorno: Soraya",
           "app_text": "Nell'app Soraya ricevi ogni giorno il tuo oroscopo personale, calcolato dal tuo tema natale – e puoi fare domande alle stelle in qualsiasi momento.",
           "app_link": "Gratis su Google Play: «Soraya Astro»",
           "hinweis": "Questo oroscopo è stato calcolato dal tuo tema natale e dal movimento dei pianeti nel {jahr}. Serve alla conoscenza di sé e all'intrattenimento e non sostituisce consigli medici, legali o finanziari.",
           "haus": "Casa", "portrait": "Il tuo tema in breve", "qr": "Inquadra e inizia gratis", "radix_titel": "Il tuo tema natale", "radix_unter": "Analisi personale approfondita", "planeten": "I tuoi pianeti",
           "spalte_pl": ["Pianeta", "Segno", "Casa"],
           "radix_hinweis": "Questa analisi è stata calcolata dal tuo tema natale. Serve alla conoscenza di sé e all'intrattenimento e non sostituisce consigli medici, legali o finanziari.",
           "fuss": "Soraya · {was}"},
}

_MONAT_KLEIN = {"hu": ["január", "február", "március", "április", "május", "június", "július", "augusztus", "szeptember",
                       "október", "november", "december"]}


def _lang(lang: str) -> str:
    return lang if lang in T else "de"


def datum_text(iso: str, lang: str) -> str:
    try:
        d = date.fromisoformat(str(iso)[:10])
    except ValueError:
        return str(iso or "")
    m = T[_lang(lang)]["monate"][d.month - 1]
    if lang == "hu":
        return f"{d.year}. {_MONAT_KLEIN['hu'][d.month - 1]} {d.day}."
    if lang == "en":
        return f"{d.day} {m} {d.year}"
    if lang == "it":
        return f"{d.day} {m.lower()} {d.year}"
    return f"{d.day}. {m} {d.year}"


e = html.escape

ICON = {
    "herz": '<svg class="ic" viewBox="0 0 24 24"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" '
            'fill="none" stroke="#e3c27e" stroke-width="1.8" stroke-linejoin="round"/></svg>',
    "raute": '<svg class="ic" viewBox="0 0 24 24"><path d="M12 3l7 9-7 9-7-9z" fill="#e3c27e"/></svg>',
    "stern": '<svg class="ic" viewBox="0 0 24 24"><path d="M12 2l2.2 7.8L22 12l-7.8 2.2L12 22l-2.2-7.8L2 12l7.8-2.2z" fill="#e3c27e"/></svg>',
    "mond": '<svg class="ic" viewBox="0 0 24 24"><path d="M15 3a9 9 0 1 0 6 15A7.5 7.5 0 0 1 15 3z" fill="#e3c27e"/></svg>',
}
APP_LINK = "https://www.sorayaluxuryastroguide.com/?q=pdf"
MUENZE_NR = {1: "eins", 2: "zwei", 3: "drei"}


def _bild(pfad: str, klasse: str) -> str:
    """Blender-Bild aus druck/ (Gold-Muenzen, 3D-Medaillons); fehlt die Datei, leer."""
    voll = os.path.join(ORDNER, pfad)
    return f'<img class="{klasse}" src="file://{voll}" alt="">' if os.path.exists(voll) else ""


def _muenze(name, klasse: str = "mz") -> str:
    return _bild(f"muenzen/{name}.png", klasse) if name else ""


def _medaillon(zeichen) -> str:
    """3D-Medaillon des Sternzeichens (wie in der App), sonst das Gold-Symbol."""
    return (_bild(f"zeichen/{str(zeichen).lower()}.png", "med") if zeichen else "") or \
        f'<span class="gl">{GLYPHE.get(zeichen, "")}\ufe0e</span>'


def qr_svg(link: str = APP_LINK) -> str:
    """QR-Code zur App (dunkel auf hell, damit jede Kamera ihn liest)."""
    import base64
    import io
    import segno
    puffer = io.BytesIO()
    segno.make(link, error="m").save(puffer, kind="svg", scale=4, border=2, dark="#1a0f3a", light="#ffffff")
    return "data:image/svg+xml;base64," + base64.b64encode(puffer.getvalue()).decode()


def _app_kasten(t: dict, stil: str = "") -> str:
    return (f'<div class="kasten gold app"{stil}><img class="qr" src="{qr_svg()}" alt=""><h4>{e(t["app"])}</h4>'
            f'<p>{e(t["app_text"])}</p><p class="link">{e(t["qr"])} · {e(t["app_link"])}</p></div>')


def _css() -> str:
    f = ORDNER
    return f"""
@font-face{{font-family:Cinzel;src:url(file://{f}/Cinzel-SemiBold.ttf)}}
@font-face{{font-family:Corm;src:url(file://{f}/CormorantGaramond-SemiBold.ttf)}}
@font-face{{font-family:Inter;src:url(file://{f}/Inter-Regular.ttf);font-weight:400}}
@font-face{{font-family:Inter;src:url(file://{f}/Inter-Medium.ttf);font-weight:500}}
@font-face{{font-family:Inter;src:url(file://{f}/Inter-SemiBold.ttf);font-weight:600}}
@font-face{{font-family:Zeichen;src:url(file://{f}/NotoSansSymbols-Zodiac.ttf)}}
@page{{size:A4;margin:22mm 20mm 24mm;background:#120a2a;
  @bottom-left{{content:string(fuss);font-family:Cinzel;font-size:6.6pt;letter-spacing:.2em;color:#9d91b5;text-transform:uppercase}}
  @bottom-right{{content:counter(page);font-family:Cinzel;font-size:7pt;color:#9d91b5}}}}
@page titel{{margin:0;@bottom-left{{content:none}}@bottom-right{{content:none}}}}
*{{box-sizing:border-box}}
html{{string-set:fuss attr(data-fuss)}}
body{{margin:0;font-family:Inter;color:#f4f0fa;font-size:10.4pt;line-height:1.6}}
.ic{{width:3.2mm;height:3.2mm;vertical-align:-.5mm;margin-right:1.2mm}}
.qr{{width:30mm;height:30mm;display:block;margin:0 auto 3mm;border-radius:2mm}}
.bezug{{color:#f6e3b4;font-style:italic;margin:0 0 2.6mm;padding-left:4mm}}
.portrait p{{font-size:11pt}}
.pkarten{{display:flex;justify-content:space-between;margin:2mm 0 7mm}}
.pkarten div{{width:31mm;padding:3.5mm 0;text-align:center;border:.6pt solid rgba(227,194,126,.33);border-radius:3pt;background:rgba(255,255,255,.04)}}
.pkarten b{{display:block;font-family:Cinzel;font-size:6.6pt;letter-spacing:.18em;color:#d2c8e2;font-weight:400;text-transform:uppercase}}
.pkarten .z{{display:block;font-family:Corm;font-size:13pt;color:#fff}}
.pkarten .h{{display:block;font-size:7.6pt;color:#e3c27e}}
.tabelle{{break-inside:avoid;margin-top:6mm}}
.ket{{display:flex;justify-content:space-between}}
.ket .kasten{{width:83mm}}
.ket .zeile{{font-size:8.6pt}}
.tabelle h2{{font-size:21pt;margin-bottom:3mm}}
.rahmen{{position:fixed;top:-13mm;bottom:-15mm;left:-11mm;right:-11mm;border:.6pt solid rgba(227,194,126,.33);border-radius:3pt}}
.verlauf{{position:fixed;top:-22mm;left:-20mm;width:210mm;height:150mm;
  background:radial-gradient(circle at 50% 0%,rgba(72,40,140,.5),rgba(18,10,42,0) 72%)}}
h1,h2,h3,h4{{font-family:Corm;font-weight:600;color:#fff;margin:0}}
.kicker{{font-family:Cinzel;letter-spacing:.26em;font-size:7.6pt;color:#e3c27e;text-transform:uppercase;margin:0 0 2.5mm}}
h2{{font-size:25pt;line-height:1.12;margin-bottom:5mm}}
p{{margin:0 0 2.6mm}}
.lead{{font-size:11.6pt;margin-bottom:7mm}}
.neu{{break-before:page}}
.titel{{page:titel;height:297mm;padding:30mm 20mm 0;text-align:center;position:relative;
  background:radial-gradient(circle at 50% 22%,#3a2170 0%,#1d1040 40%,#0b0619 85%)}}
.titel .rand{{position:absolute;top:9mm;bottom:9mm;left:9mm;right:9mm;border:.6pt solid rgba(227,194,126,.35);border-radius:3pt}}
.titel img.portal{{width:46mm}}
.drei img.med{{display:block;width:17mm;height:17mm;margin:0 auto 1.6mm}}
img.tn-m{{display:block;width:12mm;height:12mm;margin:-1mm 0 1mm -1mm}}
img.mz{{width:8.5mm;height:8.5mm;vertical-align:middle;margin:-1.5mm 2mm -1mm -1mm}}
.marke{{font-family:Cinzel;letter-spacing:.5em;color:#e3c27e;font-size:13pt;margin:3mm 0 13mm;padding-left:.5em}}
.ueber{{font-family:Cinzel;letter-spacing:.3em;font-size:8.6pt;color:#b6aacb;text-transform:uppercase;margin:0}}
.jahr{{font-family:Corm;font-size:108pt;line-height:1.05;color:#e8c98a;margin:3mm 0 5mm}}
.motto{{font-family:Corm;font-size:21pt;color:#fff;margin:0 auto 13mm;line-height:1.25;width:150mm}}
.name{{font-family:Corm;font-size:17pt;color:#e3c27e;margin:0}}
.geb{{color:#b6aacb;font-size:9.2pt}}
.drei{{margin:11mm auto 0;width:150mm;display:flex;justify-content:space-between}}
.drei div{{width:46mm;padding:4.5mm 0;border:.6pt solid rgba(227,194,126,.33);border-radius:3pt;background:rgba(255,255,255,.04)}}
.gl{{font-family:Zeichen;font-size:21pt;color:#e3c27e;line-height:1.2;display:block}}
.drei b{{display:block;font-family:Cinzel;font-size:7pt;letter-spacing:.22em;color:#b6aacb;font-weight:400;text-transform:uppercase}}
.drei span.z{{display:block;font-family:Corm;font-size:15pt;color:#fff}}
.themen{{display:flex;justify-content:space-between;margin-bottom:7mm}}
.themen div{{width:54mm;background:rgba(255,255,255,.045);border:.6pt solid rgba(227,194,126,.3);border-radius:3pt;padding:4.5mm 4mm}}
.tn{{font-family:Corm;font-size:22pt;color:#e3c27e;line-height:1}}
.themen h4{{font-size:13.5pt;margin:1mm 0 2mm}}
.themen p{{font-size:8.9pt;margin:0}}
.kasten{{border:.6pt solid rgba(227,194,126,.3);border-radius:3pt;padding:4.5mm 5mm;background:rgba(255,255,255,.04);margin-bottom:5mm;break-inside:avoid}}
.kasten.gold{{border-color:rgba(227,194,126,.6);background:rgba(227,194,126,.07)}}
.kasten h4{{font-size:14.5pt;color:#e3c27e;margin-bottom:3mm}}
.zeile{{padding-left:3.5mm;border-left:1.2pt solid rgba(227,194,126,.35);margin-bottom:2.2mm;font-size:9.2pt}}
.zeile b{{display:block;color:#fff;font-weight:600}}
.klein{{font-size:8.6pt;color:#d2c8e2}}
table.tab{{width:100%;border-collapse:collapse}}
.tab th{{font-family:Cinzel;font-weight:400;font-size:7pt;letter-spacing:.18em;color:#e3c27e;text-transform:uppercase;text-align:left;padding:0 2mm 2.6mm;border-bottom:.6pt solid rgba(227,194,126,.35)}}
.tab td{{padding:1.4mm 2mm;border-bottom:.5pt solid rgba(255,255,255,.08)}}
.tab .mn{{font-family:Corm;font-size:12pt;color:#fff}}
.tab .mk{{color:#d9cfe8}}
.p{{display:inline-block;width:2.5mm;height:2.5mm;border-radius:50%;border:.7pt solid rgba(255,255,255,.35);margin-right:1.5mm}}
.p.an{{background:#e8c98a;border-color:#e8c98a}}
.ho{{break-inside:avoid;margin-bottom:8mm}}
.hk{{display:flex;align-items:flex-end;margin-bottom:3mm}}
.nr{{font-family:Corm;font-size:32pt;line-height:.9;color:#e8c98a;width:16mm}}
.ho h3{{font-size:22pt;line-height:1}}
.kw{{font-family:Cinzel;letter-spacing:.22em;font-size:7.6pt;color:#e3c27e;text-transform:uppercase;margin:1mm 0 0}}
.eg{{background:rgba(255,255,255,.05);border-left:1.6pt solid #e3c27e;padding:2.8mm 4mm;margin-bottom:3mm;font-size:9.7pt}}
.lab{{display:block;font-family:Cinzel;font-size:6.9pt;letter-spacing:.2em;color:#e3c27e;text-transform:uppercase;margin-bottom:.6mm}}
.sor{{display:flex;padding:2.2mm 0;border-bottom:.5pt solid rgba(255,255,255,.08)}}
.sor .lab{{width:36mm;flex:none;padding-top:.7mm}}
.sor p{{margin:0}}
.sor.tipp p{{color:#fff3d6}}
.nap{{font-size:8.8pt;color:#d2c8e2;margin-top:2.4mm}}
.nap b{{color:#e3c27e;font-weight:500}}
.schluss{{text-align:center;padding-top:22mm;break-before:page}}
.schluss img.portal{{width:30mm;margin-bottom:6mm}}
.app{{width:125mm;margin:6mm auto 10mm;text-align:center}}
.app .link{{font-size:9pt;color:#e3c27e;margin-top:3mm}}
.hinweis{{width:130mm;margin:16mm auto 0;font-size:8.2pt;color:#c4b9d6}}
.lesen h3{{font-size:19pt;color:#e3c27e;margin:7mm 0 3mm;break-after:avoid}}
.lesen p{{text-align:left}}
"""


def _titel(lang: str, oben: str, gross: str, motto: str, kopf: dict) -> str:
    t = T[lang]
    drei = []
    for key, label in (("sonne", t["sonne"]), ("mond", t["mond"]), ("aszendent", t["aszendent"])):
        z = kopf.get(key)
        if z:
            drei.append(f'<div>{_medaillon(z)}<b>{e(label)}</b>'
                        f'<span class="z">{e(namen.zeichen(z, lang))}</span></div>')
    geb = [datum_text(kopf.get("geburtsdatum"), lang)]
    if kopf.get("geburtszeit"):
        geb[0] += f", {kopf['geburtszeit']}"
    if kopf.get("geburtsort"):
        geb.append(kopf["geburtsort"].split(",")[0])
    name = kopf.get("name") or ""
    return f'''<section class="titel"><div class="rand"></div>
 <img class="portal" src="file://{ORDNER}/portal.png"><p class="marke">SORAYA</p>
 <p class="ueber">{e(oben)}</p><p class="jahr">{e(gross)}</p><p class="motto">{e(motto)}</p>
 {f'<p class="name">{e(t["fuer"].format(name=name))}</p>' if name else ''}
 <p class="geb">{e(t["geboren"])}: {e(" · ".join(geb))}</p>
 <div class="drei">{"".join(drei)}</div></section>'''


def _haus_text(n, lang: str) -> str:
    if not n:
        return ""
    return f"{n}. {T[lang]['haus']}" if lang in ("hu", "de") else f"{T[lang]['haus']} {n}"


def _planeten_karten(kopf: dict, lang: str) -> str:
    t = T[lang]
    karten = []
    for p in kopf.get("planeten") or []:
        karten.append(f'<div><span class="gl">{GLYPHE.get(p.get("sign"), "")}\ufe0e</span><b>{e(namen.planet(p["name"], lang))}</b>'
                      f'<span class="z">{e(namen.zeichen(p.get("sign"), lang))}</span>'
                      f'<span class="h">{e(_haus_text(p.get("house"), lang))}</span></div>')
    if kopf.get("aszendent"):
        karten.insert(2, f'<div><span class="gl">{GLYPHE.get(kopf["aszendent"], "")}\ufe0e</span><b>{e(t["aszendent"])}</b>'
                         f'<span class="z">{e(namen.zeichen(kopf["aszendent"], lang))}</span><span class="h">&nbsp;</span></div>')
    return f'<div class="pkarten">{"".join(karten)}</div>' if karten else ""


def _punkte(n) -> str:
    try:
        n = int(n)
    except (TypeError, ValueError):
        n = 2
    return "".join(f'<span class="p{" an" if k < n else ""}"></span>' for k in range(3))


def jahr_html(daten: dict) -> str:
    lang = _lang(daten.get("lang"))
    t, d, jahr, kopf = T[lang], daten["inhalt"], daten["jahr"], daten.get("kopf") or {}
    teile = ['<div class="verlauf"></div><div class="rahmen"></div>',
             _titel(lang, t["jahr_titel"], str(jahr), d.get("titel") or "", kopf)]
    themen = "".join(f'<div>{_muenze(MUENZE_NR.get(i), "tn-m") or f"<span class=tn>{i}</span>"}<h4>{e(x.get("titel", ""))}</h4><p>{e(x.get("text", ""))}</p></div>'
                     for i, x in enumerate(d.get("themen") or [], 1))
    stern = "".join(f'<div class="zeile"><b>{e(x.get("wann", ""))}</b>{e(x.get("text", ""))}</div>' for x in d.get("sternstunden") or [])
    langsam = "".join(f'<div class="zeile"><b>{e(x.get("wann", ""))}</b>{e(x.get("text", ""))}</div>' for x in d.get("langsam") or [])
    por = d.get("portrait") or {}
    if por.get("text"):
        absaetze = "".join("<p>" + e(x.strip()) + "</p>" for x in re.split(r"\n\s*\n", por["text"]) if x.strip())
        teile.append(f'''<section class="portrait"><p class="kicker">{e(t["portrait"])}</p><h2>{e(por.get("titel") or "")}</h2>
 {_planeten_karten(kopf, lang)}{absaetze}</section>''')
    teile.append(f'''<section class="{"neu" if por.get("text") else ""}"><p class="kicker">{e(t["kurz"])}</p><h2>{e(d.get("titel") or "")}</h2>
 <p class="lead">{e(d.get("einleitung") or "")}</p><div class="themen">{themen}</div>
 <div class="kasten gold"><h4>{_muenze("jupiter") or ICON["stern"]}{e(t["sternstunden"])}</h4>{stern}</div>
</section>''')
    lang_kasten = (f'<div class="kasten"><h4>{_muenze("saturn") or ICON["mond"]}{e(t["langsam"])}</h4>{langsam}'
                   + (f'<p class="klein">{e(d.get("langsam_hinweis"))}</p>' if d.get("langsam_hinweis") else "") + "</div>")
    monate = d.get("monate") or []
    zeilen = "".join(f'<tr><td class="mn">{e(t["monate"][i])}</td><td class="mk">{e(m.get("wort", ""))}</td>'
                     f'<td>{_punkte((m.get("werte") or {}).get("liebe"))}</td><td>{_punkte((m.get("werte") or {}).get("arbeit"))}</td>'
                     f'<td>{_punkte((m.get("werte") or {}).get("energie"))}</td></tr>' for i, m in enumerate(monate[:12]))
    sp = t["spalte"]
    teile.append(f'''<section class="neu">{lang_kasten}</section><section class="tabelle"><p class="kicker">{e(t["blick"])}</p><h2>{e(t["monatweise"])}</h2>
 <table class="tab"><thead><tr>{"".join(f"<th>{e(x)}</th>" for x in sp)}</tr></thead><tbody>{zeilen}</tbody></table>
 <p class="klein" style="text-align:center;margin-top:4mm">{_punkte(3)} {e(t["legende"].replace("●●●", "").strip())}</p></section>''')
    for i, m in enumerate(monate[:12]):
        neu = ' neu' if i == 0 else ''
        teile.append(f'''<section class="ho{neu}"><div class="hk"><span class="nr">{i + 1:02d}</span><div><h3>{e(t["monate"][i])}</h3>
 <p class="kw">{e(m.get("wort", ""))}</p></div></div>
 <div class="eg"><span class="lab">{e(t["himmel"])}</span>{e(m.get("himmel", ""))}</div>
 {f'<p class="bezug">{e(m.get("bezug"))}</p>' if m.get("bezug") else ''}
 <div class="sor"><span class="lab">{ICON["herz"]}{e(t["liebe"])}</span><p>{e(m.get("liebe", ""))}</p></div>
 <div class="sor"><span class="lab">{ICON["raute"]}{e(t["arbeit"])}</span><p>{e(m.get("arbeit", ""))}</p></div>
 <div class="sor tipp"><span class="lab">{ICON["stern"]}{e(t["tipp"])}</span><p>{e(m.get("tipp", ""))}</p></div>
 <p class="nap">{e(t["tag"])}: <b>{e(m.get("tag", ""))}</b></p></section>''')
    teile.append(f'''<section class="schluss"><img class="portal" src="file://{ORDNER}/portal.png"><p class="kicker">{e(t["weg"])}</p>
 <h2>{e(d.get("schluss_titel") or "")}</h2><p class="lead">{e(d.get("schluss") or "")}</p>
 {_app_kasten(t)}
 <p class="hinweis">{e(t["hinweis"].format(jahr=jahr))}</p></section>''')
    fuss = t["fuss"].format(was=f'{t["jahr_titel"]} {jahr}')
    return (f'<!doctype html><html lang="{lang}" data-fuss="{e(fuss)}"><head><meta charset="utf-8"><style>{_css()}</style>'
            f'</head><body>{"".join(teile)}</body></html>')


def _absaetze(text: str) -> str:
    """Analyse-Text (## Ueberschriften, Absaetze) -> HTML."""
    out = []
    for block in re.split(r"\n\s*\n", (text or "").strip()):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            kopf, _, rest = block.partition("\n")
            out.append(f"<h3>{e(kopf.lstrip('#').strip())}</h3>")
            if rest.strip():
                out.append(f"<p>{e(re.sub(r'[*_`]', '', rest.strip()))}</p>")
        else:
            out.append(f"<p>{e(re.sub(r'[*_`]', '', block))}</p>")
    return "".join(out)


def radix_html(kopf: dict, reading: str, planeten: list[dict], lang: str) -> str:
    lang = _lang(lang)
    t = T[lang]
    sp = t["spalte_pl"]
    zeilen = "".join(f'<tr><td class="mn">{e(namen.planet(p["name"], lang))}</td>'
                     f'<td><span class="gl" style="display:inline;font-size:11pt">{GLYPHE.get(p.get("sign"), "")}︎</span> '
                     f'{e(namen.zeichen(p.get("sign"), lang))}</td><td class="mk">{p.get("house") or "–"}</td></tr>'
                     for p in planeten)
    fuss = t["fuss"].format(was=t["radix_titel"])
    teile = ['<div class="verlauf"></div><div class="rahmen"></div>',
             _titel(lang, t["radix_unter"], "✦", t["radix_titel"], kopf),
             f'<section class="lesen">{_absaetze(reading)}</section>',
             f'''<section class="neu"><p class="kicker">{e(t["radix_titel"])}</p><h2>{e(t["planeten"])}</h2>
 <table class="tab"><thead><tr>{"".join(f"<th>{e(x)}</th>" for x in sp)}</tr></thead><tbody>{zeilen}</tbody></table>
 {_app_kasten(t, ' style="margin-top:12mm"')}
 <p class="hinweis" style="margin-top:10mm;text-align:center">{e(t["radix_hinweis"])}</p></section>''']
    return (f'<!doctype html><html lang="{lang}" data-fuss="{e(fuss)}"><head><meta charset="utf-8"><style>{_css()}</style>'
            f'</head><body>{"".join(teile)}</body></html>')


def als_pdf(html_text: str) -> bytes:
    from weasyprint import HTML
    return HTML(string=html_text, base_url=ORDNER).write_pdf()
