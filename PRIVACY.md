# Informativa sulla privacy

agente-casa è un programma che ognuno installa e usa per conto proprio, nella sua copia privata
del repository. Non c'è un servizio centrale: nessun dato arriva agli autori del progetto.

## Cosa legge

Con il tuo consenso, dato una volta con `agente-casa gmail-token`, il programma legge le email di
avviso dei portali immobiliari nell'etichetta `casa/avvisi` dell'account Gmail che scegli. Il
permesso richiesto è `gmail.readonly`: il programma può solo leggere, e non può inviare, spostare,
etichettare o cancellare email.

## Dove finiscono i dati

- Gli annunci estratti dalle email si salvano nella cartella `data/` della tua copia privata.
- Le credenziali stanno in `.env` sul tuo computer e, se usi il workflow automatico, nei segreti
  del tuo repository GitHub.
- Se attivi le notifiche Telegram, i riassunti vanno solo alla chat che configuri tu.
  Se attivi `link_email`, i messaggi contengono anche il link personale delle email di
  Immobiliare.it: passa dai server di Telegram e non si salva nel repository.
- Se fai avviare il workflow da cron-job.org, quel servizio conosce il token GitHub che gli dai e
  il nome della tua copia, ma non riceve email né annunci.

Il programma non vende, non condivide e non usa i dati per altri scopi.

## Come revocare l'accesso

Puoi togliere il permesso in qualsiasi momento da https://myaccount.google.com/permissions e
cancellare la tua copia del repository.

## Contatti

Per domande generali apri una issue sul repository pubblico del progetto, senza dati personali.
Per una questione che riguarda i tuoi dati, o un dato personale finito dove non deve, scrivi in
privato con la segnalazione privata di GitHub
([Security → Report a vulnerability](https://github.com/lucabnt/agente-trova-casa/security/advisories/new)),
come spiegato in [SECURITY.md](SECURITY.md).
