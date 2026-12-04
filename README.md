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

## Demo-modus

Zonder apparaten kun je de UI testen:

```json
"demo_mode": true
```

in `config.json`, daarna `python3 app.py`. De app genereert dan realistische gesimuleerde data (dag/nacht solar, accu die laad/ontlaad). Zet `demo_mode` weer op `false` voor echte apparaten.

## Veldmapping (fields)

Zendure-firmware kan per model verschillen. In `config.json` staat per apparaat welke JSON-paden uit het report worden gelezen, bijvoorbeeld:

```json
"fields": {
  "soc": "soc",
  "batt_power": "electricalPower"
}
```

Geneste velden kun je met punten aangeven, bijv. `"soc": "properties.soc"`. Staat een veld niet in het report, dan toont de app `–` voor dat veld.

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

## Beveiliging

- De app draait alleen in je lokale netwerk; zet geen poort open naar internet.
- Er worden geen inloggegevens opgeslagen: de apparaten worden anoniem over HTTP uitgelezen.
- `config.json` staat in `.gitignore` en wordt dus niet meegecommit.
