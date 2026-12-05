# Zendure-meting-app

Webapp om je **Zendure P1-meter** en **Zendure 800 Pro-accu** te monitoren via je lokale netwerk. De app pollt de apparaten zelf (geen cloud nodig), slaat metingen op in SQLite en toont een dashboard met live waarden en grafieken.

## Wat je ziet

- Netvermogen per fase en totaal (afname / teruglevering)
- Solar-opbrengst
- Accu-status: SoC (%), laad-/ontlaadvermogen
- Thuisverbruik (solar + net − accu)
- Grafieken van vermogen en SoC (1u / 6u / 24u / 7d / 30d)
- Staafdiagram energie per dag (solar / import / teruglevering, 30 dagen)
- Dagtotalen: import, teruglevering, solar-opbrengst, accu geladen/ontladen (kWh)
- Eigen verbruik (%) en kosten/opbrengst in € (via tarieven in config)
- Statusbolletjes per apparaat + banner/melding bij offline
- CSV-export van de historie en configureerbare actie-knoppen (zie hieronder)

Let op: de lokale API van de Zendure P1 geeft alleen vermogens door — spanning per fase en netfrequentie toont de app als `–` (alleen in demo-modus worden die gesimuleerd).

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

## Tarieven (kosten/opbrengst in €)

Zet in `config.json` je energieprijzen; het dashboard toont dan bij "Vandaag" de kosten en de terugleveropbrengst, plus het percentage solar dat je direct zelf verbruikt:

```json
"tariffs": {
  "import_eur_per_kwh": 0.40,
  "export_eur_per_kwh": 0.10
}
```

## Actie-knoppen (lokaal apparaat aansturen)

Per apparaat kun je in `config.json` acties definiëren die als knop in het dashboard verschijnen. De app stuurt dan een POST met de gegeven payload naar het lokale apparaat:

```json
"battery": {
  "enabled": true,
  "base_url": "http://<ip-van-je-800-pro>",
  "actions": {
    "forceer_laden": {
      "path": "/properties/write",
      "payload": { "properties": { "acOutOpen": true } }
    }
  }
}
```

De exacte velden/payloads verschillen per firmware — bekijk `/api/raw?device=battery` en de Zendure-documentatie voor de juiste waarden. Acties zijn optioneel; zonder `actions` zie je geen knoppen.

## CSV-export

`http://<server>:8080/api/export.csv?days=30` downloadt alle metingen van de afgelopen X dagen als CSV (ook via de knop in het dashboard).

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
| `GET /api/summary` | Dagtotalen (kWh), eigen verbruik (%) en € van vandaag |
| `GET /api/daily?days=30` | Per-dag totalen, pieken (max/min vermogen, max SoC) |
| `GET /api/export.csv?days=30` | Metingen als CSV-download |
| `GET /api/actions` | Geconfigureerde actie-knoppen per apparaat |
| `POST /api/action` | Voer een actie uit: body `{"device": "battery", "action": "forceer_laden"}` |
| `GET /api/status` | Poller-status en demo-modus |
| `GET /api/raw?device=p1&path=/properties/report` | Ruwe JSON van een apparaat (debug) |

## Beveiliging

- De app draait alleen in je lokale netwerk; zet geen poort open naar internet.
- Er worden geen inloggegevens opgeslagen: de apparaten worden anoniem over HTTP uitgelezen.
- `config.json` staat in `.gitignore` en wordt dus niet meegecommit.
