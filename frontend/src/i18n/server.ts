import { getLang, t } from "./index";

/**
 * Messages écrits par le serveur (progression, erreurs) : ils arrivent en français. On les traduit ici phrase par
 * phrase, d'après ces modèles ({x} = partie variable). Une phrase inconnue reste en français.
 */
export const SERVER_MESSAGES = [
  // progression des analyses et des outils
  "Indexation sémantique {done}/{total}",
  "environ {n} min restantes",
  "en pause pendant une réponse",
  "Lecture des pages {a} à {b}",
  "Rédaction",
  "Traitement",
  "Enregistrement",
  "Conversion de {nom}",
  "Recherche de tableaux, page {i} sur {n}",
  "Page {i} sur {n}",
  "Diapositive {i} sur {n}",
  "Reconnaissance du texte, page {p}",
  "Reconnaissance du texte, page {i} sur {n}",
  "Images de la page {i} sur {n}",
  "Vérification de l'empreinte SHA-256…",
  "{etat} — {a} Go sur {b} Go",
  "{n} page(s) scannée(s) lue(s) par reconnaissance de caractères (OCR) : vérifiez les chiffres importants.",
  "{n} page(s) sans texte lisible n'ont pas été analysées.",
  // erreurs d'analyse
  "Le moteur d'IA ne répondait pas pendant l'analyse.",
  "Le moteur de recherche sémantique ne répondait pas.",
  "Relancez l'analyse ({detail}).",
  "Aucun texte détecté, même par reconnaissance de caractères.",
  "Vérifiez que le document contient bien du texte lisible.",
  "Aucun texte trouvé : ce PDF semble scanné.",
  "Lancez d'abord l'OCR.",
  "Le texte du document n'est pas encore extrait.",
  "Le texte du document est en cours d'extraction : réessayez dans un instant.",
  // erreurs de l'API
  "Analysez d'abord le document.",
  "Aucune question à reprendre.",
  "Ce PDF est protégé par un mot de passe : déverrouillez-le d'abord.",
  "Ce PDF est protégé par un mot de passe : déverrouillez-le d'abord (outil « Déverrouiller »).",
  "Ce serveur fournit le modèle utilisé actuellement : changez de modèle d'abord.",
  "Certificat invalide (fichier .p12 ou .pfx attendu).",
  "Cette conversation porte sur un seul document.",
  "Chemin refusé.",
  "Choisissez au moins un document.",
  "Conversation introuvable.",
  "Conversion inconnue.",
  "Conversion indisponible : LibreOffice n'est pas installé sur ce poste.",
  "Les autres outils fonctionnent normalement.",
  "Document introuvable.",
  "Espace disque insuffisant : il reste {n} Go.",
  "Libérez de la place (au moins 2 Go) avant d'importer.",
  "Espace disque insuffisant : il faut {a} libres, il reste {b}.",
  "Fichiers trop volumineux (limite {n} Mo).",
  "Format non pris en charge : {nom}",
  "Fournisseur inconnu.",
  "Modèle introuvable.",
  "Page inexistante.",
  "Pages illisibles (document protégé ?).",
  "Question trop longue (4 000 caractères maximum).",
  "Question vide.",
  "Rien à régénérer.",
  "Résultat indisponible.",
  "Seul un résultat PDF peut être ajouté.",
  "Seuls les serveurs ajoutés à la main peuvent être retirés.",
  "Texte non disponible (document non analysé).",
  "Type de résumé inconnu.",
  "Type de résumé inconnu : {nom}",
  "Tâche introuvable.",
  "Téléchargement introuvable.",
  "{n} documents au plus par conversation.",
  // outils PDF
  "Ajoutez au moins une image.",
  "Aucun port local libre trouvé.",
  "Aucun tableau détecté dans ce document.",
  "(Pour un PDF scanné, lancez d'abord l'OCR.)",
  "Aucune image exploitable trouvée dans ce PDF.",
  "Aucune plage valide.",
  "Certificat illisible ou mot de passe du certificat incorrect.",
  "Choisissez un mot de passe d'au moins 4 caractères.",
  "Choisissez un mot de passe propriétaire d'au moins 4 caractères.",
  "Choisissez une division : toutes les N pages, ou des plages.",
  "Couleur invalide : {v}",
  "Déverrouillez le PDF avant de le signer.",
  "Image illisible : {nom}",
  "Image illisible.",
  "Image invalide.",
  "Image trop lourde (8 Mo maximum).",
  "Impossible de supprimer toutes les pages du document.",
  "Indiquez au moins une page (ex. : 1-3, 5).",
  "Indiquez le texte du filigrane.",
  "L'angle doit valoir 90, 180 ou 270 degrés.",
  "La conversion a pris trop de temps (plus de 5 minutes).",
  "La page {p} n'existe pas.",
  "La page {p} n'existe pas (le document a {n} pages).",
  "Le nombre de pages par fichier doit être au moins 1.",
  "Le nouvel ordre doit contenir chaque page exactement une fois.",
  "Les modèles OCR ne sont pas installés.",
  "LibreOffice n'a pas pu convertir ce fichier.",
  "LibreOffice n'est pas installé : relancez setup.cmd pour l'ajouter.",
  "Mot de passe incorrect.",
  "Niveau de compression inconnu.",
  "Plage invalide : {v}",
  "Sélectionnez au moins deux documents à fusionner.",
  "Trop d'éléments en une fois.",
  "Valeur non comprise : « {v} ».",
  "Zone de recadrage trop petite.",
  "Élément inconnu : {v}",
  // modèles d'IA
  "C'est le modèle utilisé actuellement : choisissez-en un autre avant de le supprimer.",
  "Ce fournisseur ne permet pas le téléchargement.",
  "Ce modèle est déjà installé.",
  "Ce modèle n'est pas installé.",
  "Ce modèle n'est pas installé dans {nom}.",
  "L'adresse doit commencer par http://",
  "Le fichier téléchargé est corrompu (empreinte incorrecte).",
  "Relancez le téléchargement.",
  "Le modèle de recherche sémantique ne peut pas être supprimé.",
  "Modèle inconnu du catalogue.",
  "Nom de modèle Ollama invalide (ex. : ministral-3:3b).",
  "Nom de modèle invalide.",
  "Ollama ne répond pas.",
  "Lancez-le, puis réessayez.",
  "{nom} ne répond pas sur {url}.",
  "Supprimez ce modèle depuis {nom}.",
  "Téléchargement annulé.",
  "Il reprendra où il s'est arrêté si vous le relancez.",
  "Téléchargement refusé par le serveur ({code}).",
  "Un changement de modèle est déjà en cours.",
  "Vérification annulée.",
  "Aucun modèle n'est sélectionné.",
  "le modèle {nom} est en cours de chargement, réessayez dans un instant.",
  "{nom} injoignable : {detail}",
  "Erreur du modèle ({code}) : {detail}",
  "Serveur d'embeddings injoignable : {detail}",
  "le modèle n'a renvoyé aucun texte (réponse interrompue).",
  "Réessayez.",
  // états des tâches (page État du système)
  "en attente",
  "en cours",
  "termine",
  "erreur",
  "annule",
];

