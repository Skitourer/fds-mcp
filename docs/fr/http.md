# Transport HTTP et sécurité

## Lancer le serveur HTTP

=== "bash"

    ```bash
    export FDS_MCP_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
    uvx fds-mcp-server --http --workspace /chemin/vers/cas          # http://127.0.0.1:8000/mcp
    ```

=== "PowerShell"

    ```powershell
    $env:FDS_MCP_TOKEN = python -c "import secrets; print(secrets.token_urlsafe(32))"
    uvx fds-mcp-server --http --workspace C:\FDS\cas
    ```

Les clients se connectent à `http://<hôte>:<port>/mcp` avec
`Authorization: Bearer <jeton>` ([configuration des clients](install.md#configuration-des-clients)).

## Modèle de sécurité

- Chaque requête doit porter `Authorization: Bearer <FDS_MCP_TOKEN>` (16 caractères
  minimum, comparaison à temps constant) ; sans jeton, le serveur refuse de démarrer.
- Tout chemin doit se résoudre dans le dossier de travail (par défaut le dossier
  courant) ; `..` et les liens symboliques qui en sortent sont refusés ; les réponses
  donnent les chemins relatifs à ce dossier.
- Aucun outil n'exécute de commande choisie par le client : `fds_run_simulation` ne
  lance que les programmes FDS (et `mpiexec`) configurés sur le serveur, sans shell, sur
  un fichier `.fds` du dossier de travail. Il refuse les entrées qui feraient exécuter
  du texte par un shell à FDS (`&DUMP RESULTS_DIR`, passé sans guillemets à
  `mkdir -p` par FDS), lire des fichiers hors du dossier de travail (`&CATF`), ou les
  noms de fichier contenant des caractères spéciaux du shell ; FDS ne reçoit pas
  `FDS_MCP_TOKEN`.
- Les seuls fichiers que les outils écrivent sont les fichiers d'entrée `.fds`
  (`fds_write_input`, `fds_edit_input`, `fds_build_case`, `fds_create_variant`, et `fds_run_simulation` pour
  `restart`/`t_end`) et leur `NOM.fds.bak`, dans le dossier de travail, 1 Mo au plus
  chacun ; un fichier en cours de calcul ou en file d'attente n'est pas modifié ; un
  lien placé sous le nom de la sauvegarde est remplacé, pas suivi.
  `fds_write_report` écrit `report.md` et des fichiers PNG dans `CHID_report/` ; un
  calcul distant écrit `CHID.job.sh`, `CHID.remote.json` et les sorties rapatriées,
  à côté du fichier d'entrée.
- Les calculs distants n'atteignent que l'hôte défini par `FDS_MCP_REMOTE_HOST`, avec
  le client OpenSSH du système en mode batch (clés, jamais de mot de passe) ; les
  valeurs placées dans les commandes distantes sont validées et protégées
  ([Lancer FDS](running-fds.md#calculs-distants)).
- Le serveur écoute sur `127.0.0.1` par défaut, avec la protection contre le DNS
  rebinding du SDK MCP ; pour l'exposer sur un réseau, le placer derrière un reverse
  proxy HTTPS.

Faire tourner fds-mcp pour une équipe sur un serveur de l'entreprise, avec un chat web
auto-hébergé : voir [Déploiement](deployment.md).

Conception : [ADR 0003](adr/0003-client-neutral-tools-and-http.md),
[ADR 0007](adr/0007-running-fds-from-the-server.md),
[ADR 0015](adr/0015-tools-write-input-files.md).
