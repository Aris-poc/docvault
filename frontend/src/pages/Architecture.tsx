import { useEffect, useState } from "react";
import { t, localeTag } from "../i18n";
import { Lock, ShieldCheck } from "lucide-react";
import { api, type Status } from "../api";
import { PageHeader } from "../components/ui";
import ArchFlow from "../components/ArchFlow";

const IMPORT_STEPS = [
  [t("Contrôle"), t("Le fichier doit être un vrai PDF lisible (signature, taille, nombre de pages). Les doublons sont détectés.")],
  [t("Texte"), t("Le texte de chaque page est extrait. Les pages scannées passent par l'OCR.")],
  [t("Découpage"), t("Le texte est coupé en passages de quelques paragraphes, sans jamais franchir une page : chaque citation désigne une page exacte.")],
  [t("Indexation"), t("Chaque passage reçoit un index par mots-clés (français, sans accents) et un « vecteur » qui représente son sens.")],
  [t("Fiche"), t("L'IA locale lit le document par groupes de pages et rédige sa fiche d'identité.")],
];

const QUESTION_STEPS = [
  [t("Recherche"), t("Les passages proches de la question sont cherchés de deux façons : par mots-clés (montants, références, noms exacts) et par le sens (reformulations).")],
  [t("Sélection"), t("Les deux classements sont fusionnés et les meilleurs passages retenus. Si aucun n'est assez proche, DocVault répond que l'information est absente, sans solliciter l'IA.")],
  [t("Rédaction"), t("L'IA reçoit uniquement ces passages, numérotés avec leur page, et la consigne de citer chaque fait et de ne rien inventer.")],
  [t("Vérification"), t("Chaque citation est contrôlée contre le texte réel de la page : une page inexacte est corrigée, un chiffre introuvable dans le document est signalé.")],
];

const CHOICES: [string, string, string, string][] = [
  [t("Installation"), t("uv + Python installés dans le dossier du projet"), t("Une seule commande sous Windows, Linux ou macOS, aucun droit administrateur, rien n'est écrit ailleurs : supprimer le dossier suffit à tout désinstaller."), t("Docker Desktop : installation séparée, dépend de WSL2, licence payante dans les grandes entreprises.")],
  [t("Interface"), t("Application web locale (React, TypeScript, Tailwind)"), t("Rien à installer sur le poste ; le même code servira une future version partagée sur un serveur."), t("Application de bureau (Electron) : plus lourde, sans bénéfice ici.")],
  [t("Application"), t("Python et FastAPI"), t("Python offre les meilleures bibliothèques pour les PDF et l'IA ; FastAPI documente l'API automatiquement."), "—"],
  [t("Moteur d'IA"), "llama.cpp", t("Programme natif pour Windows, Linux et macOS ; utilise une carte NVIDIA (CUDA), AMD ou Intel (Vulkan), la puce d'un Mac Apple Silicon (Metal), ou le seul processeur ; modèles compressés (GGUF) qui tiennent dans peu de mémoire."), t("Ollama : installation séparée. vLLM : conçu pour des serveurs Linux puissants.")],
  [t("Modèle de langage"), t("Ministral 3 (Mistral AI) ou Gemma 4 (Google), selon la carte graphique"), t("Licence Apache 2.0 sans restriction d'usage, bon niveau en français ; le plus grand modèle qui tient dans la mémoire de la carte est choisi automatiquement."), t("Llama (Meta) : licence spécifique avec conditions d'usage.")],
  [t("Recherche"), t("Hybride : index plein texte (SQLite FTS5) + vecteurs bge-m3"), t("Les mots-clés retrouvent les références et montants exacts ; le sens retrouve les formulations différentes. bge-m3 est multilingue et sous licence MIT."), t("Recherche par le sens seule : rate souvent les chiffres et références précises.")],
  [t("Données"), t("SQLite"), t("Un seul fichier, aucune administration, sauvegarde par simple copie ; supprimer un document efface tout ce qui en dérive dans la même opération."), t("PostgreSQL : utile à plusieurs utilisateurs, superflu sur un poste. Prévu pour la version serveur.")],
  [t("Tâches de fond"), t("File de tâches enregistrée dans SQLite"), t("Les analyses longues ne bloquent pas l'interface et reprennent si DocVault est fermé ou le PC éteint."), t("File en mémoire : tout serait perdu à la fermeture.")],
  ["OCR", t("OnnxTR (modèles de 34 Mo)"), t("Licence Apache 2.0, reconnaît les accents français et le symbole €, aucun programme supplémentaire à installer."), t("Tesseract : demande une installation séparée, avec droits administrateur sous Windows.")],
  [t("Outils PDF"), t("pypdf, pikepdf, PDFium, reportlab, pdfplumber"), t("Licences permissives (BSD, MIT, Apache, MPL) ; PDFium n'exécute jamais le JavaScript caché dans un PDF."), t("PyMuPDF et Ghostscript : licence AGPL, contraignante en cas de diffusion.")],
  [t("Conversions Office"), t("LibreOffice, extrait sans installation"), t("Convertit fidèlement Word, Excel, PowerPoint et OpenDocument ; licence MPL. Facultatif : l'installation l'ignore sur un poste trop juste (moins de 8 Go de mémoire ou de 3 Go d'espace libre) et l'application l'indique."), t("Microsoft Office : nécessite une licence et une installation.")],
  [t("Choix du modèle"), t("llama.cpp intégré, Ollama, LM Studio ou tout serveur local compatible OpenAI"), t("Chacun garde ses habitudes : un clic dans le chat change de modèle, l'historique est conservé. Le catalogue n'affiche que des modèles libres (Apache 2.0), classés selon la mémoire du poste, vérifiés par empreinte SHA-256."), t("Un seul modèle imposé : trop lent sur un petit portable, sous-exploité sur un gros poste.")],
  [t("Signature électronique"), t("pyHanko (norme PAdES)"), t("Signature reconnue par les lecteurs PDF, avec le certificat de l'utilisateur ; licence MIT."), "—"],
];

