# Routine pianificate

I file di questa cartella sono i prompt delle esecuzioni pianificate dell'agente.

| File | Quando | Cosa produce |
|------|--------|--------------|
| `giornaliera.md` | 07:00, 13:00, 19:00 | dossier e bozze degli immobili nuovi o ribassati, `report/AAAA-MM-GG.md` (su Telegram una volta al giorno) |
| `settimanale.md` | domenica | `report/settimana-AAAA-Wnn.md`, proposte sui criteri |

## Dove farle girare

- **Routine di Claude Code in cloud (consigliato).** Girano anche a PC spento, su una copia di
  questo repository, e possono fare commit o aprire una pull request. Si creano dall'app web di
  Claude Code o con il comando `/schedule` in una sessione aperta su questo repository; come prompt
  scrivi: "Esegui le istruzioni di `routine/giornaliera.md` e fai push su `main`" (senza l'ultima
  parte i report restano su un branch finché non li unisci). Controlla nell'app quante esecuzioni
  al giorno permette il tuo piano.
- **Task pianificati dell'app desktop.** Stesso prompt, ma girano solo con il PC acceso e l'app
  aperta: vanno bene come riserva.
- **Progetto Claude su claude.ai.** Collega questo repository con il connettore GitHub per fare
  domande sui dati o preparare bozze insieme. Non esegue nulla da solo.

Le routine vanno create sulla **tua copia privata**, non sul repository pubblico, che non ha dati.
Prima serve l'accesso di Claude alla copia privata (app GitHub di Claude): i passi sono nella
[guida alla configurazione](../docs/guida-configurazione.md#7-lagente), passo 7.
Non conoscono i segreti di Gmail: leggono solo i file che `sync.yml` ha già scritto.
