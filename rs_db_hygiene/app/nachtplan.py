"""Zeitplan der täglichen Analyse aus den App-Optionen."""
import re

UHRZEIT = "23:55"   # Vorgabe: kurz vor Mitternacht, damit der Tagesstand dem Stand um 24:00 nahe kommt


def uhrzeit(optionen):
    wert = str(optionen.get("analyse_uhrzeit") or "")
    return wert if re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", wert) else UHRZEIT


def auftrag(optionen, hhmm):
    """Welcher Job zur Uhrzeit hhmm fällig ist: "beide", "analyse" (ohne Attribute) oder None."""
    if optionen.get("analyse_nachts") is False or hhmm != uhrzeit(optionen):
        return None
    return "analyse" if optionen.get("attribut_analyse_nachts") is False else "beide"
