# Offline AI -avustaja

Kevyt paikallinen komentorivi- ja työpöytätyökalu macOS Intel -koneeseen. Ydin käyttää vain Pythonin vakiokirjastoa. Tekstin generointi, PDF-luku ja kuvagenerointi ovat erillisiä valinnaisia moduuleja.

Katso suoritetut tarkistukset ja varmistamattomat kohdat tiedostosta [VERIFICATION.md](VERIFICATION.md).

## Tuplaklikattava Mac-versio

Graafinen työpöytäikkuna ja ikonillinen `.app`-käynnistin on kuvattu tiedostossa [desktop/README.md](desktop/README.md). Rakenna paketti Macilla komennolla `bash desktop/build_macos_app.sh` ja avaa sen jälkeen `dist/Offline AI.app` kaksoisklikkaamalla. Paketti tarvitsee edelleen Python-virtuaaliympäristön, config-tiedoston ja paikalliset mallit.

## Mitä MVP sisältää

| Toiminto | Paikallinen toteutus | Oletusarvio muistista | Tila |
|---|---|---:|---|
| Teksti, kääntäminen ja ideointi | `llama-cpp-python`, pieni GGUF-malli | 2–3 Gt LLM-mallin kanssa | Toteutettu, malli varmistettava Macilla |
| Koodin kirjoittaminen ja selittäminen | Sama LLM erillisellä koodi-kehoitteella | 2–3 Gt LLM-mallin kanssa | Toteutettu, malli varmistettava Macilla |
| Dokumenttien RAG | SQLite FTS5, tekstin paloitus ja lähdeviittaukset | Alle 100 Mt ilman LLM:ää | Toteutettu ja testattu |
| PDF-lähteet | Valinnainen `pypdf` | Noin 10–50 Mt | Toteutettu, oikea PDF varmistettava Macilla |
| Puheen litterointi | Paikallinen `whisper-cli` ja `ffmpeg` | Noin 0,5–1 Gt base-mallilla | Toteutettu, ääni varmistettava Macilla |
| Kuvagenerointi | Valinnainen Diffusers ja SD Turbo CPU:lla | Noin 6–10 Gt vapaata RAM-muistia | Kokeellinen, ei oletuksena asennettu |
| Tiedostojen järjestely | Pythonin vakiokirjasto, SHA-256 ja JSONL-loki | Vähäinen | Toteutettu ja testattu |
| Työpöytäkäyttöliittymä | Tkinter, taustaprosessit ja macOS `.app` | Vähäinen | Toteutettu, Mac-build varmistettava |

Muistiarviot eivät ole takuita. Mid 2012 -MacBook Pro:n Intel Core i7 on nykyisiä AI-suorittimia paljon hitaampi. GT 650M- ja Intel HD 4000 -näytönohjaimia ei käytetä, koska nykyiset macOS:n AI-kirjastot eivät tue niitä.

## Arkkitehtuuri

```text
offline-ai/
├── src/offline_ai/
│   ├── cli.py          # Komennot ja virheiden käsittely
│   ├── config.py       # Paikallinen TOML-config
│   ├── paths.py        # Sallitut juuret ja macOS-suojaukset
│   ├── llm.py          # Paikallinen GGUF LLM -sovitin
│   ├── rag.py          # Indeksointi, FTS5-haku ja lähdeviittaukset
│   ├── transcribe.py   # ffmpeg + whisper.cpp -sovitin
│   ├── image.py        # Kokeellinen paikallinen Diffusers-sovitin
│   ├── organizer.py    # Suunnitelma, vahvistus, loki ja palautus
│   ├── desktop.py      # Graafinen Tkinter-ikkuna
│   └── desktop_controller.py  # Taustaprosessit ja peruutus
├── desktop/            # .app-build, käynnistin, Info.plist ja kuvake
├── tests/              # Pythonin vakiokirjaston unittest-testit
├── models/README.md    # Mallit, lataaminen ja muistiarviot
└── offline-ai.example.toml
```

RAG on tässä MVP:ssä **leksikaalinen haku**, ei semanttinen vektorihaku. Se hakee dokumenteista kysymyksen sanoja ja niiden alkuja sekä liittää parhaat tekstipalat LLM:n kontekstiin. Vastauksessa on lähdenumerot, tiedostopolku ja PDF-tiedostoissa sivunumero, kun se on saatavilla.

## Tietoturva ja tiedostojen laajuus

Hyväksytty laajuus on kaikki käyttäjän omat tiedostot sisäisellä levyllä ja liitetyillä ulkoisilla levyillä. Seuraavat sijainnit on aina estetty:

- `/System`, `/Library`, `/Applications`, `/private`, `/usr`, `/bin`, `/sbin`
- `/etc`, `/var`, `/dev`, `/cores` ja `/opt`
- käyttäjien `Library`-kansiot ja vastaavat järjestelmäkansiot ulkoisilla järjestelmälevyillä
- polut config-tiedoston `allowed_roots`-luettelon ulkopuolella

