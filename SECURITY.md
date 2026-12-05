# Sicurezza

## Segnalare una vulnerabilità

Non aprire una issue pubblica. Usa la segnalazione privata di GitHub: scheda **Security** del
repository → **Report a vulnerability**
([link diretto](https://github.com/lucabnt/agente-trova-casa/security/advisories/new)).

Nella segnalazione descrivi il problema e come riprodurlo. **Non allegare email vere, token,
segreti o dati della tua ricerca**: se serve un'email di esempio, passala prima da
`agente-casa sanifica` e controlla il risultato.

Il progetto è mantenuto nel tempo libero: la risposta arriva appena possibile, di solito entro
qualche giorno. Le correzioni vanno nella versione successiva e nel [CHANGELOG](CHANGELOG.md),
con le istruzioni per la tua copia privata.

## Cosa rientra

- Il codice in `src/agente_casa/` (parser, sanificatore, Gmail, Telegram, punteggio).
- I workflow in `.github/workflows/` e i permessi che usano.
- Le istruzioni per l'agente (`AGENTS.md`, `routine/`), se permettono a un contenuto esterno di
  far compiere all'agente azioni non richieste.
- Il sanificatore e il controllo dei dati personali (`sanifica.py`, `privacy.py`): un dato
  personale che passa negli esempi ripuliti è una vulnerabilità.

Non rientrano i portali immobiliari, Gmail, Telegram, GitHub e cron-job.org: i loro problemi
vanno segnalati a loro.

## Come è protetto il progetto

- **Nessun server e nessun dato centrale.** Ognuno usa la sua copia privata; `sync.yml` e
  `notify.yml` non girano in un repository pubblico, e `ci.yml` fallisce se nel repository
  pubblico compaiono dati di una ricerca.
- **Permessi minimi.** Gmail in sola lettura (`gmail.readonly`); i workflow chiedono
  `contents: read`, tranne `sync.yml` che scrive `data/`. Le azioni dei workflow sono fissate
  all'hash del commit e Dependabot le aggiorna.
- **Segreti solo nei segreti di GitHub e in `.env`**, ignorato da git. L'agente non li conosce.
- **Nessun invio a terzi.** Il codice non manda messaggi ad agenzie o ad altre persone; l'unica
  eccezione sono le notifiche Telegram facoltative, verso la sola chat configurata. I comandi da
  Telegram si accettano solo da quella chat.
- **Esempi di test ripuliti.** Le email di esempio passano dal sanificatore e
  `tests/test_privacy.py` le controlla a ogni CI.

## Se un segreto finisce dove non deve

1. Revocalo subito: permesso Google da https://myaccount.google.com/permissions (poi
   `agente-casa gmail-token`), token del bot da @BotFather (`/revoke`), token GitHub dalle
   impostazioni dell'account.
2. Aggiorna i segreti della copia privata (Settings → Secrets and variables → Actions).
3. Se il segreto è stato committato, toglierlo con un nuovo commit non basta: resta nella storia.
   Revocarlo è la cosa che conta.
