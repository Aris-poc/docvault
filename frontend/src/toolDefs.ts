import {
  ArrowDownUp, FileArchive, FileImage, FileSpreadsheet, FileText, FileType, Fingerprint, Images, KeyRound, Layers,
  LockKeyhole, Minimize2, PenLine, Presentation, RotateCw, ScanText, Scissors, ShieldOff, SquarePen, Stamp, Table,
  Tags, Trash2, UnlockKeyhole, FileCode, type LucideIcon,
} from "lucide-react";
import { t } from "./i18n";

export type Field =
  | { key: string; label: string; type: "text" | "password" | "pages"; placeholder?: string; help?: string; required?: boolean; default?: string }
  | { key: string; label: string; type: "number"; min?: number; max?: number; default?: number; help?: string }
  | { key: string; label: string; type: "select"; options: [string, string][]; default?: string; help?: string }
  | { key: string; label: string; type: "checkbox"; default?: boolean; help?: string }
  | { key: string; label: string; type: "color"; default?: string };

export type ToolDef = {
  id: string;
  label: string;
  desc: string;
  icon: LucideIcon;
  source: "doc" | "docs" | "office" | "images" | "editor";
  fields?: Field[];
  needs?: "office" | "ocr";
  note?: string;
};

export type Category = { id: string; label: string; desc: string; tools: ToolDef[] };

const PERMS: Field[] = [
  { key: "allow_print", label: t("Autoriser l'impression"), type: "checkbox", default: true },
  { key: "allow_copy", label: t("Autoriser la copie du texte"), type: "checkbox", default: false },
  { key: "allow_annotate", label: t("Autoriser les annotations et formulaires"), type: "checkbox", default: false },
  { key: "allow_modify", label: t("Autoriser les modifications"), type: "checkbox", default: false },
];

