# Outils

Tout est exposé sous forme d'outils (aucun client n'a besoin des resources ou des
prompts) ; les noms commencent par `fds_`, les choix sont des énumérations. Les chemins
sont absolus ou relatifs au
[dossier de travail](install.md#options-et-variables-denvironnement) du serveur.

Ordre habituel : `fds_validate_input` → `fds_summarize_input` → `fds_run_simulation` →
`fds_get_status` jusqu'à la fin du calcul → `fds_read_results` et `fds_read_slice` ;
`fds_compare_results` pour comparer des calculs ; `fds_plot_results` et `fds_plot_slice`
pour les montrer en images ; `fds_check_tenability` pour l'ASET ; `fds_write_report`
pour conclure une étude par un rapport.

## Fichiers d'entrée

| Outil | Rôle |
|---|---|
| `fds_validate_input(path, min_level)` | Vérifie un `.fds` : groupes/paramètres inconnus (référence extraite du source de FDS 6.11.2), `&HEAD`, `&TIME`/`T_END`, `&MESH`, OBST/VENT/DEVC dans les maillages (`MULT` développé), références `SURF_ID`/`MATL_ID`/`PROP_ID`/`CTRL_ID`/`DEVC_ID`/`PART_ID`/`RAMP` non définies, ID en double, D*/dx de chaque feu, cellules mal réparties entre processus MPI (`MESH`/`MPI_PROCESS`). Chaque constat a un niveau (`error`, `warning`, `info`), un code et une ligne ; `min_level` les filtre. |
| `fds_summarize_input(path)` | Maillages, cellules, tailles de maille, durée, feux (HRRPUA × surface → HRR), devices par `QUANTITY`, sorties demandées. |
| `fds_list_files(directory)` | Sous-dossiers, fichiers `.fds` et cas ayant des sorties (par CHID : `out`, `smv`, `hrr`, `devc`) d'un dossier du workspace, listes bornées. |
| `fds_read_input(path, start_line, max_lines)` | Texte d'un fichier `.fds`, 500 lignes au plus à la fois, avec la prochaine ligne à lire. |
| `fds_write_input(path, content, overwrite)` | Crée ou remplace un fichier `.fds` (dossiers manquants créés, version précédente gardée en `NOM.fds.bak`), puis renvoie sa validation ; écrit même avec des erreurs pour pouvoir le corriger. |
| `fds_edit_input(path, group, parameter, value, record_id, line)` | Fixe (nombre, true/false, chaîne, liste de nombres) ou retire un paramètre d'un enregistrement, choisi par son ID, sa ligne ou comme seul enregistrement de son groupe ; le reste du texte est conservé ; renvoie la validation. |
| `fds_build_case(path, title, room, cell_size, fuel, soot_yield, co_yield, t_end, fire, vehicles, openings, devices, slices, meshes, outdoor, wind, domain_margins, detectors, sprinklers, mechanical_vents, jet_fans, …)` | Écrit un fichier d'entrée complet et valide pour un feu dans un local rectangulaire ou en plein air : maillages alignés sur le local avec des nombres de mailles faits de 2, 3 et 5, découpés selon x pour MPI ; brûleur carré calé sur la grille avec un HRRPUA qui donne exactement le HRR ; croissance t² (`slow` à `ultrafast`) ou constante ; ouvertures vers l'extérieur dans les murs, elles aussi calées sur la grille ; capteurs et slices. `vehicles` ajoute des voitures en feu, thermiques ou électriques, avec une courbe publiée de feu de voiture et son HF, plus élevé pour une voiture électrique ([Feux de véhicules](vehicle-fires.md)) ; un cas a un `fire`, des `vehicles` ou les deux. `outdoor` ouvre toutes les limites sauf le sol, `wind` ajoute un `&WIND` (vitesse, direction, profil uniforme ou atmosphérique) et `domain_check` compare la place laissée autour de chaque foyer à des multiples de sa hauteur de flamme, en suggérant un domaine plus grand ([Feux en plein air et vent](outdoor.md)). Dans une pièce, `detectors`, `sprinklers` et `mechanical_vents` (extraction ou amenée d'air, démarrées à un instant ou par un détecteur) ajoutent la protection incendie ([Détection, sprinklers et désenfumage](protection.md)). Pour les parcs de stationnement, une voiture peut s'enflammer quand le flux reçu atteint un seuil, et des `jet_fans` poussent la fumée ([Parcs de stationnement](carpark.md)). Les taux de production (suies, CO) sont obligatoires ([ADR 0016](adr/0016-case-builder.md)). |
| `fds_create_variant(source, path, changes, cell_size_factor, overwrite)` | Copie un fichier `.fds` sous un nouveau nom qui devient le CHID (les sorties ne se mélangent jamais), fixe une liste de paramètres (comme `fds_edit_input`) et multiplie la taille des mailles de chaque maillage par `cell_size_factor` (0,5 : un maillage deux fois plus fin) ; renvoie les modifications, les mailles avant et après, le coût attendu, les obstructions et évents hors de la nouvelle grille, et la validation ([ADR 0017](adr/0017-case-variants.md)). |

Les clients sans accès aux fichiers du serveur (chats web) créent et modifient les cas
avec ces six derniers outils ([ADR 0015](adr/0015-tools-write-input-files.md)). Un
fichier en cours de calcul ou en file d'attente ne peut être ni écrit ni modifié.

Exemple de résumé de `fds_validate_input` :

```text
simple_test.fds: OK - 0 error(s), 0 warning(s), 1 info(s)
[info] line 9 &SURF: fire SURF 'BURNER': HRR ~ 160.0 kW (1000 kW/m2 x 0.16 m2), D* = 0.461 m, dx = 0.1 m, D*/dx = 4.6 (4-10: coarse)
```

## Lancement de FDS

| Outil | Rôle |
|---|---|
| `fds_run_simulation(path, mpi_processes, openmp_threads, restart, t_end, target, wall_time_min)` | Valide le fichier (refusé s'il contient des erreurs), puis lance FDS en arrière-plan dans le dossier du fichier et renvoie un `job_id` (le chemin du fichier) ; quand le serveur fait déjà tourner `FDS_MCP_MAX_JOBS` calculs, le calcul est mis en file d'attente et démarre de lui-même ([Lancer FDS](running-fds.md#file-dattente)). `restart=true` reprend un calcul arrêté à partir de ses fichiers de reprise, `t_end` fixe un nouveau temps de fin ; les deux modifient le fichier d'entrée ([Lancer FDS](running-fds.md#reprendre-un-calcul)). `target="remote"` soumet le calcul au serveur de calcul configuré sur le serveur MCP (Slurm ou SSH), avec `wall_time_min` comme limite de temps ; suivi, arrêt et sorties rapatriées fonctionnent de la même façon ([Lancer FDS](running-fds.md#calculs-distants)). |
| `fds_get_status(job_id)` | `running`, `completed`, `stopped by user`, `failed` ou `not started` ; temps simulé, avancement, temps réel restant estimé (`remaining_wall_s`, d'après la vitesse récente dans `CHID_steps.csv`), pas de temps, CFL, lignes `ERROR`/`WARNING` de `CHID.out` et `CHID.log` ; une fois le calcul fini, `hrr_check` comme dans `fds_read_results`. Suit aussi les calculs lancés hors du serveur. |
| `fds_stop_simulation(job_id)` | Crée `CHID.stop` : FDS s'arrête proprement au pas de temps suivant et écrit un fichier de reprise. Un calcul en file d'attente en est retiré. |

Détails et réglages : [Lancer FDS](running-fds.md).

## Résultats

| Outil | Rôle |
|---|---|
| `fds_read_results(directory, chid, file, column, t_start, t_end, threshold, crossing, …)` | `file` = `all`/`hrr`/`devc` : colonnes, unités, min/max/instant du max/valeur finale, aperçu borné ; avec `column`, une série sur une plage de temps, sous-échantillonnée. Avec `threshold` et `crossing` (`above`/`below`) : premier instant où chaque colonne franchit le seuil, interpolé à partir de toutes les lignes (critères de tenabilité, [ADR 0010](adr/0010-threshold-crossings-in-read-results.md)). La vue d'ensemble ajoute `hrr_check` : HRR moyen obtenu face au HRR prescrit par le fichier d'entrée (HRRPUA x surface, `RAMP_Q`/`TAU_Q`), verdict `as prescribed`/`below`/`above` et ce qu'il faut vérifier, par exemple un feu sous-ventilé ([ADR 0013](adr/0013-hrr-check.md)), et `activations` : les changements d'état que FDS consigne dans `CHID_devc_ctrl_log.csv` (détecteurs, sprinklers, minuteries). |
| `fds_compare_results(inputs, column, t_start, t_end, threshold, crossing, max_points)` | Une colonne (HRR ou un ID de DEVC) de 2 à 4 calculs donnés par leurs fichiers `.fds`, référence en premier : les autres sont interpolés sur les instants de la référence, sur la plage de temps commune. Par calcul max, instant du max, valeur finale, franchissement de seuil optionnel ; pour chaque autre calcul écart absolu maximal et moyen et écart maximal rapporté au pic de la référence ; points alignés bornés. Pour les études de sensibilité au maillage et les variantes ([ADR 0011](adr/0011-comparing-runs.md)). |
| `fds_read_slice(directory, chid, slice_number, t_start, t_end, max_times, point, threshold, crossing)` | Sans `slice_number` : les slices structurées (`&SLCF`) du cas, numérotées, avec grandeur, unité et plan (`y = 0.4 m`). Avec un numéro : minimum, maximum et moyenne de ce plan sur tous les maillages à chaque instant de sortie (liste bornée), extrêmes globaux avec instant et position. Avec un `point` [x, y, z] : la valeur au cours du temps au point de slice le plus proche (sans interpolation ; sur un plan, la coordonnée perpendiculaire est ignorée), avec sa distance, des statistiques et, avec `threshold`, le premier instant où il est franchi. Lit directement `CHID.smv` et `CHID_*.sf`. |
| `fds_plot_results(inputs, columns, t_start, t_end, threshold, crossing)` | Graphique PNG de 1 à 4 colonnes (HRR ou ID de DEVC, même unité) de 1 à 4 calculs donnés par leurs fichiers `.fds`, 8 courbes au plus, avec une ligne de seuil en tirets facultative. Renvoie un résumé JSON (par courbe max, instant du max, valeur finale, premier franchissement) puis l'image, que les clients de chat affichent ([ADR 0018](adr/0018-charts-as-images.md)). |
| `fds_plot_slice(directory, chid, slice_number, time, value_min, value_max)` | Carte PNG en couleurs d'une slice plane à l'instant de sortie le plus proche de `time` (le dernier par défaut), tous les maillages sur une même échelle, fixable par `value_min` et `value_max` (par exemple visibilité de 0 à 30 m). Renvoie un résumé (grandeur, plan, instant tracé, min, max) puis l'image. Les slices volumiques sont refusées. |
| `fds_check_tenability(directory, chid, visibility_m, temperature_c, radiant_flux_kw_m2, fed, fec, irritant_limits_ppm)` | Tenabilité d'un calcul terminé : par critère (visibilité, température des gaz, flux radiatif, FED des gaz asphyxiants CO/HCN/CO2, FEC des gaz irritants HF/HCl/…, ISO 13571) le premier instant où il est atteint à chaque capteur, et l'ASET, le plus précoce. Chaque seuil se change ; le résultat donne les valeurs utilisées, leurs sources, les hypothèses, et les enregistrements à ajouter pour les critères sans capteur ([Tenabilité et ASET](tenability.md)). |
| `fds_effect_distances(directory, chid, thermal_thresholds_kw_m2, toxic_thresholds, sectors, origin)` | Distances d'effets autour d'un feu en plein air : par seuil (thermiques 3, 5, 8 kW/m² par défaut, arrêté du 29 septembre 2005 ; toxiques donnés avec leur durée d'exposition) et par secteur de direction, la plus grande distance où des capteurs cibles l'atteignent, interpolée ; un résumé avec les valeurs et les hypothèses, puis une carte en plan ([Distances d'effets](effects.md)). |
| `fds_write_report(inputs, title, thresholds, tenability, effects)` | Rapport d'étude Markdown avec graphiques PNG pour 1 à 4 calculs (cas principal en premier), écrit dans `CHID_report/` à côté du cas principal : par calcul nombre de mailles, taille des mailles, T_END, HRR de pic prescrit, D*/dx, état et durée de calcul ; contrôles du fichier d'entrée ; courbes du HRR et `hrr_check` ; déclenchements ; courbes et tableaux de 8 capteurs au plus sur tous les calculs, avec premiers instants de franchissement des `thresholds` facultatifs (`column`, `value`, `crossing`) ; critères de tenabilité et ASET de chaque calcul (comme `fds_check_tenability`, seuils changés avec `tenability`, hypothèses imprimées) ; distances d'effets des calculs qui ont des capteurs cibles, avec une carte (comme `fds_effect_distances`, seuils changés avec `effects`) ; cartes des slices planes du cas principal au dernier instant de sortie ; points à vérifier. Renvoie le chemin, les fichiers, un résumé et le texte du rapport ([ADR 0019](adr/0019-study-report.md)). |

## Guide

| Outil | Rôle |
|---|---|
| `fds_get_guide(topic)` | `topic` = `workflow`, `mesh_resolution` (D*/dx, table des tailles de maille), `best_practices`, `common_errors`, `outputs`, `vehicle_fires` (courbe de feu de voiture, HF, sources et limites), `tenability` (critères d'ASET, seuils, formules, hypothèses). Aussi publié en resources `fds://guide/{topic}` pour les clients qui les utilisent. |
