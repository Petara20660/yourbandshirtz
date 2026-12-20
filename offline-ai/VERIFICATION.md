# Varmistusraportti

## Suoritettu sandbox-ympäristössä

Ympäristö oli Linux ja Python 3.12.14, ei kohteena oleva macOS Intel -laite.

| Tarkistus | Komento | Tulos |
|---|---|---|
| Yksikkö- ja integraatiotestit | `PYTHONPATH=src python3 -m unittest discover -s tests -v` | 28 testiä läpi |
| Bytecode-käännös | `python3 -m compileall -q src tests` | Läpi |
| CLI:n käynnistys | `PYTHONPATH=src python3 -m offline_ai --help` | Läpi |
| TOML-tiedostot | `tomllib.load` tiedostoille `pyproject.toml` ja `offline-ai.example.toml` | Läpi |
| Wheel-paketointi | `python3 -m pip wheel --no-deps --no-build-isolation --wheel-dir /tmp/offline-ai-wheel .` | Läpi |
| CLI savutesti | `organize plan` → `organize apply` → `organize rollback` | Läpi |
| Palautuksen eheys | SHA-256 ennen siirtoa ja palautuksen jälkeen | Täsmälleen sama |
| Offline-ydintoiminnot | Testi estää `socket.socket`- ja `socket.create_connection`-kutsut | Läpi |
| Ruff-lint | `ruff check src tests` | Ei ajettu: Ruff ei ollut asennettu |

## Mitä testit todistavat

- RAG:n tekstin indeksointi, FTS5-haku, lähteet ja PDF-sivunumeron välitys toimivat testiaineistolla.
- Tiedostosuunnitelma ei muuta lähteitä.
- Väärä vahvistus estää siirrot.
- Muuttunut lähde tai kohdetörmäys pysäyttää toteutuksen ennen siirtoja.
- Toteutettu operaatio voidaan palauttaa, ja palautus estyy jos tiedoston sisältö on muuttunut.
- LLM-, litterointi- ja kuvasovittimia kutsutaan paikallisina rajapintoina ilman verkkokutsuja.

## Mitä ei ole varmistettu

- Oikeaa GGUF-mallia ei ole ladattu tai ajettu.
- `llama-cpp-python`-kirjaston kääntämistä macOS Intel -koneella ei ole testattu.
- Oikeaa PDF-tiedostoa ei ole luettu `pypdf`-kirjastolla; PDF-testaus käyttää valelukijaa.
- `whisper-cli`:n ja `ffmpeg`:n yhteentoimivuutta ei ole testattu kohde-Macilla.
- PyTorch/Diffusers-asennusta, SD Turbo -mallia ja kuvageneroinnin nopeutta ei ole testattu kohde-Macilla.
- Suomen kielen vastausten tai litterointien laatua ei ole arvioitu.

Näiden kohtien varmistamiseen on käytettävä README-tiedoston kohde-Macin hyväksymiskriteerejä. Kokeellista kuvagenerointia ei pidä merkitä toimivaksi ennen omaa onnistunutta koeajoa.
