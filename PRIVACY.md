# Informativa sulla privacy

agente-casa è un programma che ognuno installa e usa per conto proprio, nella sua copia privata
del repository. Non c'è un servizio centrale: nessun dato arriva agli autori del progetto.

## Cosa legge

Con il tuo consenso, dato una volta con `agente-casa gmail-token`, il programma legge le email di
avviso dei portali immobiliari nell'etichetta `casa/avvisi` dell'account Gmail che scegli. Il
permesso richiesto è `gmail.modify`, pensato per spostare in futuro le email già elaborate; oggi
il codice fa solo richieste di lettura e non invia, cancella o modifica email.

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

Per domande apri una issue sul repository pubblico del progetto.