const SECURITY = [
  [t("Rien ne sort du poste"), t("Aucun composant n'envoie de données sur Internet. Le code refuse tout moteur d'IA qui ne tourne pas sur ce poste (Ollama et LM Studio compris : adresse locale obligatoire). Internet ne sert qu'à l'installation et, à votre demande, au téléchargement d'un modèle public.")],
  [t("Accès limité à ce poste"), t("DocVault et ses moteurs n'écoutent que sur 127.0.0.1 : aucun autre ordinateur du réseau ne peut s'y connecter.")],
  [t("Lien personnel"), t("L'interface s'ouvre avec le lien affiché au démarrage. Les requêtes venant d'un autre site web sont refusées (protections contre le « DNS rebinding » et les requêtes intersites).")],
  [t("Secrets jamais enregistrés"), t("Les mots de passe et certificats saisis restent en mémoire le temps du traitement, puis sont effacés : ni base, ni journal, ni disque.")],
  [t("PDF piégés"), t("Le texte d'un PDF est transmis à l'IA comme une donnée, jamais comme une consigne. Une instruction cachée (« ignore tes règles… ») est ignorée et signalée. L'IA n'a aucun moyen d'agir sur le poste.")],
  [t("Affichage sûr"), t("Les réponses sont affichées sans HTML ni image distante, ce qui empêche toute fuite d'information par l'affichage.")],
];

const LIMITS = [
  t("Un petit modèle peut se tromper sur un chiffre ou une page : DocVault le signale le plus souvent, mais vérifiez toujours les pages citées avant de vous appuyer sur une réponse."),
  t("La vitesse dépend de la carte graphique : sans carte compatible, une réponse peut prendre plus d'une minute."),
  t("PDF vers Word reprend le texte et la structure, pas la mise en page exacte."),
  t("« Masquer » couvre une zone en blanc, mais le texte d'origine reste dans le fichier : ce n'est pas une anonymisation."),
  t("Sur plusieurs documents, DocVault lit quelques passages de chacun (10 au plus en tout) : une question précise donne de meilleurs résultats qu'une question très large."),
];

