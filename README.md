# Subsilence · Vide tes poches

Le jeu de la soirée Subsilence : la bande fuit les vigiles en plein set de Mateba, saute les enceintes, passe sous les abat-jours et vise le meilleur score.

Lien du jeu : https://tdebondant-prog.github.io/subsilence/

## Recevoir les scores dans un Google Sheet

Tant que `config.js` est vide, chaque joueur ne voit que les scores de son téléphone. Pour recevoir tous les scores et afficher le classement de la soirée en direct :

1. Crée un Google Sheet vide, par exemple « Subsilence – scores ».
2. Dans le Sheet : **Extensions → Apps Script**. Efface le code présent, colle tout le contenu de `apps-script.gs`, puis clique sur **Enregistrer**.
3. **Déployer → Nouveau déploiement** → roue dentée → **Application Web**.
   - Exécuter en tant que : **Moi**
   - Qui a accès : **Tout le monde**
4. Clique sur **Déployer** et autorise l'accès à ton compte. Google affiche un avertissement : « Paramètres avancés » → « Accéder au projet ».
5. Copie l'**URL de l'application Web** (elle se termine par `/exec`).
6. Sur GitHub, passe sur la branche **gh-pages** (c'est elle qui est publiée), ouvre `config.js` → crayon ✏️ → colle l'URL entre les guillemets de `scoresUrl` → **Commit changes**. Le jeu se met à jour en une minute environ.

Chaque partie enregistrée ajoute une ligne dans l'onglet **Scores** : date, pseudo, Instagram (facultatif), score, code gagnant, durée, bande, et une colonne **Suspect** qui signale un score impossible au vu de la durée de la partie. Les scores suspects n'apparaissent pas dans le classement public.

## Désigner le gagnant

- Trie l'onglet **Scores** par score décroissant, en ignorant les lignes marquées « oui » dans **Suspect**.
- Le gagnant montre au stand l'écran de fin de partie avec son **code gagnant** : il doit correspondre à la colonne « Code gagnant ».
- S'il est parti, contacte-le via l'Instagram qu'il a laissé.
- Pour une nouvelle soirée, renomme l'onglet **Scores** (par exemple « Scores 28/11 ») : un nouvel onglet vide se crée au premier score.

## Données personnelles

Seuls le pseudo et le score sont publics. L'Instagram, facultatif, n'est visible que dans le Google Sheet et sert uniquement à contacter le gagnant : pensez à effacer ces données après la remise du lot. Les selfies des persos personnalisés restent sur le téléphone du joueur et ne sont jamais envoyés.

## Fichiers

- `index.html` : le jeu (3D avec three.js, son et voix générés dans le navigateur).
- `config.js` : l'URL des scores.
- `apps-script.gs` : le code à coller dans Google Apps Script.
- `three.min.js` : moteur 3D three.js r128 (licence MIT, voir `THREE-LICENSE.txt`).
