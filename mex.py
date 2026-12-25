#!/usr/bin/python3

###################################################################################################
#################################             V3.0               ##################################
#################################  MEX-Daten per MQTT versenden  ##################################
#################################   (C) 2026 Daniel Luginbühl    ##################################
###################################################################################################

####################################### WICHTIGE INFOS ############################################
################     Im Smarthome System ist ein MQTT Broker zu installieren      #################
################ ---------------------------------------------------------------- #################
################          Falls Raspberry: Alles als User PI ausführen!           #################
################ ---------------------------------------------------------------- #################
################ mex.py Script auf Rechte 754 setzen mit:                         #################
################ chmod 754 mex.py                                                 #################
################ Dieses Script per Cronjob alle 2 bis 4 Stunden ausführen:        #################
################ crontab -e                                                       #################
################ 0 */3 * * * /home/pi/mex.py          # Pfad ggf anpassen!        #################
################ ---------------------------------------------------------------- #################
################ Vorgängig zu installieren (auf Host, wo dieses Script läuft):    #################
################    pip3 install requests                                         #################
################    pip3 install paho-mqtt                                        #################
################    pip3 install typing-extensions                                #################
###################################################################################################

""" Deine Eintragungen ab hier:"""

###################################################################################################
################################### Hier Einträge anpassen! #######################################

USERNAME = "uuuuu@gmail.com"    # Deine Email Adresse bei HeizOel24
PASSWORD = "ppppppppp"          # Dein Passwort bei HeizOel24
MEX_ID = 1                      # Falls mehrere MEX Geräte, hier ID eintragen (2, 3, 4, ...)

BROKER_ADDRESS = "192.168.1.50" # MQTT Broker IP (da wo der MQTT Broker läuft)
MQTT_USER = "xxxxxx"            # MQTT User      (im MQTT Broker definiert)
MQTT_PASS = "yyyyyy"            # MQTT Passwort  (im MQTT Broker definiert)
MQTT_PORT = 1883                # MQTT Port      (default: 1883)

#----------------------------- Kann normalerweise belassen werden: -------------------------------#

REFERENCE_MONTH = 6             # Stichmonat (Monatsende) für Jahresverbrauchs Berechnung (1-12)
                                # 0 deaktiviert die Übertragung der Jahresverbrauchs Daten

MQTT_ACTIVE = True              # Auf False, wenn nichts MQTT published werden soll

LESS_DATA = True                # Weniger Zukunftsdaten abrufen (nur alle 14 Tage)
CREATE_JSON = True              # True erstellt:
                                #   CalculatedRemaining.json
                                #   OilUsage.json
                                #   Items.json

JSON_PATH = ""                  # Pfad für die Json Datei. Standardpfad ist bei Script.
                                # sonst zBsp.: JSON_PATH = "/home/pi/"

DELAY = False                   # Auf True setzen, wenn der MQTT Broker nur die 1. Zeile empfängt
DEBUG = False                   # True = Debug Infos auf die Konsole.
                                # Unbedingt nach debuggen zurück setzen!!
                                # Be sure to reset after debugging!!

###################################################################################################
###################################################################################################
#--------------------------------- Ab hier nichts mehr verändern! --------------------------------#

import os
import time
from datetime import datetime
import json
import random
import requests
import paho.mqtt.client as mqtt
from pathlib import Path

