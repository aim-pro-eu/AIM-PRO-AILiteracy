# Guida all'harness `./aim` (per il proprietario)

`./aim` è lo strumento che porta avanti la [roadmap del prototipo](../plans/prototype-roadmap.md) tra chat e agenti
diversi (Claude Code, Codex, Antigravity, ChatGPT). Tiene il conto di quali step possono partire, chi ci lavora, in
quale worktree, con quale handoff e quale PR, e quali decisioni aspettano te. La guida completa, in inglese, è
[harness-guide.md](../plans/harness-guide.md); qui trovi il necessario per usarlo ogni giorno.

## Dove si trova e come si lancia

- Il comando è il file `aim` nella radice del repository; il codice è `tools/harness/aim.py` (solo libreria standard
  di Python).
- Si lancia dalla radice del repository o da un worktree di uno step:

```bash
cd /Users/juridirocco/development/py-prototype
./aim help
```

- Se `./aim` non si trova, sei in un'altra cartella o su un `main` vecchio: `git pull` sul `main`.

## Le parole della roadmap

| Termine | Cosa vuol dire |
| --- | --- |
| Step `S…` | Un pezzo di lavoro per un agente, con una sezione `### Sxx — …` nella roadmap. Ha dipendenze, decisioni da cui dipende, issue, PR, chat e una complessità (`XS`, `S`, `M`, `M-L`, `L`) |
| Milestone `M…` | Un gruppo di step che insieme danno un risultato usabile (M3: pratica dello studente end to end). `./aim check M3` dice se è chiusa |
| Controllo `C…` | Un passo **tuo**: confermare una scelta, autorizzare un run dal vivo, accordarti con chi cura il layout. Può bloccare degli step |
| Decisione `D…` | Una scelta. Gli agenti la **propongono**, solo tu la **accetti** o la **rifiuti** |
| Investigazione `I…` | Un lavoro di ricerca che prepara una decisione; non implementa nulla |
| Handoff `chat-NN.md` | Il resoconto di ogni chat in `docs/plans/handoffs/`: cosa è fatto, come è stato verificato, cosa viene dopo |

Le fonti sono `docs/plans/steps.json` e `docs/plans/decisions.json`; `STATUS.md`, `DECISIONS.md` e le tabelle della
roadmap sono generate. Gli step restano nel file JSON e non diventano issue GitHub: le issue sono collegate agli step
per numero.

## Il ciclo di lavoro

```bash
./aim watch                      # vista dal vivo; tienila aperta in una scheda del terminale
./aim next                       # cosa può partire, cosa è attivo, cosa aspetta te
./aim agent S13b                 # avvia un agente sullo step, nel suo worktree
```

Poi l'agente lavora in `.worktrees/s13b`, scrive l'handoff e apre la PR con `./aim pr`. Tu rivedi la PR e la unisci.
Dopo il merge, `./aim issues --sync` (o la chat successiva) chiude lo step.

La tua parte: scegliere lo step, rispondere alle decisioni, fare i controlli `C…`, rivedere e unire le PR.

## Vedere a che punto siamo

| Comando | Cosa fa |
| --- | --- |
| `./aim status` | Milestone, step aperti con complessità e cosa aspettano, l'agente che lavora su ogni step attivo, controlli, decisioni |
| `./aim next` | Gli step e i controlli che possono partire ora; `--complexity xs,s` mostra solo quelli piccoli |
| `./aim show S13b` | Uno step: stato, dipendenze, decisioni, agente, sezione della roadmap. `./aim show C1` dice cosa devi fare |
| `./aim log -n 3` | Gli ultimi handoff e il loro "prossimo passo" |
| `./aim watch` | Tutto dal vivo, anche gli step degli altri worktree, le PR con la CI e le notifiche di macOS |
| `./aim runners` | Quali agenti sono installati (`claude`, `codex`, `agy`), quale modello userebbe ciascuno e la tabella runner per complessità |

Accanto a ogni step attivo `./aim status` scrive per esempio `running 12m: codex gpt-5 on openai (cloud), headless`,
oppure `no agent running (last: …, exited 0 3h ago)`: così sai se qualcuno ci sta davvero lavorando.

## Avviare un agente

```bash
./aim agent S13b                         # Claude Code interattivo: ti chiede prima di aprire la PR
./aim agent S13b codex                   # Codex
./aim agent next agy --complexity s      # Antigravity sul primo step pronto di complessità S
./aim agent S13b claude --auto           # autonomo: nessuna conferma, apre la PR da solo
./aim agent S13b codex --auto --headless # autonomo e senza interfaccia: output in var/logs/
./aim agent S13b --dry-run               # mostra il comando che lancerebbe, senza fare nulla
```

