# ADR 0015 – Les outils écrivent les fichiers d'entrée

- Statut : accepté (2026-12)
- Contexte : les chats web, y compris ceux hébergés sur le réseau d'une entreprise
  (Open WebUI, LibreChat avec un modèle interne), joignent le serveur en HTTP et n'ont
  pas accès à ses fichiers : ils pouvaient valider et lancer des cas, pas les créer ni
  les modifier.
- Décision : quatre outils. `fds_list_files` (un dossier : sous-dossiers, `.fds`, cas
  par CHID) et `fds_read_input` (500 lignes à la fois) lisent ; `fds_write_input` écrit
  un `.fds` complet et `fds_edit_input` fixe ou retire un paramètre d'un enregistrement
  (par ID, par ligne, ou seul enregistrement de son groupe) via `inputedit.py`. Les
  deux renvoient la validation et écrivent même en cas d'erreurs, pour que le client
  corrige le fichier. Seuls les noms `.fds` acceptés par le lanceur, dans le
  workspace, 1 Mo au plus, fins de ligne LF ; remplacer demande `overwrite=true` et
  garde un `NOM.fds.bak` ; un fichier en cours de calcul ou en file d'attente est
  refusé (un calcul en attente lit son fichier au démarrage).
- Conséquences : 13 outils au lieu de 9 (l'ADR 0003 en demande peu) : gardés car
  chacun est une action simple que les petits modèles appellent de façon fiable. Les
  paramètres indexés (`MATL_ID(1,1)`) se changent en réécrivant le fichier.
- Rejeté : un seul outil `fds_files` avec une action en énumération (plus difficile à
  remplir pour les petits modèles) ; accepter tout type de fichier (seuls les fichiers
  d'entrée sont utiles, les sorties sont lues par les outils de résultats) ; refuser
  d'écrire un fichier avec des erreurs (le client perd son travail et ne peut pas le
  corriger pas à pas).
