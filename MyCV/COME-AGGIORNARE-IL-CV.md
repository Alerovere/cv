# Come rigenerare i PDF del CV

Ogni volta che cambia qualcosa nei file del CV (in `content/`), i PDF vanno rigenerati.

## I passaggi

1. Apri il **Terminale**: premi Cmd+Spazio, scrivi `Terminale` e premi Invio.
2. Incolla questi due comandi (uno alla volta, ognuno seguito da Invio):

   ```
   cd ~/Documents/GitHub/Resume/MyCV
   ./cv build
   ```

3. Aspetta circa un minuto. I PDF aggiornati sono in `MyCV/output/`:
   - `Resume_full_ENG.pdf`: CV lungo in inglese
   - `Resume_full_ITA.pdf`: CV lungo in italiano
   - `Resume_short_ENG.pdf`: CV breve

## Altri comandi utili

| Comando | Cosa fa |
| --- | --- |
| `./cv build short` | rigenera solo il CV breve (oppure `long-en` / `long-it`) |
| `./cv check` | controlla che i file non abbiano errori, senza creare i PDF |
| `./cv add` | aggiunge una voce al CV facendoti qualche domanda |

## Da sapere

- La rassegna stampa (sezione Media, file `content/sections/22-media.yaml`) compare solo nel CV lungo.
- Ogni 6 mesi (8 giugno e 8 dicembre) Claude cerca le nuove uscite stampa e ti propone cosa aggiungere. Dopo che hai scelto, rilancia `./cv build`.
- Il primo di ogni mese la GitHub Action "Update citations" aggiorna le citazioni e aggiunge in fondo a `content/publications.bib` le nuove pubblicazioni trovate su Scopus (cerca *Added automatically* per controllarle e, se serve, aggiungere `mentees = {Cognome}`). Per escludere una pubblicazione per sempre, scrivi il suo DOI in `content/publications-ignore.txt`.
- Se il comando dà un errore, copia il messaggio e incollalo a Claude.
