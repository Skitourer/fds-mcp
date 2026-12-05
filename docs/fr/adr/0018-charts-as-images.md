# ADR 0018 – Graphiques renvoyés sous forme d'images

- Statut : accepté (2026-12)
- Contexte : dans un chat web (Open WebUI, claude.ai), l'utilisateur ne voit pas les
  fichiers de sortie. Les nombres et listes bornées disent au modèle ce qui s'est passé,
  mais un ingénieur vérifie une courbe ou une couche de fumée en la regardant. Open
  WebUI, Claude et VS Code affichent les images qu'un outil renvoie (`ImageContent` de
  MCP) ; les modèles qui ne lisent pas les images reçoivent quand même les nombres.
- Décision : deux outils en lecture seule, `fds_plot_results` (colonnes HRR ou DEVC au
  cours du temps, 1 à 4 calculs, ligne de seuil facultative) et `fds_plot_slice` (carte
  en couleurs d'une slice plane à l'instant de sortie le plus proche de celui demandé,
  tous les maillages sur une même échelle), renvoient un résumé JSON en texte, puis une
  image PNG de 800 × 450 pixels. Ils utilisent matplotlib, dépendance normale (avec
  numpy et pillow, environ 30 Mo installés), par son API objet (`Figure`, sans l'état
  global de `pyplot`, sûr dans un serveur), importée seulement quand un graphique est
  tracé. Le module pur `plots.py` dessine ; `slices.read_plane` extrait le plan.
- Conséquences : `uvx fds-mcp-server` installe davantage, une fois ; les graphiques
  marchent dans tous les clients sans option ; les images ne sont jamais écrites dans
  le dossier de travail (un rapport d'étude, étape suivante, les écrira à côté du cas).
- Rejetées : un extra optionnel `[plots]` (une étape de plus pour l'utilisateur, un
  outil qui peut manquer) ; le SVG (refusé comme image par plusieurs clients) ; un PNG
  dessiné à la main sans bibliothèque (axes et texte sont le travail d'une
  bibliothèque) ; une option `plot` sur `fds_read_results` et `fds_read_slice` (sorties
  mélangées, choix plus difficile pour les petits modèles).
