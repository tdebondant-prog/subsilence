# Subsilence · Vide tes poches

Le jeu de la soirée Subsilence : la bande fuit les vigiles en plein set de Mateba, saute les enceintes, passe sous les abat-jours et vise le meilleur score.

- Lien du jeu : https://tdebondant-prog.github.io/subsilence/
- Page orga (scores, codes, export CSV) : https://tdebondant-prog.github.io/subsilence/#orga

La page est publiée depuis la branche **gh-pages**.

## Les scores de la soirée

À la fin d'une partie, le joueur entre son pseudo et clique sur **Enregistrer mon score**. Il obtient un **code gagnant** de 5 caractères et voit son rang. Le classement de la soirée s'affiche en direct dans le jeu, pour tout le monde.

Les scores passent par **ntfy.sh**, un service gratuit qui ne demande aucun compte. Le sujet est indiqué dans `config.js`.

- **Recevoir chaque score en notification :** installe l'app **ntfy** (iOS ou Android), touche **+** et abonne-toi au sujet de `config.js`. Tu peux aussi ouvrir `https://ntfy.sh/<sujet>` dans un navigateur.
- **Voir et exporter tous les scores :** ouvre la page orga (lien ci-dessus) → **Télécharger le CSV**.
- **Attention : ntfy.sh garde les scores 12 h.** Télécharge le CSV à la fin de la soirée.
- Le service gratuit limite le nombre d'envois par connexion. Si beaucoup de joueurs partagent le même Wi-Fi, certains envois peuvent échouer : le score reste alors sur le téléphone, et le joueur peut réessayer en 4G.

## Désigner le gagnant

1. Ouvre la page orga : elle classe les scores. Les lignes barrées sont des scores impossibles au vu de la durée de la partie et ne comptent pas.
2. Le gagnant montre au stand l'écran de fin de partie avec son pseudo, son score et son code gagnant, qui doivent correspondre à la page orga.

Le sujet ntfy figure dans le code public du jeu : une personne qui fouille le code pourrait envoyer un faux score. Le filtre des scores impossibles et la vérification de l'écran au stand servent à ça.

## Option : garder les scores dans un Google Sheet

Pour des scores privés et conservés sans limite de durée (avec en plus un champ @Instagram facultatif pour contacter le gagnant) :

1. Crée un Google Sheet → **Extensions → Apps Script** → colle tout `apps-script.gs` → **Enregistrer**.
2. **Déployer → Nouveau déploiement → Application Web** : « Exécuter en tant que : Moi », « Qui a accès : Tout le monde » → **Déployer** → autorise l'accès.
3. Copie l'URL qui finit par `/exec` et colle-la dans `scoresUrl` de `config.js`, sur la branche **gh-pages**. Elle remplace alors ntfy.

## Données personnelles

En mode ntfy, seuls le pseudo, le score, la durée et le code sont envoyés. Ces données sont lisibles par toute personne qui connaît le sujet, et ntfy.sh les efface au bout de 12 h. Les selfies des persos personnalisés restent sur le téléphone du joueur et ne sont jamais envoyés.

## Fichiers

- `index.html` : le jeu (3D avec three.js, son et voix générés dans le navigateur).
- `config.js` : le sujet ntfy et, en option, l'URL Google Sheet.
- `apps-script.gs` : le code facultatif pour Google Apps Script.
- `three.min.js` : moteur 3D three.js r128 (licence MIT, voir `THREE-LICENSE.txt`).
