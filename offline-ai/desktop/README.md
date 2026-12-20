# Offline AI työpöytäversiona

Työpöytäversio on graafinen Tkinter-ikkuna, jossa on välilehdet tekstille ja koodille, RAG:lle, litteroinnille, kokeelliselle kuvageneroinnille ja tiedostojen järjestelylle. Macin `.app`-paketti avaa tämän ikkunan suoraan ilman Terminal-ikkunaa.

## Mitä paketti tarvitsee

`.app`-paketti **ei ole itsenäinen AI-asennus**. Se käyttää projektin olemassa olevaa Python-virtuaaliympäristöä, config-tiedostoa ja paikallisia malleja. Tee ensin pää-README:n asennus ja mallien lataaminen. Kuvake tai `.app`-paketti ei poista näitä vaatimuksia.

Sovellus ei käynnistä verkkopalvelinta eikä tee verkkokutsuja. AI-operaatiot suoritetaan taustaprosessissa, ja **Peruuta**-painike pysäyttää prosessiryhmän.

## Rakenna `.app` Macilla

Avaa Terminal ja siirry projektin `offline-ai`-kansioon. Aktivoi aiemmin luotu virtuaaliympäristö ja tarkista Tk-tuki:

```bash
cd /polku/offline-ai
source .venv/bin/activate
python -c "import tkinter; print('Tk-tuki OK')"
```

Rakenna sitten ohjelma:

```bash
bash desktop/build_macos_app.sh
```

Build-skripti käyttää oletuksena `.venv/bin/python`-tiedostoa. Voit valita toisen Pythonin näin:

```bash
OFFLINE_AI_PYTHON=/polku/python3.11 bash desktop/build_macos_app.sh
```

Valmiit tiedostot ovat:

```text
dist/Offline AI.app
dist/OfflineAI-macos.zip
```

Avaa **`Offline AI.app` kaksoisklikkaamalla**. Voit siirtää sen työpöydälle tai Dockiin. Python-virtuaaliympäristön on kuitenkin säilyttävä siinä polussa, josta se oli build-hetkellä. Jos siirrät virtuaaliympäristön, rakenna `.app` uudelleen uudella `OFFLINE_AI_PYTHON`-polulla.

Build-skripti ei ylikirjoita vanhaa buildiä. Siirrä vanhat `dist/Offline AI.app`- ja `dist/OfflineAI-macos.zip`-tiedostot Finderissa roskakoriin ennen uutta ajoa.

## Käyttö

1. Valitse välilehti **Teksti ja koodi**, kirjoita pyyntö ja paina **Lähetä**.
2. RAG-välilehdellä indeksoi ensin dokumenttikansio ja kysy sen jälkeen kysymys.
3. Litterointi- ja kuvavälilehdillä valitse lähde- ja kohdetiedostot Finderin valintaikkunoista.
4. Tiedostojen järjestelyssä paina ensin **Laadi siirtosuunnitelma**. Ohjelma ei siirrä mitään vielä.
5. Lue kaikki ehdotetut siirrot. Kirjoita `VAHVISTA` ja paina vasta sitten **Toteuta suunnitelma**.
6. Palautusta varten liitä operaatiotunniste, paina **Esikatsele palautus**, tarkista siirrot ja vahvista erikseen.

Pitkän operaation aikana ikkunan yläreunassa näkyy tila. **Peruuta**-painike pysäyttää käynnissä olevan prosessiryhmän.

## Vianetsintä

### Tkinter tai Tk puuttuu

Asenna python.org-sivuston 64-bittinen Intel-Python, jossa on macOS Tk -tuki, ja luo virtuaaliympäristö uudelleen. macOS:n järjestelmä-Python ei välttämättä sisällä sopivaa Tk-kirjastoa.

### Ohjelma ei avaudu tai ikkuna ei ilmesty

Aja käynnistin Terminalissa näkyvän virheen saamiseksi:

```bash
"/polku/dist/Offline AI.app/Contents/MacOS/OfflineAI"
```

Tarkista myös `offline-ai doctor` ja config-tiedoston mallipolut. Itse `.app`-kuoren ja Tk-ikkunan toimivuus on varmistettava kohde-Macilla.

### macOS estää ladatun ohjelman avaamisen

Build-skripti tekee paikallisen ad-hoc-allekirjoituksen, mutta ei Apple Developer -allekirjoitusta tai notarisointia. Älä ohita Gatekeeperin varoitusta. Rakenna ohjelma mieluummin itse Macilla yllä olevalla komennolla. Julkista jakelua varten tarvitaan erillinen Apple Developer -allekirjoitus ja notarisointi.

## Rajoitukset

- Linux-kehitysympäristössä ei voi rakentaa tai testata lopullista macOS `.app`-pakettia.
- Graafista ikkunaa ei ole avattu kohde-Macilla; ohjainlogiikka ja paketin staattiset tiedostot on testattu.
- `.app` sisältää build-hetken lähdekoodin. Rakenna se uudelleen projektin päivityksen jälkeen.
- AI-mallit, virtuaaliympäristö ja käyttäjän dokumentit eivät ole `.app`-paketin sisällä.
- Kuvagenerointi on edelleen kokeellinen ja voi olla erittäin hidas Mid 2012 -laitteistolla.
