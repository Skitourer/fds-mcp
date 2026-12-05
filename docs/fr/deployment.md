# Déploiement

fds-mcp fonctionne avec tout client MCP. L'endroit où il tourne dépend du chat que les
utilisateurs ont le droit d'utiliser et de l'endroit où leurs données d'étude peuvent
aller.

## Choisir un profil

| Profil | Les utilisateurs discutent dans | fds-mcp et FDS tournent sur | Quand |
|---|---|---|---|
| 1. Poste de travail | un client MCP sur leur PC (Claude Code, VS Code, Cursor, Gemini CLI…) | le même PC, en stdio | un ingénieur, un client autorisé par l'entreprise ; voir [Installation et configuration](install.md) |
| 2. Serveur interne | un chat web auto-hébergé (Open WebUI) avec un modèle hébergé par l'entreprise | un serveur du réseau de l'entreprise | les chats web publics sont interdits, ou plusieurs ingénieurs partagent un serveur |
| 3. Connecteur public | claude.ai, ChatGPT | un serveur joignable depuis Internet | pas encore pris en charge : ces connecteurs exigent OAuth, fds-mcp n'a qu'un [jeton](http.md) statique |

La suite de cette page décrit le profil 2. Il a été testé avec Open WebUI 0.13 et
Ollama sur une seule machine, avec des modèles Mistral (`ministral-3:14b`,
`mistral-small3.2`) qui ont mené une étude entière (construire un cas, le lancer,
raffiner le maillage, comparer) sans erreur d'outil.

## Serveur interne

```mermaid
flowchart LR
    browser[Navigateur de l'ingénieur] -- HTTPS --> proxy[Proxy inverse]
    proxy --> webui[Open WebUI]
    webui -- "HTTP 127.0.0.1, jeton" --> mcp[fds-mcp]
    webui --> llm[Serveur de modèles de l'entreprise]
    mcp --> fds[FDS + MPI]
    mcp --> ws[(Dossier de travail)]
```

Open WebUI appelle fds-mcp depuis son propre serveur : faire tourner les deux sur le
même serveur Linux garde fds-mcp sur `127.0.0.1`, jamais exposé au réseau. Seul Open
WebUI est publié, derrière le proxy inverse HTTPS de l'entreprise.

### 1. FDS et fds-mcp

Sur le serveur, avec un utilisateur dédié qui n'est pas root (par exemple `fds`) :