if CREATE_JSON:
    # Speicherort des aktuellen Skripts ermitteln
    script_dir = Path(__file__).resolve().parent

    # Falls JSON_PATH leer ist, nutze "Skript-Ordner + data/"
    if not JSON_PATH or JSON_PATH.strip() == "":
        target_dir = script_dir / "data"
    else:
        target_dir = Path(JSON_PATH)

    if DEBUG:
        print(f"Gewählter Zielpfad: {target_dir}")

    # Prüfen, ob der Pfad existiert. Falls nicht, versuchen zu erstellen.
    if not target_dir.exists():
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            if DEBUG:
                print(f"Verzeichnis erfolgreich erstellt: {target_dir}")
            
        except PermissionError:
            print(f"Fehler: Keine Berechtigung (Permission Denied), um das Verzeichnis '{target_dir}' zu erstellen.")
            CREATE_JSON = False
            if DEBUG:
                exit(1)
            
        except FileNotFoundError:
            print(f"Fehler: Ein Teil des Pfades '{target_dir}' ist ungültig oder nicht erreichbar.")
            CREATE_JSON = False
            if DEBUG:
                exit(1)
            
        except Exception as e:
            print(f"Fehler: Verzeichnis '{target_dir}' konnte nicht erstellt werden. Grund: {e}")
            CREATE_JSON = False
            if DEBUG:
                exit(1)
    else:
        if DEBUG:
            print(f"Verzeichnis existiert bereits: {target_dir}")

    if CREATE_JSON:
        JSON_PATH = os.path.join(str(target_dir), "")

# Zufällige Zeitverzögerung 0 bis 3540 Sekunden (0-59min). Wichtig, damit der Heizoel24 Server
# nicht immer zur gleichen Zeit bombardiert wird!!
verzoegerung = random.randint(0,3540)
if DEBUG:
    verzoegerung = random.randint(0,5)
print("Datenabfrage startet in", verzoegerung, "Sekunden")
time.sleep(verzoegerung)

def print_all_keys(d, prefix=""):
    """Alle Zeichen ausgeben"""
    if isinstance(d, dict):
        for k, v in d.items():
            print_all_keys(v, prefix + k + "/")
    elif isinstance(d, list):
        for i, item in enumerate(d):
            print_all_keys(item, prefix + str(i) + "/")
    else:
        print(f"{prefix}: {d}")

def send_mqtt(client, topic, wert):
    """Send MQTT"""
    client.publish("MEX/" + str(MEX_ID) + "/" + topic, wert, 0, True)

API_HOSTS = (
    "https://www.heizoel24.de",
    "https://www.heizoel24.at",
    "https://www.heizoel24.ch",
)


def api_get(path, auth_token, auth_cookie="", retry_empty=False):
    """API-Aufruf mit den beobachteten Länder-Domains und Bearer-Token"""
    last_error = "unbekannt"
    empty_response = None
    for index, host in enumerate(API_HOSTS):
        headers = {"Accept": "application/json"}
        if auth_token:
            headers["Authorization"] = "Bearer " + auth_token
        if auth_cookie and host == "https://www.heizoel24.de":
            headers["Cookie"] = auth_cookie
        try:
            reply = requests.get(host + path, headers=headers, timeout=5)
            if reply.status_code == 200:
                if retry_empty and index < len(API_HOSTS) - 1:
                    try:
                        if isinstance(reply.json(), list) and not reply.json():
                            empty_response = reply
                            continue
                    except ValueError:
                        pass
                return reply
            last_error = "Status " + str(reply.status_code)
        except requests.RequestException as error:
            last_error = str(error)
        if DEBUG:
            print(host, path, last_error)
    if empty_response is not None:
        return empty_response
    if DEBUG:
        print("API-Aufruf auf .de, .at und .ch fehlgeschlagen:", last_error)
    return "error"


