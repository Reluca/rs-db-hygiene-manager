"""Zeitpläne der Analyse und der Attribut-Analyse aus den App-Optionen."""
import re

UHRZEIT = "23:55"   # Vorgabe: kurz vor Mitternacht, damit der Tagesstand dem Stand um 24:00 nahe kommt
TAGE = ("mo", "di", "mi", "do", "fr", "sa", "so")   # Reihenfolge wie time.struct_time.tm_wday


def uhrzeit(optionen, schluessel="analyse_uhrzeit", vorgabe=UHRZEIT):
    wert = str(optionen.get(schluessel) or "")
    return wert if re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", wert) else vorgabe


def _tag_passt(optionen, schluessel, wochentag):
    """Ohne Auswahl gilt jeder Tag; wochentag None = nicht prüfen."""
    wahl = [t for t in optionen.get(schluessel) or [] if t in TAGE]
    return wochentag is None or not wahl or TAGE[wochentag] in wahl


def eigener_plan(optionen):
    """Hat die Attribut-Analyse eigene Wochentage oder eine eigene Uhrzeit? Sonst folgt sie der täglichen Analyse."""
    return bool(optionen.get("attribut_analyse_uhrzeit") or optionen.get("attribut_analyse_tage"))


def auftrag(optionen, hhmm, wochentag=None):
    """Was zur Uhrzeit hhmm am Wochentag (0 = Montag) fällig ist: "beide", "analyse", "attribute" oder None."""
    ana = (optionen.get("analyse_nachts") is not False and hhmm == uhrzeit(optionen)
           and _tag_passt(optionen, "analyse_tage", wochentag))
    if optionen.get("attribut_analyse_nachts") is False:
        attr = False
    elif eigener_plan(optionen):
        attr = (hhmm == uhrzeit(optionen, "attribut_analyse_uhrzeit", uhrzeit(optionen))
                and _tag_passt(optionen, "attribut_analyse_tage", wochentag))
    else:
        attr = ana
    return "beide" if ana and attr else "analyse" if ana else "attribute" if attr else None


def teile(art):
    return {"beide": {"analyse", "attribute"}, None: set()}.get(art, {art})


def zusammen(faellig):
    """Ein Job aus den fälligen Teilen."""
    return "beide" if len(faellig) > 1 else next(iter(faellig), None)
