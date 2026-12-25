# Yourbandshirtz – markkinointimateriaalit

Mainoskuvat ja -sisällöt Yourbandshirtz.fi-kampanjaa varten.

## InfiCurrent

`index.html` sisältää InfiCurrent-longevity-alustan käyttöliittymän, ravinto- ja hyvinvointi-ikälaskurit sekä seitsemän päivän kalenterin. Käyttöliittymä käyttää Tailwind CSS:ää CDN:stä ja Google Fonts -fontteja.

Hyvinvointi-ikälaskuri on koulutuksellinen elämäntapa-indeksi, ei validoitu kliininen biologisen iän mittaus. Kalenterin omat tavoitteet, demo-tila ja edistyminen tallentuvat vain selaimen `localStorage`-muistiin. Supabasea ei ole liitetty.

### Mistral-viikkoruokalista

`api/inficurrent/meal-plan.js` on Vercel-yhteensopiva Node-funktio, joka luo ruokalistan ravintolaskurin tulosten perusteella. Frontend ja API-reitti tulee julkaista samaan alkuperään, jotta selaimen kutsu `/api/inficurrent/meal-plan` toimii. Pelkkä staattinen `index.html` ei sisällä API-palvelua.

Palvelimelle määritetään:

| Muuttuja | Pakollisuus | Käyttötarkoitus |
| --- | --- | --- |
| `MISTRAL_API_KEY` | Pakollinen | Mistral API -avain; ei koskaan selaimelle |
| `MISTRAL_MODEL` | Valinnainen | Mallin nimi; oletus `mistral-small-latest` |

Reitti hyväksyy vain POST-pyyntöjä, vaatii käyttäjän suostumuksen, validoi laskurin arvot ja rajoittaa Mistral-vastauksen rakenteen. Suostumustekstissä kerrotaan lähetettävät kentät ja tietojen välittyminen Mistralille. API-avain pysyy palvelimen ympäristömuuttujassa, eikä sovellus tallenna ruokalistaa tietokantaan. Tuotantokäytössä kannattaa lisätä myös nopeusrajoitus ja kustannusten seuranta.
