# Zendure-meting-app

Webapp om je **Zendure P1-meter** en **Zendure 800 Pro-accu** te monitoren via je lokale netwerk. De app pollt de apparaten zelf (geen cloud nodig), slaat metingen op in SQLite en toont een dashboard met live waarden en grafieken.

## Wat je ziet

- Netspanning per fase (L1/L2/L3) en netfrequentie
- Netvermogen (afname / teruglevering)
- Solar-opbrengst
- Accu-status: SoC (%), laad-/ontlaadvermogen
- Thuisverbruik (solar + net − accu)
- Grafieken van spanning, vermogen en SoC (1u / 6u / 24u / 7d)
- Dagtotalen: import, teruglevering, solar-opbrengst, accu geladen/ontladen (kWh)

## Vereisten

- Python 3.10+ (alleen standaardbibliotheek, geen `pip install` nodig)
- Netwerkverbinding met de apparaten (zelfde LAN)

## Installatie

```bash
git clone https://github.com/ingoit/Zendure-meting-app.git
cd Zendure-meting-app
cp config.example.json config.json
```

Pas in `config.json` de IP-adressen van je apparaten aan:

```json
"devices": {
  "p1":      { "base_url": "http://<ip-van-je-p1-meter>" },
  "battery": { "base_url": "http://<ip-van-je-800-pro>" }
}
```

Vind het IP-adres van een apparaat in je router of in de Zendure-app (apparaatinstellingen → netwerk).

## Starten

```bash
python3 app.py
```

Open daarna in je browser: `http://<ip-van-de-machine>:8080`

Handig om de app op een Raspberry Pi, NAS of oude laptop in de meterkast te draaien, bijvoorbeeld als background service met systemd.

## Cloud-modus (spanning per fase via Zendure cloud)

De lokale API van de Zendure P1 geeft alleen vermogen door — spanning per fase is alleen beschikbaar via de Zendure cloud (daar haalt ook de officièle app het vandaan). Zet daarom voor de P1 de cloud-bron aan:

1. Haal je **Authorization Cloud Key** op in de Zendure-app: Profiel → "Authorization Cloud Key" → Abrufen
2. Zet de token in een omgevingsvariabele (nooit in `config.json` of git), bijv. in de systemd-service:
   ```ini
   Environment=ZENDURE_CLOUD_TOKEN=<jouw-token>
   ```
3. In `config.json`:
   ```json
   "cloud": { "enabled": true, "token_env": "ZENDURE_CLOUD_TOKEN" },
   "devices": {
     "p1": {
       "enabled": true,
       "source": "cloud",
       "sn": "<sn-of-deviceId-van-je-p1>",
       "fields": {
         "v_l1": "properties.voltageL1",
         "v_l2": "properties.voltageL2",
         "v_l3": "properties.voltageL3",
         "p_total": "properties.totalPower"
       }
     }
   }
   ```
   De exacte veldnamen in de cloud-payload zie je via `http://<server>:8080/api/raw?device=p1` — pas `fields` daarop aan.

De cloud-verbinding gebruikt MQTT (protocol zoals de officiële Zendure-HA-integratie; de MQTT-route van Zendure zelf is niet versleuteld). De battery (800 Pro) kan lokaal blijven (`"source": "local"`).

## Spanning per fase via de P1-poort van de slimme meter (DSMR)

De Zendure P1 geeft lokaal alleen vermogen door; spanning zit wél in de ruwe P1-telegram van je slimme meter. Met een **USB-P1-reader** (RJ12 → USB, ca. €10–15) op je server leest de app die poort direct uit:

1. Sluit de USB-P1-reader aan op de P1-poort van je slimme meter (meestal mét splitter, zodat de Zendure P1 er ook op kan blijven)
2. Steek de USB in de server; check de poort: `ls /dev/ttyUSB*`
3. In `config.json`:
   ```json
   "meter": {
     "enabled": true,
     "source": "dsmr",
     "port": "/dev/ttyUSB0",
     "baudrate": 115200,
     "fields": {
       "v_l1": "1-0:32.7.0",
       "v_l2": "1-0:52.7.0",
       "v_l3": "1-0:72.7.0",
       "freq": "1-0:14.7.0"
     }
   }
   ```
   (DSMR v5 = 115200 baud; bij oudere meters soms 9600.)
4. Voor een stabiele poortnaam, maak een udev-regel: `sudo nano /etc/udev/rules.d/99-p1.rules` met `SUBSYSTEM=="tty", ATTRS{idVendor}=="<fabrikant>", SYMLINK+="zendure-p1"` — herlaad met `sudo udevadm control --reload-rules`. Zet dan `"port": "/dev/zendure-p1"`.

De ruwe telegram zie je via `http://<server>:8080/api/raw?device=meter`. De Zendure P1 zelf (vermogen) en de 800 Pro blijven via `"source": "local"` werken.

## Demo-modus

Zonder apparaten kun je de UI testen:

```json
"demo_mode": true
```

in `config.json`, daarna `python3 app.py`. De app genereert dan realistische gesimuleerde data (dag/nacht solar, accu die laad/ontlaad). Zet `demo_mode` weer op `false` voor echte apparaten.

## Veldmapping (fields)

In `config.json` staat per apparaat welke JSON-paden uit het report worden gelezen. De standaardwaarden zijn getest met een **Zendure P1-meter** en een **SolarFlow 800 Pro**:

```json
"p1": {
  "fields": {
    "p_l1": "a_aprt_power",
    "p_l2": "b_aprt_power",
    "p_l3": "c_aprt_power",
    "p_total": "total_power"
  }
},
"battery": {
  "fields": {
    "soc": "properties.electricLevel",
    "batt_power": ["properties.packInputPower", "-properties.outputPackPower"],
    "solar_power": "properties.solarInputPower",
    "grid_power": "properties.gridInputPower"
  }
}
```

- Geneste velden geef je aan met punten, bijv. `"soc": "properties.electricLevel"`.
- Met een **lijst** bereken je een veld uit meerdere waarden; een `-` voor het pad draait het teken om. Hier: accuvermogen = laden (`packInputPower`) min ontladen (`outputPackPower`).
- Staat een veld niet in het report, dan toont de app `–` voor dat veld. Let op: het lokale report van de P1-meter bevat alleen vermogens per fase en totaal — spanning en frequentie worden door de P1 niet lokaal blootgelegd.

### Ruwe JSON bekijken (debug)

`http://<server>:8080/api/raw?device=p1&path=/properties/report` toont de onbewerkte JSON van een apparaat. Handig om andere paden te probeinen als je firmware andere velden gebruikt.

## Tekenafspraken (vermogens)

- `p_total` (net): positief = **afname** van het net, negatief = **teruglevering**
- `batt_power` (accu): positief = **laden**, negatief = **ontladen**
- `solar_power`: positief = **opbrengst**
- Thuisverbruik = solar + net − accu

## API

| Endpoint | Beschrijving |
|---|---|
| `GET /api/latest` | Laatste meting + status per apparaat |
| `GET /api/history?minutes=60` | Metingen van de afgelopen X minuten |
| `GET /api/summary` | Dagtotalen (kWh) van vandaag |
| `GET /api/status` | Poller-status en demo-modus |
| `GET /api/raw?device=p1&path=/properties/report` | Ruwe JSON van een apparaat (debug) |

## Beveiliging

- De app draait alleen in je lokale netwerk; zet geen poort open naar internet.
- Er worden geen inloggegevens opgeslagen: de apparaten worden anoniem over HTTP uitgelezen.
- `config.json` staat in `.gitignore` en wordt dus niet meegecommit.