def login():
    """Website-Login für Session-Cookie und Bearer-Token"""
    if DEBUG:
        print("Login in...")
    headers = {"Content-Type": "application/json"}
    auth_cookie = ""
    session_id = None
    legacy_login_ok = False

    # Beibehalten für den bereits verwendeten MEX-Dashboard-Aufruf.
    try:
        reply = requests.post(
            "https://www.heizoel24.de/api/account/anmelden",
            json={"Login": {"UserName": USERNAME, "Password": PASSWORD}},
            headers=headers,
            timeout=5,
        )
        if reply.status_code == 200 and reply.json().get("Success"):
            auth_cookie = "; ".join(
                name + "=" + value for name, value in reply.cookies.items()
            )
            session_id = reply.json().get("SessionId")
            legacy_login_ok = True
        elif DEBUG:
            print("Legacy-Login lieferte keine Session.")
    except requests.RequestException as error:
        if DEBUG:
            print("Legacy-Login fehlgeschlagen:", error)

    auth_token = ""
    for host in API_HOSTS:
        try:
            reply = requests.post(
                host + "/api/account/jwt/anmelden",
                json={"UserName": USERNAME, "Password": PASSWORD},
                headers=headers,
                timeout=5,
            )
            if reply.status_code == 200:
                reply_json = reply.json()
                if reply_json.get("success") and reply_json.get("token"):
                    auth_token = reply_json["token"]
                    break
            if DEBUG:
                print("Web-Token nicht von", host, "erhalten.")
        except requests.RequestException as error:
            if DEBUG:
                print("Web-Token von", host, "fehlgeschlagen:", error)

    if legacy_login_ok or auth_token:
        if DEBUG:
            print("Login OK")
        return True, session_id, auth_token, auth_cookie
    if DEBUG:
        print("Login fehlgeschlagen. Keine gültige Session oder kein Bearer-Token erhalten.")
    return False, None, "", ""


def mex():
    """MEX-Daten holen"""
    login_status, session_id, auth_token, auth_cookie = login()
    if not login_status:
        return "error", "", ""
    if DEBUG:
        print("Refresh sensor data cache...")
    reply = api_get("/api/customer/mex/dashboard/get", auth_token, auth_cookie)
    if reply == "error":
        return "error", auth_token, auth_cookie
    if DEBUG:
        print("MEX Dashboard-Daten wurden empfangen")
    return reply, auth_token, auth_cookie


def future_oil_levels(sensor_id, auth_token, auth_cookie):
    """Berechnete zukünftige Oelstände holen"""
    if DEBUG:
        print("Hole zukünftige Oelstände...")
    path = "/api/customer/dashboard/tank/remaining-curve?sensorId=" + str(sensor_id)
    reply = api_get(path, auth_token, auth_cookie)
    if reply != "error" and DEBUG:
        print("Berechnete zukünftige Oelstände wurden empfangen")
    return reply


def oil_usage_data(sensor_id, auth_token, auth_cookie):
    """Verbrauchsdaten holen"""
    if DEBUG:
        print("GetOilUsage")
    path = "/api/customer/dashboard/tank/oil-usage?sensorId=" + str(sensor_id)
    return api_get(path, auth_token, auth_cookie, retry_empty=True)

def calc_annual_for(entries, year, reference_month):
    """Stichtag bestimmen (1. des Folgemonats)"""
    end_month = reference_month + 1
    end_year = year

    if end_month == 13:
        end_month = 1
        end_year = year + 1

    # 2. Start- und Enddatum setzen
    end_date = datetime(end_year, end_month, 1)
    start_date = datetime(end_year - 1, end_month, 1)

    # 3. Werte im Zeitraum sammeln
    window = [e for e in entries if start_date <= e["date"] < end_date]

    # 4. Summe bilden
    return sum(e["value"] for e in window)