const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const COMPILED = SERVER_MESSAGES.map((tpl) => {
  const names: string[] = [];
  const re = new RegExp(
    "^" + tpl.split(/(\{\w+\})/).map((part) => {
      const m = part.match(/^\{(\w+)\}$/);
      if (m) {
        names.push(m[1]);
        return "(.+?)";
      }
      return esc(part);
    }).join("") + "$",
  );
  return { tpl, re, names };
});

function one(piece: string): string {
  const s = piece.trim();
  if (!s) return piece;
  for (const c of COMPILED) {
    const m = s.match(c.re);
    if (m) return t(c.tpl, Object.fromEntries(c.names.map((n, i) => [n, m[i + 1]])));
  }
  return s;
}

/** Traduit un message du serveur (rien à faire en français). */
export function tb(msg?: string | null): string {
  if (!msg) return msg ?? "";
  if (getLang() === "fr") return msg;
  const whole = one(msg);
  if (whole !== msg.trim()) return whole;
  // sinon : segments « a — b », puis phrase par phrase
  return msg
    .split(" — ")
    .map((seg) => {
      const w = one(seg);
      if (w !== seg.trim()) return w;
      return seg
        .split(/(?<=[.!?)»])\s+(?=[A-ZÀ-ÖØ-Þ«(0-9])/)
        .map(one)
        .join(" ");
    })
    .join(" — ");
}
