#!/usr/bin/with-contenv bashio
# Läufe kommen auch aus HA (Automatik)
bashio::log.info "DB Hygiene MariaDB Edition startet (Analyse, Probelauf; Löschlauf manuell oder aus HA (Automatik), jeweils nur mit Hauptschalter)"
exec python3 /app/main.py