export const CATEGORIES: Category[] = [
  {
    id: "organiser",
    label: t("Organiser"),
    desc: t("Assembler, découper et remettre de l'ordre dans les pages."),
    tools: [
      { id: "fusionner", label: t("Fusionner"), desc: t("Assembler plusieurs PDF en un seul, dans l'ordre choisi."), icon: Layers, source: "docs" },
      { id: "diviser", label: t("Diviser"), desc: t("Couper un PDF en plusieurs fichiers."), icon: Scissors, source: "doc" },
      { id: "extraire", label: t("Extraire des pages"), desc: t("Créer un PDF avec les pages choisies."), icon: FileText, source: "doc",
        fields: [{ key: "pages", label: t("Pages"), type: "pages", required: true }] },
      { id: "supprimer", label: t("Supprimer des pages"), desc: t("Retirer des pages d'un PDF."), icon: Trash2, source: "doc",
        fields: [{ key: "pages", label: t("Pages à supprimer"), type: "pages", required: true }] },
      { id: "pivoter", label: t("Pivoter"), desc: t("Faire pivoter tout ou partie des pages."), icon: RotateCw, source: "doc" },
      { id: "reorganiser", label: t("Réorganiser"), desc: t("Changer l'ordre des pages par glisser-déposer."), icon: ArrowDownUp, source: "doc" },
    ],
  },
  {
    id: "convertir",
    label: t("Convertir"),
    desc: t("Passer d'un format à l'autre. Les conversions vers PDF utilisent LibreOffice, installé dans le dossier de DocVault."),
    tools: [
      { id: "office_pdf", label: t("Office et HTML vers PDF"), desc: t("Word, Excel, PowerPoint, OpenDocument, RTF, TXT ou HTML vers PDF."), icon: FileType, source: "office", needs: "office",
        fields: [{ key: "merge", label: t("Fusionner les PDF obtenus en un seul"), type: "checkbox", default: false }],
        note: t("Les pages HTML sont converties sans leurs ressources Internet (images distantes, scripts) : rien ne sort du poste.") },
      { id: "images_pdf", label: t("Images vers PDF"), desc: t("JPG, PNG, TIFF… une image par page."), icon: FileImage, source: "images",
        fields: [
          { key: "page_format", label: t("Format des pages"), type: "select", options: [["a4", t("A4 (orientation automatique)")], ["image", t("Taille de l'image")]], default: "a4" },
          { key: "margin_mm", label: t("Marge (mm)"), type: "number", min: 0, max: 50, default: 10 },
        ] },
      { id: "pdf_word", label: t("PDF vers Word"), desc: t("Texte, titres, tableaux et images dans un .docx modifiable."), icon: FileText, source: "doc",
        note: t("Le texte et la structure sont repris ; la mise en page exacte ne l'est pas (un PDF ne mémorise pas la structure du document d'origine).") },
      { id: "pdf_excel", label: t("PDF vers Excel"), desc: t("Les tableaux détectés, une feuille par tableau."), icon: FileSpreadsheet, source: "doc" },
      { id: "pdf_powerpoint", label: t("PDF vers PowerPoint"), desc: t("Une diapositive par page, texte de la page en notes."), icon: Presentation, source: "doc",
        note: t("Chaque page devient une image fidèle sur sa diapositive ; elle n'est pas modifiable comme du texte.") },
      { id: "pdf_images", label: t("PDF vers images"), desc: t("Une image PNG ou JPG par page."), icon: Images, source: "doc",
        fields: [
          { key: "format", label: t("Format"), type: "select", options: [["png", t("PNG (net, plus lourd)")], ["jpg", t("JPG (léger)")]], default: "png" },
          { key: "dpi", label: t("Résolution (ppp)"), type: "select", options: [["72", t("72 – écran")], ["150", t("150 – standard")], ["300", t("300 – impression")]], default: "150" },
          { key: "pages", label: t("Pages (vide = toutes)"), type: "pages" },
        ] },
    ],
  },
  {
    id: "optimiser",
    label: t("Optimiser"),
    desc: t("Alléger un fichier, ou rendre un document scanné lisible par l'ordinateur grâce à la reconnaissance de caractères (OCR)."),
    tools: [
      { id: "compresser", label: t("Compresser"), desc: t("Réduire le poids du PDF en optimisant les images."), icon: Minimize2, source: "doc",
        fields: [{ key: "level", label: t("Niveau"), type: "select", default: "recommandee", options: [
          ["legere", t("Légère – qualité quasi intacte (220 ppp)")], ["recommandee", t("Recommandée – écran et impression bureautique (150 ppp)")], ["forte", t("Forte – envoi par e-mail (100 ppp)")]] }] },
      { id: "ocr", label: t("OCR – rendre un scan interrogeable"), desc: t("Reconnaître le texte des pages scannées : recherche, copier-coller et analyse IA."), icon: ScanText, source: "doc", needs: "ocr",
        fields: [{ key: "all_pages", label: t("Traiter aussi les pages qui ont déjà du texte"), type: "checkbox", default: false }] },
    ],
  },
  {
    id: "securite",
    label: t("Sécurité"),
    desc: t("Protéger, signer et nettoyer vos documents. Les mots de passe et certificats ne sont jamais enregistrés."),
    tools: [
      { id: "proteger", label: t("Protéger par mot de passe"), desc: t("Chiffrement AES-256 : le mot de passe est demandé à l'ouverture."), icon: LockKeyhole, source: "doc",
        fields: [
          { key: "user_password", label: t("Mot de passe d'ouverture"), type: "password", required: true, help: t("4 caractères minimum. Il ne pourra pas être retrouvé : notez-le.") },
          { key: "owner_password", label: t("Mot de passe propriétaire (facultatif)"), type: "password", help: t("Permet de lever les restrictions ci-dessous.") },
          ...PERMS,
        ] },
      { id: "permissions", label: t("Restreindre les droits"), desc: t("Le PDF s'ouvre sans mot de passe, mais l'impression, la copie ou la modification sont bloquées."), icon: KeyRound, source: "doc",
        fields: [{ key: "owner_password", label: t("Mot de passe propriétaire"), type: "password", required: true }, ...PERMS],
        note: t("Ces restrictions sont respectées par les lecteurs PDF courants, mais ne constituent pas un chiffrement fort du contenu.") },
      { id: "deverrouiller", label: t("Déverrouiller"), desc: t("Retirer la protection d'un PDF dont vous connaissez le mot de passe."), icon: UnlockKeyhole, source: "doc",
        fields: [{ key: "password", label: t("Mot de passe du PDF"), type: "password", required: true }] },
      { id: "filigrane", label: t("Filigrane"), desc: t("Ajouter un texte en filigrane (CONFIDENTIEL, BROUILLON…)."), icon: Stamp, source: "doc",
        fields: [
          { key: "text", label: t("Texte"), type: "text", required: true, default: "CONFIDENTIEL" },
          { key: "color", label: t("Couleur"), type: "color", default: "#c8102e" },
          { key: "opacity", label: t("Opacité (%)"), type: "number", min: 5, max: 100, default: 18 },
          { key: "size", label: t("Taille (pt)"), type: "number", min: 10, max: 200, default: 60 },
          { key: "angle", label: t("Angle (°)"), type: "number", min: -90, max: 90, default: 45 },
          { key: "mosaic", label: t("Répéter en mosaïque sur toute la page"), type: "checkbox", default: false },
          { key: "under", label: t("Placer sous le contenu"), type: "checkbox", default: false },
          { key: "pages", label: t("Pages (vide = toutes)"), type: "pages" },
        ] },
      { id: "signature_visuelle", label: t("Signature visuelle"), desc: t("Apposer votre signature manuscrite, dessinée ou importée."), icon: PenLine, source: "doc" },
      { id: "signature_electronique", label: t("Signature électronique"), desc: t("Signature numérique PAdES avec votre certificat (.p12 / .pfx)."), icon: Fingerprint, source: "doc",
        note: t("La signature garantit l'intégrité du document et l'identité du titulaire du certificat. Une signature « qualifiée » au sens eIDAS exige un certificat délivré par un prestataire qualifié. Le certificat et son mot de passe ne sont jamais enregistrés.") },
      { id: "metadonnees", label: t("Modifier les métadonnées"), desc: t("Titre, auteur, sujet, mots-clés."), icon: Tags, source: "doc" },
      { id: "effacer_metadonnees", label: t("Supprimer les métadonnées"), desc: t("Effacer auteur, logiciel, dates et autres informations cachées."), icon: ShieldOff, source: "doc" },
    ],
  },
  {
    id: "editer",
    label: t("Éditer"),
    desc: t("Ajouter du contenu, annoter et mettre en forme, sans modifier le fichier d'origine."),
    tools: [
      { id: "editer", label: t("Éditeur PDF"), desc: t("Texte, images, formes, surlignage, commentaires, numéros de page, en-têtes, recadrage."), icon: SquarePen, source: "editor" },
    ],
  },
  {
    id: "extraire",
    label: t("Extraire"),
    desc: t("Récupérer les tableaux, le texte ou les images d'un PDF."),
    tools: [
      { id: "tableaux_excel", label: t("Tableaux vers Excel"), desc: t("Détecter les tableaux et les exporter en .xlsx."), icon: Table, source: "doc" },
      { id: "tableaux_csv", label: t("Tableaux vers CSV"), desc: t("Un fichier CSV par tableau (séparateur « ; »)."), icon: FileCode, source: "doc" },
      { id: "extraire_texte", label: t("Extraire le texte"), desc: t("Tout le texte, page par page, dans un fichier .txt."), icon: FileText, source: "doc" },
      { id: "extraire_images", label: t("Extraire les images"), desc: t("Récupérer les images contenues dans le PDF."), icon: FileArchive, source: "doc" },
    ],
  },
];

export const ALL_TOOLS = CATEGORIES.flatMap((c) => c.tools);
export const findTool = (id?: string) => ALL_TOOLS.find((x) => x.id === id);