def main():
    """Hauptroutine"""
    items = [
        "SensorId",                 "IsMain",                           "CurrentVolumePercentage",
        "CurrentVolume",            "NotifyAtLowLevel",                 "NotifyAtAlmostEmptyLevel",
        "NotificationsEnabled",     "Usage",                            "RemainsUntil",
        "MaxVolume",                "ZipCode",                          "MexName",
        "LastMeasurementTimeStamp", "LastMeasurementWithDifferentValue","BatteryPercentage",
        "Battery",                  "LitresPerCentimeter",        "LastMeasurementWasSuccessfully",
        "SensorTypeId",             "HasMeasurements",                  "MeasuredDaysCount",
        "LastMeasurementWasTooHigh","YearlyOilUsage",                   "RemainingDays",
        "LastOrderPrice",           "ResultCode",                       "ResultMessage"
    ]
    pricing_forecast = [
        "LastOrderPrice",          "PriceComparedToYesterdayPercentage","PriceForecastPercentage",
        "HasMultipleMexDevices",   "DashboardViewMode",                 "ShowComparedToYesterday",
        "ShowForecast",            "ResultCode",                        "ResultMessage"
    ]
    remains_until_combined = [
        "MonthAndYear",            "RemainsValue",                      "RemainsUnit"
    ]

    if DEBUG:
        print("------------------------")
    if MQTT_ACTIVE:
        try:
            client = mqtt.Client("mex")
            if DEBUG:
                print("paho-mqtt version < 2.0")
        except ValueError:
            client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, "mex")
            if DEBUG:
                print("paho-mqtt version >= 2.0")

    if DEBUG:
        print("------------------------")

    if MQTT_ACTIVE:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
        try:
            client.connect(BROKER_ADDRESS, port=MQTT_PORT)
        except OSError as error:
            print("Verbindung zum MQTT-Broker fehlgeschlagen")
            print("Connection to MQTT broker failed")
            print(error)
            exit(1)

    daten, auth_token, auth_cookie = mex()
    if daten == "error":
        if DEBUG:
            print("Fehler. Keine Daten empfangen.")
        if MQTT_ACTIVE:
            send_mqtt(client, "Items/DataReceived", False)
            client.disconnect()
        return

    daten = daten.json()

    if DEBUG:
        print()
        print("JSON-Daten:")
        print("===========")
        print()
        #print(daten)
        print_all_keys(daten)
        print()
    for n, pricing_forecast in enumerate(pricing_forecast):
        if DEBUG:
            print(pricing_forecast + ":", daten[pricing_forecast])
        if (daten[pricing_forecast] is False) and (
            pricing_forecast == "PriceComparedToYesterdayPercentage" or
            pricing_forecast == "PriceForecastPercentage"):
            if DEBUG:
                print(pricing_forecast, "übersprungen weil 'False'")
        else:
            if MQTT_ACTIVE:
                send_mqtt(client, "PricingForecast/" + pricing_forecast, daten[pricing_forecast])
        if DELAY:
            time.sleep(0.05)

    items_data = daten.get("Items", [])
    if not isinstance(items_data, list) or not items_data:
        print("HeizOel24 hat keine MEX-Einträge geliefert.")
        if MQTT_ACTIVE:
            send_mqtt(client, "Items/DataReceived", False)
            client.disconnect()
        return
    if len(items_data) > 1 and DEBUG:
        print("Mehrere MEX-Einträge empfangen. Verwende den ersten Eintrag.")
    daten = items_data[0]

    battery = daten.get("Battery", 0)
    try:
        battery = float(battery)
    except (TypeError, ValueError):
        battery = 0.0

    if battery < 2.5:
        lowbat = True
    else:
        lowbat = False

    if DEBUG:
        print("---------------------")
        print("LowBattery:", lowbat)
    for n, items in enumerate(items):
        if DEBUG:
            print(items + ":", daten[items])
        if MQTT_ACTIVE:
            send_mqtt(client, "Items/" + items, daten[items])
        if DELAY:
            time.sleep(0.05)
    if MQTT_ACTIVE:
        send_mqtt(client, "Items/DataReceived", True)
        send_mqtt(client, "Items/LowBattery", lowbat)

    sensor_id = daten["SensorId"]

    daten3 = daten["RemainsUntilCombined"]

    if DEBUG:
        print("---------------------")
        print("RemainsUntilCombined:")
    for n, remains_until_combined in enumerate(remains_until_combined):
        if DEBUG:
            print(remains_until_combined + ":", daten3[remains_until_combined])
        if MQTT_ACTIVE:
            send_mqtt(client, "RemainsUntilCombined/" + remains_until_combined,
                      daten3[remains_until_combined])
        if DELAY:
            time.sleep(0.05)

    zukunfts_reply = future_oil_levels(sensor_id, auth_token, auth_cookie)

    if zukunfts_reply == "error":
        if DEBUG:
            print("Fehler. Keine Daten empfangen.")
        if MQTT_ACTIVE:
            send_mqtt(client, "Items/DataReceived", False)
            client.disconnect()
        return

    zukunfts_daten = zukunfts_reply.json()
    oil_usage_reply = oil_usage_data(sensor_id, auth_token, auth_cookie)
    if oil_usage_reply == "error":
        if DEBUG:
            print("OilUsage konnte nicht geladen werden.")
        oil_usage_raw = []
    else:
        oil_usage_raw = oil_usage_reply.json()
    if DEBUG:
        print("JSON-OilUsage:")
        print("==============")
        print_all_keys(oil_usage_raw)
        print()

    if CREATE_JSON:
        json_object = json.dumps(zukunfts_daten, indent=4)
        with open(JSON_PATH + "CalculatedRemaining.json","w", encoding="utf-8") as datei:
            datei.write(json_object)
        json_object = json.dumps(oil_usage_raw, indent=4)
        with open(JSON_PATH + "OilUsage.json","w", encoding="utf-8") as datei:
            datei.write(json_object)
        json_object = json.dumps(daten, indent=4)
        with open(JSON_PATH + "Items.json","w", encoding="utf-8") as datei:
            datei.write(json_object)

    curve_data = zukunfts_daten.get("ConsumptionCurveResult", {})
    if isinstance(curve_data, list):
        curve_data = {
            entry["DateTime"]: entry["Value"]
            for entry in curve_data
            if isinstance(entry, dict) and isinstance(entry.get("DateTime"), str)
        }
    zukunfts_daten = curve_data if isinstance(curve_data, dict) else {}

    if isinstance(oil_usage_raw, list):
        oil_usage = {
            entry.get("TimeStamp", entry.get("DateTime")): entry["Usage"]
            for entry in oil_usage_raw
            if isinstance(entry, dict)
            and entry.get("IsSeparator") is not True
            and isinstance(entry.get("TimeStamp", entry.get("DateTime")), str)
            and "Usage" in entry
        }
    elif isinstance(oil_usage_raw, dict):
        oil_usage = oil_usage_raw.get("Values", {})
    else:
        oil_usage = {}

    n = 0
    for key in zukunfts_daten:
        ausfuehren = True
        if LESS_DATA:
            ausfuehren = n % 14 == 0
        if ausfuehren:
            if DEBUG:
                print(key.split("T")[0], zukunfts_daten[key], "Ltr. remaining")
            if MQTT_ACTIVE:
                send_mqtt(client, "CalculatedRemaining/Today_plus_" + str(n).zfill(4) +
                          "_Days", str(key).split("T", maxsplit=1)[0] +
                          " = " + str(zukunfts_daten[key]) + " Ltr.")
        n+=1
        if DELAY:
            time.sleep(0.05)

    for key in oil_usage:
        if DEBUG:
            print(key.split("T")[0], oil_usage[key], "Ltr. used")
        if MQTT_ACTIVE:
            send_mqtt(client, "OilUsage/" + str(key).split("T", maxsplit=1)[0],
                      str(oil_usage[key]))
        if DELAY:
            time.sleep(0.05)

    # Jahresverbrauchs Berechnung

    if REFERENCE_MONTH != 0 and oil_usage:
        entries = []
        for date_str, value in oil_usage.items():
            y, m, _ = date_str.split("T")[0].split("-")
            entries.append({
                "date": datetime(int(y), int(m), 1),  # Monatsanfang
                "value": value
            })

        # Sortieren
        entries.sort(key=lambda e: e["date"])

        # Jahre extrahieren
        min_year = min(e["date"].year for e in entries)

        current_year = datetime.now().year

        for year in range(min_year + 1, current_year + 1):
            month_str = f"{REFERENCE_MONTH:02d}"

            value = calc_annual_for(entries, year, REFERENCE_MONTH)

            topic = f"AnnualConsumption/{year}-{month_str}"

            if MQTT_ACTIVE:
                if value is None:
                    if DEBUG:
                        print(f"MQTT: {topic} omitted, because value is null (not enough months)")
                else:
                    send_mqtt(client, topic, str(value))
                    if DEBUG:
                        print(f"MQTT sent: {topic} = {value} Ltr.")

    time.sleep(0.5)

    if MQTT_ACTIVE:
        client.disconnect()

if __name__ == "__main__":
    main()