Järjestelijä ohittaa lisäksi symboliset linkit, Git- ja paketinhallinnan kansiot sekä kansiot, joista löytyy projektitiedosto kuten `.git`, `pyproject.toml` tai `package.json`. Näin se ei yritä purkaa ohjelmaprojekteja.

Jokainen järjestely etenee näin:

1. `plan` lukee tiedostot ja näyttää kaikki ehdotetut siirrot. Se ei muuta mitään.
2. `apply` näyttää siirrot uudelleen ja vaatii sanan `VAHVISTA`.
3. Ennen siirtoa ohjelma varmistaa kaikki lähteet, kohteet ja SHA-256-tiivisteet. Yksikin muuttunut tiedosto pysäyttää koko erän ennen ensimmäistä siirtoa.
4. Olemassa olevaa kohdetiedostoa ei korvata. Nimitörmäyksessä lisätään numerosuffiksi.
5. Jokainen toteutettu siirto kirjoitetaan JSONL-lokiin.
6. `rollback` näyttää palautettavat siirrot, vaatii uuden vahvistuksen ja varmistaa tiedoston tiivisteen ennen palautusta.

Ohjelma ei poista käyttäjän tiedostoja. Lokit ja siirtosuunnitelmat sisältävät absoluuttisia polkuja, joten niitä ei pidä julkaista. Tämä GitHub-repo on julkinen: älä committoi malleja, config-tiedostoa, lokit, asiakirjoja tai muita henkilökohtaisia tiedostoja.

## Asennus macOS Intel -koneeseen

### 1. Perusohjelmat

Asenna 64-bittinen Intel-Python 3.11 tai 3.12. Asenna sitten Xcode Command Line Tools ja Homebrew-paketit:

```bash
xcode-select --install
brew install cmake ninja ffmpeg whisper.cpp
```

Intel-Homebrew:n oletussijainti on `/usr/local`. Tarkista ohjelmien polut:

```bash
which ffmpeg
which whisper-cli
```

### 2. Python-projekti

```bash
cd offline-ai
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
CMAKE_ARGS="-DGGML_METAL=OFF -DGGML_NATIVE=ON" python -m pip install -e '.[llm,pdf]'
python -m pip install huggingface_hub
```

`llama-cpp-python` voi joutua kääntämään paikallisen kirjaston. Kääntäminen voi olla hidasta. Jos se epäonnistuu, tarkista Pythonin ja `llama-cpp-python`-version macOS Intel -yhteensopivuus ennen uusia asennusyrityksiä.

Kuvamoduulia ei asenneta oletuksena. Sen erillinen asennus on:

```bash
python -m pip install -e '.[image]'
```

Jos pip ei löydä sopivaa PyTorch-pakettia macOS Intel -ympäristöön, kuvagenerointia ei tueta tässä MVP:ssä ilman erillistä käännöstyötä.

### 3. Mallit

Lataa mallit kerran asennusvaiheessa. Katso tarkat komennot ja vaihtoehdot tiedostosta [models/README.md](models/README.md). Tämän jälkeen malleja ei tarvitse ladata uudelleen.

### 4. Config

```bash
offline-ai init --root /Users --root /Volumes
offline-ai --config "$HOME/.config/offline-ai/config.toml" doctor
```

`init` ei korvaa olemassa olevaa config-tiedostoa. Tarkista tiedoston mallipolut ja ohjelmapolut. Vaihtoehtoisesti voit kopioida `offline-ai.example.toml`-tiedoston omaan sijaintiinsa.

## Käyttö offline-tilassa

Aseta config-muuttuja ja katkaise verkkoyhteys testauksen ajaksi:

```bash
export OFFLINE_AI_CONFIG="$HOME/.config/offline-ai/config.toml"
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
export DIFFUSERS_OFFLINE=1
offline-ai doctor
```

### Teksti

```bash
offline-ai chat --prompt "Tiivistä tämä ajatus kolmeen kohtaan: ..."
offline-ai chat --prompt "Käännä englanniksi: ..."
```

### Koodi

```bash
offline-ai code --prompt "Selitä tämä funktio ja etsi siitä virheet: ..."
```

### RAG:n indeksointi ja kysymykset

```bash
offline-ai rag index \
  --source "$HOME/Documents" \
  --database "$HOME/.offline-ai/rag.db"

offline-ai rag ask \
  --database "$HOME/.offline-ai/rag.db" \
  --question "Mitä oppaassa sanotaan varmuuskopioinnista?" \
  --top-k 4
```

Indeksointi korvaa kyseisen tietokannan aiemman sisällön. Tuettuja ovat `.txt`, `.md`, `.rst` ja `.pdf`. Yksittäisen lähdetiedoston enimmäiskoko on 25 Mt.

### Litterointi

```bash
offline-ai transcribe \
  --input "$HOME/Desktop/kokous.mp3" \
  --output "$HOME/Documents/kokous.txt" \
  --language fi
```

