# Subsilence, samedi 28 novembre 2026

48 vidéos filmées entre 13:16 et 17:28, envoyées depuis la page de dépôt.

- `tags.json` : ce que montre chaque vidéo (platines, foule, détails), les plans forts, les passages gâchés à exclure et les sections où la placer.
- `brief.json` : réglages de la page de dépôt : line-up Ilie, Mateba, Nicu, avec les horaires déduits des vidéos ; seuls les noms s'affichent à l'écran.
- `montage_v6.edl.json` : la liste des 81 plans de la version 6 (son deep minimal house, carton de fin réduit au logo), réutilisable telle quelle :

```bash
python3 edit.py --edl soirees/2026-11-28/montage_v6.edl.json --analysis x \
  --footage footage --music build/track_deep.wav --carton logo --out build/v6/subsilence_reel.mp4
```

Les vidéos elles-mêmes ne sont pas dans le dépôt : elles se récupèrent depuis la page de dépôt (voir `../../README.md`).
