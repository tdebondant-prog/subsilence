# Montage vidéo de la soirée Subsilence

Un reel vertical de 80 s environ (1080×1920, 30 i/s) monté à partir des vidéos de la soirée. Les coupes tombent sur le temps d'un morceau raw minimal / micro house, et chaque DJ a son passage à l'écran avec son nom.

## 1. Envoyer les vidéos depuis le téléphone

Page de dépôt : https://claude.ai/artifact/2BARJB6K2WszS9sRZkN1EC (privée, ouverte avec le compte Claude qui l'a créée).

- Sur le Samsung, ouvre le lien **dans Chrome**, pas dans l'app Claude : l'app ne transmet pas plusieurs fichiers à la fois. Reste en Wi-Fi, téléphone branché et écran allumé.
- Touche **Choisir dans Mes fichiers**, ouvre DCIM puis Camera, et touche **Tout**. La page ignore les photos et décoche les vidéos prises hors de la soirée : elle lit l'heure dans le nom du fichier Samsung (`20261128_231500.mp4`). Tu peux aussi passer par la galerie, par groupes d'une trentaine : chaque groupe s'ajoute à la liste.
- Remplis le **line-up avec les horaires**. Chaque vidéo est alors rattachée au DJ qui jouait à ce moment-là.
- Touche **Envoyer**. Les vidéos partent en qualité d'origine, en morceaux de 19 Mio. Si la connexion coupe, rouvre la page et choisis à nouveau les mêmes vidéos : celles déjà parties ne sont pas renvoyées.
- La page garde 1 Go à la fois. Quand ce lot est plein, Claude récupère les vidéos et libère la place, puis tu touches de nouveau **Envoyer**.

## 2. Ce que fait Claude ensuite

1. Il exporte la base de la page (collection `clips` et document `brief/main`) dans `build/manifest.json` et `build/brief.json`, puis télécharge les morceaux dans `chunks/`.
2. `python3 assemble.py build/manifest.json chunks/ footage/` recolle chaque vidéo et vérifie sa taille.
3. `python3 analyze.py footage/ build/` note chaque vidéo, à 8 images par seconde :
   - netteté, tremblé, mouvement, lumière ;
   - centre d'intérêt, pour recadrer en vertical ;
   - niveau sonore.

   Le script produit aussi des planches contact (`build/sheets/`).
4. Claude regarde les planches et écrit `build/tags.json` : qui est aux platines, plans de foule, détails, plans forts, vidéos à écarter.
5. `python3 edit.py ... --plan-only` calcule la liste des plans (`*.edl.json`) et un storyboard. Ensuite, le même script sans `--plan-only` fait le rendu.

```bash
./setup.sh                                   # bibliothèques Python + polices
python3 compose_track.py --out build/track.wav --preset reel
python3 edit.py --analysis build/analysis.json --footage footage \
  --music build/track.wav --grid build/track.grid.json \
  --brief build/brief.json --tags build/tags.json \
  --out build/subsilence_reel.mp4
```

Sorties :

| Fichier | Usage |
| --- | --- |
| `subsilence_reel.mp4` | master haute qualité, à poster sur Instagram |
| `subsilence_reel_partage.mp4` | version légère (≈ 65 Mo) pour WhatsApp ou mail |
| `subsilence_reel_couverture.jpg` | couverture du reel |
| `subsilence_reel.storyboard.jpg` | un plan par vignette, pour relire le montage |

`--format 16x9` donne une version paysage pour YouTube ou un écran. Les vidéos verticales y sont posées sur un fond flouté.

## Le montage

Le montage suit la structure du morceau, à 126 BPM, sur 40 mesures :

| Section | Mesures | Montage |
| --- | --- | --- |
| intro | 4 | plans longs ralentis, presque noir et blanc, logo subsilence, ambiance du club étouffée |
| groove | 8 | flash, une coupe par mesure puis par demi-mesure, nom du premier DJ |
| main | 8 | coupes tous les deux temps, saccades en fin de phrase |
| break | 4 | coupure au noir, ralenti noir et blanc, puis les coupes accélèrent avec la montée |
| peak | 12 | flash et secousse au drop, une coupe par temps, saccades, zooms, frange chromatique |
| outro | 4 | ralenti, la couleur s'en va, carton de fin avec le line-up et les remerciements |

Les DJ ont chacun un chapitre, dans l'ordre de la nuit. Leur nom s'écrit à l'écran au début du chapitre, avec les horaires de leur set.

Le plan choisi pour chaque coupe dépend de plusieurs critères :

- la qualité du passage (net, stable, bien exposé) ;
- le DJ du chapitre ;
- la proximité avec le moment de la nuit visé ;
- la variété : la même vidéo n'est pas reprise deux fois de suite, et le même passage n'est jamais réutilisé.

L'étalonnage reprend les couleurs de la soirée : noirs chauds, hautes lumières ambrées, néon rouge pour le logo. Il ajoute un grain argentique léger et un vignettage. L'exposition est égalisée d'un plan à l'autre.

Les flashs sont limités à trois dans tout le montage, pour rester confortables à regarder.

## La musique

- **original** (par défaut) : `compose_track.py` compose un morceau raw minimal / micro house à 126 BPM. Il comprend un kick rond, des charleys shufflées, un rimshot, des micro-percussions, une basse roulante, des stabs dub avec delay et une nappe sur le break. Tout est synthétisé, sans sample : le morceau est libre de droits et Instagram ne coupera pas le son.
- **rominimal** : `compose_rominimal.py` compose une variante à 124 BPM, plus hypnotique, dans l'esprit de la minimale roumaine : kick rond, shuffle marqué, congas et rimshots en contretemps, clics en polyrythmie, basse qui glisse, voix hachées, accord dub à long écho, break sans montée.
- **deep** : `compose_deep.py`, deep minimal house à 125 BPM dans l'esprit des productions groovy et soignées citées en référence (Traumer), sans reprendre de morceau existant : kick punchy, claps sur 2 et 4, basse rebondissante en octaves, accords de piano électrique syncopés (la m9 / fa maj9). C'est le son retenu pour le montage du 28/11.
- **dj** : un morceau envoyé depuis la page. `edit.py --music morceau.wav` (sans `--grid`) estime le tempo et choisit l'extrait le plus dense. À faire seulement avec l'accord du DJ.
- **live** : le son des vidéos elles-mêmes, possible mais souvent saturé en club.

## Fichiers

- `compose_track.py` : le morceau original et sa grille rythmique.
- `compose_rominimal.py` : la variante rominimal (124 BPM).
- `compose_deep.py` : la variante deep minimal house (125 BPM).
- `assemble.py` : recolle les vidéos envoyées en morceaux.
- `analyze.py` : analyse des vidéos et planches contact.
- `edit.py` : choix des plans, étalonnage, titres et rendu.
- `make_test_clips.py` : fausses vidéos de soirée pour tester la chaîne sans les vraies.
- `setup.sh` : installation (numpy, scipy, opencv, pillow ; polices Comfortaa, Inter et Space Mono sous licence OFL, via npm).