`ffmpeg` muuntaa äänen väliaikaiseksi 16 kHz mono-WAV-tiedostoksi. `whisper-cli` litteroi sen paikallisella monikielisellä mallilla. Kohdetiedostoa ei korvata.

### Kokeellinen kuvagenerointi

```bash
offline-ai image \
  --prompt "Minimalistinen sininen kirjekuori valkoisella taustalla" \
  --output "$HOME/Desktop/kirjekuori.png" \
  --steps 1 --width 256 --height 256
```

Tämä on tarkoitettu vain paikalliselle SD Turbo -mallille. Jo 256×256-kuvan tuottaminen voi kestää hyvin kauan Mid 2012 -prosessorilla. Moduulin toimivuus on varmistettava erikseen kohdekoneella.

### Tiedostojen järjestely

```bash
offline-ai organize plan \
  --source "$HOME/Downloads" \
  --destination "$HOME/Organized" \
  --recursive \
  --output "$HOME/.offline-ai/organize-plan.json"

offline-ai organize apply \
  --plan "$HOME/.offline-ai/organize-plan.json"

offline-ai organize rollback \
  --operation-id "apply-komennon-tulostama-tunniste"
```

Lähteen ja kohteen on oltava erillisiä hakemistopuita. Suunnitelmatiedostoa tai tekstitiedoston kohdetta ei korvata.

## Testit

Testeihin ei tarvita AI-malleja eikä verkkokäyttöä:

```bash
cd offline-ai
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m compileall -q src tests
```

Testit kattavat muun muassa:

- sallitut juuret, macOS-suojaukset ja symboliset linkit
- siirtosuunnitelman muuttamattomuuden, vahvistussanan ja nimitörmäykset
- lähteen muutoksen pysäyttämän erän sekä SHA-256-varmistetun palautuksen
- RAG:n indeksoinnin, haun, PDF-sivunumerot ja lähdeviitteet
- LLM-, litterointi- ja kuvasovittimien paikalliset rajapinnat vale-sovittimilla
- komentorivien `init`, `plan`, `doctor` ja virhekoodit
- RAG:n ja tiedosto-operaatioiden suorittamisen estetyillä socket-yhteyksillä
- työpöytäohjaimen erilliset prosessit, vahvistukset, palautuksen ja prosessiryhmän peruutuksen
- `.app`-käynnistimen, Info.plist-tiedoston, iconset-koon ja PNG-kuvakkeen staattisen rakenteen

Vale-sovittimet eivät todista oikean mallin laatua, nopeutta tai macOS Intel -yhteensopivuutta. Ne testaavat sovelluksen kutsujen ja tiedostojen käsittelyn logiikan.

## Hyväksymiskriteerit kohde-Macilla

1. `offline-ai doctor` löytää vaaditut ohjelmat ja mallit.
2. Verkkoyhteys katkaistuna `chat` ja `code` tuottavat vastauksen paikallisesta GGUF-tiedostosta.
3. RAG-vastaus sisältää lähdenumeron, tiedostopolun ja PDF-testissä oikean sivunumeron.
4. Lyhyt tunnettu äänitiedosto tuottaa ei-tyhjän litteraatin offline-tilassa.
5. Valinnainen kuvakoe tuottaa uuden PNG-tiedoston 256×256-koolla; epäonnistuminen merkitään tunnetuksi rajoitukseksi eikä ohitetta.
6. Kahdella harmittomalla testitiedostolla `plan` ei muuta tiivisteitä, väärä vahvistus ei siirrä mitään ja `apply` + `rollback` palauttaa alkuperäiset SHA-256-tiivisteet.
7. Testeissä ei tehdä verkkokutsuja, eikä sovelluksen käyttö lataa malleja automaattisesti.
8. `bash desktop/build_macos_app.sh` tuottaa Macilla `dist/Offline AI.app`-paketin, jonka kaksoisklikkaus avaa graafisen ikkunan ilman Terminal-ikkunaa. Jokainen välilehti ja Peruuta-painike testataan.

## Tunnetut rajoitukset ja seuraavat vaiheet

- Pieni monikielinen LLM voi tehdä virheitä erityisesti suomen kielellä.
- CPU-generointi ja litterointi ovat hitaita; suuret dokumenttikirjastot hidastavat hakua.
- FTS5 ei ymmärrä suomen kielen taivutusta yhtä hyvin kuin kielikohtainen tai semanttinen haku.
- PDF-tiedostojen tekstin laatu riippuu dokumentista; skannatut kuvat vaativat erillisen OCR-moduulin.
- Kuvagenerointi on kokeellinen eikä sitä ole varmistettu Mid 2012 -laitteistolla.
- Graafinen `.app`-paketti on rakennettava ja testattava Macilla. Julkinen jakelu vaatii erillisen Apple Developer -allekirjoituksen ja notarisointia.
- Seuraavina vaiheina ovat valinnainen semanttinen vektorihaku, OCR, parempi suomenkielinen malli ja työpöytäkäyttöliittymän laajentaminen.
