// Réglages du jeu Subsilence · Vide tes poches
window.SUBSILENCE = {
  // Classement partagé sans compte : chaque score est publié sur ntfy.sh dans ce sujet (gardé 12 h par le serveur).
  // Pour recevoir les scores en notification : app ntfy (iOS / Android) → s'abonner à ce sujet, ou https://ntfy.sh/subsilence-vtp-211g2zmj6i
  ntfyTopic: "subsilence-vtp-211g2zmj6i",
  // Facultatif : URL d'application Web Google Apps Script (finit par /exec) pour garder les scores dans un Google Sheet.
  // Si elle est remplie, elle remplace ntfy (voir README.md).
  scoresUrl: "",
  // Archive automatique (GitHub Actions, toutes les 10 min environ) : garde les scores au-delà de 12 h.
  archiveUrl: "https://raw.githubusercontent.com/tdebondant-prog/subsilence/main/data/scores.json"
};
