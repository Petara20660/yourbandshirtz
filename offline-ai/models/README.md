# Paikalliset mallit

Mallit ladataan vain erillisessä asennusvaiheessa. Sovellus ei lataa niitä automaattisesti. Älä committoi malleja GitHubiin.

## 1. Teksti ja koodi: Qwen 2.5 1.5B Instruct GGUF

Oletusmalli on pieni monikielinen instruct-malli:

- Repo: https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF
- Tiedosto: `qwen2.5-1.5b-instruct-q4_k_m.gguf`
- Arvioitu latauskoko: noin 1,1 Gt
- Arvioitu käyttömuisti 2048 tokenin kontekstilla: noin 2–3 Gt

Lataa asennusvaiheessa:

```bash
mkdir -p "$HOME/.offline-ai/models"
hf download Qwen/Qwen2.5-1.5B-Instruct-GGUF \
  --include "qwen2.5-1.5b-instruct-q4_k_m.gguf" \
  --local-dir "$HOME/.offline-ai/models"
```

Config-arvo:

```toml
llm_model = "~/.offline-ai/models/qwen2.5-1.5b-instruct-q4_k_m.gguf"
```

Suurempi 3B-malli voi parantaa laatua mutta kuluttaa enemmän muistia ja on vanhalla CPU:lla selvästi hitaampi. Aloita 1.5B-mallilla.

## 2. Litterointi: whisper.cpp base

- Repo: https://huggingface.co/ggerganov/whisper.cpp
- Tiedosto: `ggml-base.bin`
- Arvioitu latauskoko: noin 142 Mt
- Arvioitu käyttömuisti: noin 0,5–1 Gt

```bash
hf download ggerganov/whisper.cpp \
  --include "ggml-base.bin" \
  --local-dir "$HOME/.offline-ai/models"
```

Config-arvot Intel-Homebrew'lle:

```toml
whisper_model = "~/.offline-ai/models/ggml-base.bin"
whisper_binary = "/usr/local/bin/whisper-cli"
ffmpeg_binary = "/usr/local/bin/ffmpeg"
```

`ggml-tiny.bin` on nopeampi mutta heikompi. `ggml-small.bin` voi litteroida suomea paremmin mutta vaatii enemmän muistia ja aikaa. Kaikkien on oltava monikielisiä malleja, ei pelkän englannin `*-en`-malleja.

## 3. Kokeellinen kuva: SD Turbo Diffusers-formatissa

- Repo: https://huggingface.co/stabilityai/sd-turbo
- Arvioitu latauskoko: noin 3 Gt
- Arvioitu vapaa RAM-tarve CPU-käytössä: noin 6–10 Gt

```bash
hf download stabilityai/sd-turbo \
  --local-dir "$HOME/.offline-ai/models/sd-turbo"
```

Config-arvo:

```toml
image_model = "~/.offline-ai/models/sd-turbo"
```

Käytä vain paikallista hakemistoa, yhtä askelta ja aluksi 256×256-kokoa. Malli ladataan Diffusers-sovittimessa `local_files_only=True`-asetuksella ja offline-ympäristömuuttujilla. Vanhalla Intel CPU:lla generointi voi olla erittäin hidas tai epäonnistua muistin tai PyTorch-yhteensopivuuden vuoksi.

## 4. RAG ei tarvitse erillistä mallia

MVP:n SQLite FTS5 -haku ei lataa embedding-mallia. Tämä pitää asennuksen kevyenä. Semanttinen monikielinen embedding-malli voidaan lisätä myöhemmin erillisenä valinnaisena moduulina.