1. Installer FDS depuis le [paquet du NIST](https://pages.nist.gov/fds-smv/downloads.html)
   et [uv](https://docs.astral.sh/uv/).
2. Créer le dossier de travail, qui contient les cas (par exemple `/srv/fds/cases`),
   accessible en écriture à `fds`. Le partager en lecture seule aux ingénieurs (SMB,
   NFS) pour qu'ils ouvrent sorties, graphiques et rapports avec leurs outils habituels.
3. Créer le fichier du jeton `/etc/fds-mcp.env`, lisible par `fds` seulement
   (`chmod 600`) :

    ```bash
    FDS_MCP_TOKEN=<sortie de : python3 -c "import secrets; print(secrets.token_urlsafe(32))">
    FDS_MCP_MAX_JOBS=2
    ```

4. Créer un script de démarrage `/opt/fds-mcp/start.sh` (exécutable). Il charge
   l'environnement de FDS, comme `fdsinit` sous Windows, pour que FDS et Intel MPI
   trouvent leurs bibliothèques :

    ```bash
    #!/usr/bin/env bash
    set -euo pipefail
    source /home/fds/FDS/FDS6/bin/FDS6VARS.sh   # chemin de votre installation de FDS
    exec uvx fds-mcp-server@<version> --http --host 127.0.0.1 --port 8765 \
        --workspace /srv/fds/cases
    ```

    Fixer la version (`@0.17.0` par exemple) et la mettre à jour volontairement.

5. Le lancer comme service systemd, `/etc/systemd/system/fds-mcp.service` :

    ```ini
    [Unit]
    Description=fds-mcp (MCP server for FDS)
    After=network.target

    [Service]
    User=fds
    EnvironmentFile=/etc/fds-mcp.env
    ExecStart=/opt/fds-mcp/start.sh
    Restart=on-failure

    [Install]
    WantedBy=multi-user.target
    ```

    Puis `sudo systemctl enable --now fds-mcp`. `FDS_MCP_MAX_JOBS` limite le nombre de
    calculs FDS lancés en même temps ; les autres attendent dans la file.

### 2. Open WebUI

Installer Open WebUI sur le même serveur (`uv tool install --python 3.12 open-webui`,
puis `open-webui serve` ; avec Docker, utiliser `--network=host` pour que le conteneur
atteigne fds-mcp sur `127.0.0.1`). Garder ses comptes utilisateurs (le défaut), ou le
relier à l'annuaire de l'entreprise (LDAP, OIDC).

Le configurer par des variables d'environnement, qui résistent aux redémarrages et aux
mises à jour :

| Variable | Valeur | Pourquoi |
|---|---|---|
| `TOOL_SERVER_CONNECTIONS` | voir ci-dessous | branche fds-mcp au démarrage |
| `OPENAI_API_BASE_URL`, `OPENAI_API_KEY` | l'API de modèles de l'entreprise (compatible OpenAI : vLLM, une passerelle…) | le modèle ; ou `OLLAMA_BASE_URL` pour un serveur Ollama |
| `HF_HUB_OFFLINE` | `1` | sans accès Internet, le démarrage bloque en téléchargeant un modèle d'embeddings |
| `RAG_EMBEDDING_ENGINE`, `RAG_EMBEDDING_MODEL` | un modèle d'embeddings du serveur de modèles de l'entreprise (`ollama` ou `openai`) | remplace celui qui serait téléchargé |

`TOOL_SERVER_CONNECTIONS` est une liste JSON ; `key` est le jeton de fds-mcp, `info.id`
le nom sous lequel les outils sont regroupés :

```json
[{"type": "mcp", "url": "http://127.0.0.1:8765/mcp", "path": "",
  "auth_type": "bearer", "key": "<FDS_MCP_TOKEN>", "config": {"enable": true},
  "info": {"id": "fds", "name": "FDS", "description": "Fire Dynamics Simulator"}}]
```

Un administrateur peut aussi ajouter cette connexion dans les réglages
d'administration (serveurs d'outils, type MCP, Streamable HTTP, authentification
Bearer). Avec `ENABLE_PERSISTENT_CONFIG=False`, une telle connexion est perdue à chaque
redémarrage : préférer la variable.

### 3. Un préréglage de modèle pour FDS

Dans Workspace, Models, créer un modèle à partir du modèle de l'entreprise :

- **System prompt**, par exemple : « Tu es l'assistant d'un ingénieur sécurité incendie
  qui utilise FDS. Utilise les outils FDS pour agir ; ne devine pas un résultat que les
  outils peuvent donner. Réponds en français. » ;
- **Tools** : cocher le serveur d'outils FDS ;
- **Advanced Params** : Function Calling `Native` ; température vers 0,15 ; avec Ollama,
  `num_ctx` de 32768 ou plus.

Puis vérifier dans un chat : « Liste les fichiers du dossier de travail » doit appeler
`fds_list_files`.

## Pièges connus

- **Contexte trop petit** : avec le contexte par défaut d'Ollama (`num_ctx` 2048),
  l'invite est coupée et le modèle ne voit pas la liste des outils : il appelle le
  mauvais outil, ou aucun. Les descriptions des outils demandent à elles seules
  plusieurs milliers de jetons.
- **Noms des outils** : Open WebUI les préfixe par l'identifiant du serveur
  (`fds_fds_list_files`) ; c'est normal, les descriptions ne changent pas.
- **Petits modèles** : des modèles d'environ 14 milliards de paramètres mènent une
  étude, mais lisent les résultats des outils avec moins de recul (par exemple un
  avertissement de maillage grossier). Préférer le plus gros modèle que le serveur peut
  héberger, et lire les « Points to check » de `fds_write_report`.
- **Fichiers** : les utilisateurs du chat web ne peuvent pas télécharger depuis le
  dossier de travail ; leur donner le dossier partagé de l'étape 1, ou demander au
  modèle les graphiques et les rapports dans le chat.
- **Serveur Windows** : le premier calcul parallèle ouvre des fenêtres du pare-feu
  Windows pour Intel MPI ([Lancer FDS](running-fds.md)).

## Sécurité

- fds-mcp n'écoute que sur `127.0.0.1`, avec la protection contre le DNS rebinding du
  SDK MCP ; le jeton est dans un fichier lisible par le seul utilisateur du service, et
  jamais dans un chat. Si fds-mcp doit tourner sur une autre machine, le placer derrière
  un proxy inverse HTTPS qui envoie `Host: 127.0.0.1:8765` en amont (le SDK refuse les
  autres noms d'hôte sur l'adresse locale).
- Chaque outil est confiné au dossier de travail, et aucun outil n'exécute une commande
  choisie par le client ([Transport HTTP et sécurité](http.md)). L'utilisateur du
  service n'a besoin d'aucun autre droit d'écriture.
- Avec un modèle hébergé par l'entreprise, aucune donnée d'étude ne quitte le réseau de
  l'entreprise : le navigateur parle à Open WebUI, Open WebUI à fds-mcp et au serveur de
  modèles.
- Les calculs FDS utilisent les processeurs du serveur : dimensionner
  `FDS_MCP_MAX_JOBS` pour la machine (chaque calcul peut utiliser plusieurs processus
  MPI ; le serveur refuse un calcul qui demande plus de processeurs qu'il n'en a).