Se non indichi il runner, `./aim agent` lo sceglie dalla tabella `"routing"` di `tools/harness/config.json` in base
alla complessità dello step: oggi XS, S e M vanno a Codex, M-L e L a Claude, ciascuno con il suo modello predefinito.
Per una complessità puoi fissare anche il modello (`"model"`) e argomenti per la CLI (`"args"`, per esempio un
modello locale con `["--oss", "--local-provider", "ollama"]`). `./aim runners` mostra la tabella, e la seconda riga di
`./aim agent` dice perché ha scelto quel runner. Un runner o un `--model` scritti nel comando vincono sempre; uno step
già in corso riprende con l'agente che ci stava lavorando.

| Modalità | Cosa succede |
| --- | --- |
| interattiva (predefinita) | L'agente apre la sua interfaccia nel terminale e ti chiede prima di `./aim pr` |
| `--headless` | Nessuna interfaccia e nessuna domanda; non fa push, finisce con l'handoff |
| `--auto` | Come RunPro: Claude Code con `bypassPermissions`, Antigravity senza permessi, Codex senza approvazioni nella sua sandbox. Apre la PR da solo |

Anche in `--auto` l'agente lavora solo nel worktree dello step, non unisce mai le PR, non chiama modelli e non fa run
dal vivo senza la tua autorizzazione, e non decide al posto tuo: propone, blocca lo step e si ferma. Usa `--auto` per
step ben definiti; gli step che richiedono te o chi cura il layout vanno in modalità interattiva.

Se preferisci un agente che non si lancia dal terminale (ChatGPT, un'app desktop): `./aim prompt S13b --tool chatgpt`
e incolla il testo.

## Decisioni e controlli

```bash
./aim decisions                  # decisioni aperte e proposte
./aim accept D39                 # accetti la proposta così com'è
./aim accept D39 "testo finale"  # accetti con parole tue
./aim reject D39 --why "motivo"  # la rimandi indietro
./aim done C1                    # chiudi un controllo che hai fatto
```

Questi comandi chiedono conferma nel tuo terminale e si rifiutano di partire senza: un agente non può lanciarli per
sbaglio. Da uno script, o con il prefisso `!` in una chat, aggiungi `--yes`.

## Aggiungere step, controlli e milestone

```bash
./aim add M4 "Titolo della milestone"
./aim add S16 "Titolo dello step" --milestone M4 --decisions D40 --complexity L
./aim add C4 "Titolo del controllo" --milestone M4 --depends S20 --todo "cosa fai; …; ./aim done C4"
```

Il tipo viene dall'id (`S…` step, `C…` controllo, `M…` milestone). Il comando rifiuta un id che esiste già e una
dipendenza, una decisione o una milestone che non esistono: aggiungi prima la milestone, poi gli step nell'ordine
delle dipendenze. Poi scrivi la sezione `### Sxx — …` dello step nella roadmap. Le opzioni sono nella guida inglese,
sezione "Adding a step, an owner check or a milestone". Un agente lo usa solo se glielo chiedi, in una PR.

## Verifiche

```bash
./aim check baseline:quick   # pochi secondi: selfcheck, contratti AIM-PRO, OpenAPI, valutazione
./aim check baseline         # tutto, circa 8 minuti
./aim check stack            # Keycloak e le app in locale rispondono?
./aim check M3               # la milestone è chiusa?
```

## Commit e PR

I commit e le PR sono tuoi: niente `Co-Authored-By` e niente righe "Generated with". Lo dicono `AGENTS.md`, il
prompt di ogni agente e le skill in `.agents/skills/` (`aim-task`, `aim-orchestrate`, `aim-review`, `aim-triage`).

## Problemi frequenti

| Problema | Soluzione |
| --- | --- |
| `./aim: no such file or directory` | Non sei nella radice del repository: `cd /Users/juridirocco/development/py-prototype` |
| Uno step preso da un agente non compare su `main` | La presa in carico vive sul ramo dello step finché la PR non è unita; `./aim status` lo mostra sotto "In other worktrees" |
| `./aim agent` dice che il runner non c'è | `./aim runners`, poi installa la CLI o usa `./aim prompt` |
| `sandbox-blocked` | La CLI c'è ma la sandbox di un agente non la raggiunge: lancia `./aim agent` dal tuo terminale |
| `… is the owner's action` | È un comando tuo: lancialo dal tuo terminale o aggiungi `--yes` |