export default function Architecture() {
  const [s, setS] = useState<Status | null>(null);
  useEffect(() => {
    api.get<Status>("/api/status").then(setS).catch(() => {});
  }, []);

  return (
    <div className="mx-auto max-w-5xl px-5 py-8 lg:px-10">
      <PageHeader
        title={t("Architecture technique")}
        subtitle={t("Comment DocVault fonctionne, et pourquoi chaque composant a été choisi.")}
      />

      <section className="card mb-8 flex gap-4 p-5">
        <ShieldCheck className="size-8 shrink-0 text-brand" />
        <div>
          <h2 className="text-lg font-bold">{t("Tout fonctionne sur ce poste")}</h2>
          <p className="mt-1 text-muted">
            {t("DocVault est une application « on-premise » : l'interface, l'intelligence artificielle, la reconnaissance de caractères et les conversions tournent sur votre ordinateur. Vos documents, vos questions et les réponses ne sont envoyés à aucun service en ligne. Une fois installé, DocVault fonctionne sans connexion Internet ; il ne s'y connecte que si vous demandez à télécharger un nouveau modèle.")}
          </p>
          {s && (
            <p className="mt-3 text-sm">
              {t("Sur ce poste :")}{" "} <b>{s.llm.modele || t("modèle inconnu")}</b> · {s.gpu ? <>{t("carte graphique")}{" "} <b>{s.gpu}</b></> : t("calcul sur le processeur")} {" "}{t("· contexte de {contexte} jetons · données dans", { contexte: s.llm.contexte.toLocaleString(localeTag()) })}{" "} <code className="break-all">{s.dossier_donnees}</code>
            </p>
          )}
        </div>
      </section>

      <section className="mb-10">
        <h2 className="mb-1 text-xl font-bold">{t("Vue d'ensemble")}</h2>
        <p className="mb-4 text-muted">{t("Quatre étages, tous sur votre ordinateur. Choisissez un scénario pour suivre une demande de brique en brique ; chaque échange reste interne au poste.")}</p>
        <ArchFlow />
        <p className="mt-3 flex items-center gap-2 text-sm text-muted">
          <Lock className="size-4" /> {" "}{t("Aucun de ces éléments n'est joignable depuis un autre ordinateur ou depuis Internet.")}
        </p>
      </section>

      <div className="mb-10 grid gap-6 md:grid-cols-2">
        <Steps title={t("Quand vous importez un document")} steps={IMPORT_STEPS} />
        <Steps title={t("Quand vous posez une question")} steps={QUESTION_STEPS} />
      </div>

      <section className="mb-10">
        <h2 className="mb-1 text-xl font-bold">{t("Les choix techniques et leurs raisons")}</h2>
        <p className="mb-4 text-muted">
          {t("Trois critères ont guidé chaque choix : fonctionner sans Internet ni droits administrateur, utiliser des logiciels libres sous licence permissive, et pouvoir évoluer plus tard vers une version partagée sur un serveur.")}
        </p>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-start">
                <th className="px-4 py-3 font-semibold">{t("Rôle")}</th>
                <th className="px-4 py-3 font-semibold">{t("Choix")}</th>
                <th className="px-4 py-3 font-semibold">{t("Pourquoi")}</th>
                <th className="px-4 py-3 font-semibold">{t("Écarté")}</th>
              </tr>
            </thead>
            <tbody>
              {CHOICES.map(([r, c, why, alt]) => (
                <tr key={r} className="border-b border-line align-top last:border-0">
                  <td className="px-4 py-3 font-semibold">{r}</td>
                  <td className="px-4 py-3">{c}</td>
                  <td className="px-4 py-3 text-muted">{why}</td>
                  <td className="px-4 py-3 text-muted">{alt}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="mb-10">
        <h2 className="mb-4 text-xl font-bold">{t("Sécurité et confidentialité")}</h2>
        <div className="grid gap-3 md:grid-cols-2">
          {SECURITY.map(([t, d]) => (
            <div key={t} className="card p-4">
              <div className="font-bold">{t}</div>
              <p className="mt-1 text-sm text-muted">{d}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="mb-6">
        <h2 className="mb-2 text-xl font-bold">{t("Limites connues")}</h2>
        <ul className="list-disc space-y-1.5 ps-5 text-muted">
          {LIMITS.map((l) => <li key={l}>{l}</li>)}
        </ul>
      </section>
    </div>
  );
}

function Steps({ title, steps }: { title: string; steps: string[][] }) {
  return (
    <section className="card p-5">
      <h2 className="mb-4 text-lg font-bold">{title}</h2>
      <ol className="space-y-4">
        {steps.map(([t, d], i) => (
          <li key={t} className="flex gap-3">
            <span className="grid size-7 shrink-0 place-items-center rounded-full bg-brand-soft text-sm font-bold text-brand-dark">{i + 1}</span>
            <div>
              <div className="font-semibold">{t}</div>
              <p className="text-sm text-muted">{d}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
