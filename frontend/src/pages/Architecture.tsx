import { useEffect, useState } from "react";
import { ArrowDown, Lock, ShieldCheck } from "lucide-react";
import { api, type Status } from "../api";
import { PageHeader } from "../components/ui";

const LAYERS: { name: string; items: { t: string; d: string; key?: boolean }[] }[] = [
  { name: "Votre navigateur", items: [{ t: "Interface DocVault", d: "React · s'ouvre à l'adresse 127.0.0.1, rien à installer" }] },
  {
    name: "Application",
    items: [
      { t: "API DocVault", d: "Python · FastAPI · n'écoute que sur ce poste", key: true },
      { t: "File de tâches", d: "analyses, résumés et outils en arrière-plan, avec reprise" },
    ],
  },
  {
    name: "Moteurs locaux",
    items: [
      { t: "Modèle de langage", d: "llama.cpp · rédige réponses et résumés", key: true },
      { t: "Recherche sémantique", d: "bge-m3 · trouve les passages par le sens" },
      { t: "OCR", d: "OnnxTR · lit les documents scannés" },
      { t: "Conversions", d: "LibreOffice · Word, Excel, PowerPoint → PDF" },
      { t: "Outils PDF", d: "pypdf, pikepdf, PDFium, pyHanko" },
    ],
  },
  {
    name: "Données",
    items: [
      { t: "Base SQLite", d: "documents, texte, index, conversations, journal", key: true },
      { t: "Dossier data", d: "vos PDF et les fichiers produits" },
    ],
  },
];

const IMPORT_STEPS = [
  ["Contrôle", "Le fichier doit être un vrai PDF lisible (signature, taille, nombre de pages). Les doublons sont détectés."],
  ["Texte", "Le texte de chaque page est extrait. Les pages scannées passent par l'OCR."],
  ["Découpage", "Le texte est coupé en passages de quelques paragraphes, sans jamais franchir une page : chaque citation désigne une page exacte."],
  ["Indexation", "Chaque passage reçoit un index par mots-clés (français, sans accents) et un « vecteur » qui représente son sens."],
  ["Fiche", "L'IA locale lit le document par groupes de pages et rédige sa fiche d'identité."],
];

const QUESTION_STEPS = [
  ["Recherche", "Les passages proches de la question sont cherchés de deux façons : par mots-clés (montants, références, noms exacts) et par le sens (reformulations)."],
  ["Sélection", "Les deux classements sont fusionnés et les meilleurs passages retenus. Si aucun n'est assez proche, DocVault répond que l'information est absente, sans solliciter l'IA."],
  ["Rédaction", "L'IA reçoit uniquement ces passages, numérotés avec leur page, et la consigne de citer chaque fait et de ne rien inventer."],
  ["Vérification", "Chaque citation est contrôlée contre le texte réel de la page : une page inexacte est corrigée, un chiffre introuvable dans le document est signalé."],
];

const CHOICES: [string, string, string, string][] = [
  ["Installation", "uv + Python installés dans le dossier du projet", "Une seule commande sous Windows, Linux ou macOS, aucun droit administrateur, rien n'est écrit ailleurs : supprimer le dossier suffit à tout désinstaller.", "Docker Desktop : installation séparée, dépend de WSL2, licence payante dans les grandes entreprises."],
  ["Interface", "Application web locale (React, TypeScript, Tailwind)", "Rien à installer sur le poste ; le même code servira une future version partagée sur un serveur.", "Application de bureau (Electron) : plus lourde, sans bénéfice ici."],
  ["Application", "Python et FastAPI", "Python offre les meilleures bibliothèques pour les PDF et l'IA ; FastAPI documente l'API automatiquement.", "—"],
  ["Moteur d'IA", "llama.cpp", "Programme natif pour Windows, Linux et macOS ; utilise une carte NVIDIA (CUDA), AMD ou Intel (Vulkan), la puce d'un Mac Apple Silicon (Metal), ou le seul processeur ; modèles compressés (GGUF) qui tiennent dans peu de mémoire.", "Ollama : installation séparée. vLLM : conçu pour des serveurs Linux puissants."],
  ["Modèle de langage", "Ministral 3 (Mistral AI) ou Gemma 4 (Google), selon la carte graphique", "Licence Apache 2.0 sans restriction d'usage, bon niveau en français ; le plus grand modèle qui tient dans la mémoire de la carte est choisi automatiquement.", "Llama (Meta) : licence spécifique avec conditions d'usage."],
  ["Recherche", "Hybride : index plein texte (SQLite FTS5) + vecteurs bge-m3", "Les mots-clés retrouvent les références et montants exacts ; le sens retrouve les formulations différentes. bge-m3 est multilingue et sous licence MIT.", "Recherche par le sens seule : rate souvent les chiffres et références précises."],
  ["Données", "SQLite", "Un seul fichier, aucune administration, sauvegarde par simple copie ; supprimer un document efface tout ce qui en dérive dans la même opération.", "PostgreSQL : utile à plusieurs utilisateurs, superflu sur un poste. Prévu pour la version serveur."],
  ["Tâches de fond", "File de tâches enregistrée dans SQLite", "Les analyses longues ne bloquent pas l'interface et reprennent si DocVault est fermé ou le PC éteint.", "File en mémoire : tout serait perdu à la fermeture."],
  ["OCR", "OnnxTR (modèles de 34 Mo)", "Licence Apache 2.0, reconnaît les accents français et le symbole €, aucun programme supplémentaire à installer.", "Tesseract : demande une installation séparée, avec droits administrateur sous Windows."],
  ["Outils PDF", "pypdf, pikepdf, PDFium, reportlab, pdfplumber", "Licences permissives (BSD, MIT, Apache, MPL) ; PDFium n'exécute jamais le JavaScript caché dans un PDF.", "PyMuPDF et Ghostscript : licence AGPL, contraignante en cas de diffusion."],
  ["Conversions Office", "LibreOffice, extrait sans installation", "Convertit fidèlement Word, Excel, PowerPoint et OpenDocument ; licence MPL. Facultatif : l'installation l'ignore sur un poste trop juste (moins de 8 Go de mémoire ou de 3 Go d'espace libre) et l'application l'indique.", "Microsoft Office : nécessite une licence et une installation."],
  ["Choix du modèle", "llama.cpp intégré, Ollama, LM Studio ou tout serveur local compatible OpenAI", "Chacun garde ses habitudes : un clic dans le chat change de modèle, l'historique est conservé. Le catalogue n'affiche que des modèles libres (Apache 2.0), classés selon la mémoire du poste, vérifiés par empreinte SHA-256.", "Un seul modèle imposé : trop lent sur un petit portable, sous-exploité sur un gros poste."],
  ["Signature électronique", "pyHanko (norme PAdES)", "Signature reconnue par les lecteurs PDF, avec le certificat de l'utilisateur ; licence MIT.", "—"],
];

const SECURITY = [
  ["Rien ne sort du poste", "Aucun composant n'envoie de données sur Internet. Le code refuse tout moteur d'IA qui ne tourne pas sur ce poste (Ollama et LM Studio compris : adresse locale obligatoire). Internet ne sert qu'à l'installation et, à votre demande, au téléchargement d'un modèle public."],
  ["Accès limité à ce poste", "DocVault et ses moteurs n'écoutent que sur 127.0.0.1 : aucun autre ordinateur du réseau ne peut s'y connecter."],
  ["Lien personnel", "L'interface s'ouvre avec le lien affiché au démarrage. Les requêtes venant d'un autre site web sont refusées (protections contre le « DNS rebinding » et les requêtes intersites)."],
  ["Secrets jamais enregistrés", "Les mots de passe et certificats saisis restent en mémoire le temps du traitement, puis sont effacés : ni base, ni journal, ni disque."],
  ["PDF piégés", "Le texte d'un PDF est transmis à l'IA comme une donnée, jamais comme une consigne. Une instruction cachée (« ignore tes règles… ») est ignorée et signalée. L'IA n'a aucun moyen d'agir sur le poste."],
  ["Affichage sûr", "Les réponses sont affichées sans HTML ni image distante, ce qui empêche toute fuite d'information par l'affichage."],
];

const LIMITS = [
  "Un petit modèle peut se tromper sur un chiffre ou une page : DocVault le signale le plus souvent, mais vérifiez toujours les pages citées avant de vous appuyer sur une réponse.",
  "La vitesse dépend de la carte graphique : sans carte compatible, une réponse peut prendre plus d'une minute.",
  "PDF vers Word reprend le texte et la structure, pas la mise en page exacte.",
  "« Masquer » couvre une zone en blanc, mais le texte d'origine reste dans le fichier : ce n'est pas une anonymisation.",
  "Les questions portent sur un document à la fois ; l'interrogation de plusieurs documents ensemble est prévue dans une version suivante.",
];

export default function Architecture() {
  const [s, setS] = useState<Status | null>(null);
  useEffect(() => {
    api.get<Status>("/api/status").then(setS).catch(() => {});
  }, []);

  return (
    <div className="mx-auto max-w-5xl px-5 py-8 lg:px-10">
      <PageHeader
        title="Architecture technique"
        subtitle="Comment DocVault fonctionne, et pourquoi chaque composant a été choisi."
      />

      <section className="card mb-8 flex gap-4 p-5">
        <ShieldCheck className="size-8 shrink-0 text-brand" />
        <div>
          <h2 className="text-lg font-bold">Tout fonctionne sur ce poste</h2>
          <p className="mt-1 text-muted">
            DocVault est une application « on-premise » : l'interface, l'intelligence artificielle, la reconnaissance de caractères et les
            conversions tournent sur votre ordinateur. Vos documents, vos questions et les réponses ne sont envoyés à aucun service en ligne.
            Une fois installé, DocVault fonctionne sans connexion Internet ; il ne s'y connecte que si vous demandez à télécharger un nouveau modèle.
          </p>
          {s && (
            <p className="mt-3 text-sm">
              Sur ce poste : <b>{s.llm.modele || "modèle inconnu"}</b> · {s.gpu ? <>carte graphique <b>{s.gpu}</b></> : "calcul sur le processeur"} ·
              contexte de {s.llm.contexte.toLocaleString("fr-FR")} jetons · données dans <code className="break-all">{s.dossier_donnees}</code>
            </p>
          )}
        </div>
      </section>

      <section className="mb-10">
        <h2 className="mb-1 text-xl font-bold">Vue d'ensemble</h2>
        <p className="mb-4 text-muted">Quatre étages, tous sur votre ordinateur. Les flèches représentent des échanges internes au poste.</p>
        <div className="space-y-2">
          {LAYERS.map((l, i) => (
            <div key={l.name}>
              {i > 0 && <ArrowDown className="mx-auto mb-2 size-5 text-brand" aria-hidden />}
              <div className="grid gap-3 sm:grid-cols-[150px_minmax(0,1fr)]">
                <div className="pt-2 text-sm font-bold">{l.name}</div>
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                  {l.items.map((it) => (
                    <div key={it.t} className={`rounded-lg border p-3 ${it.key ? "border-ink bg-ink text-white" : "border-line bg-white"}`}>
                      <div className="font-semibold">{it.t}</div>
                      <div className={`text-sm ${it.key ? "text-white/70" : "text-muted"}`}>{it.d}</div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          ))}
        </div>
        <p className="mt-3 flex items-center gap-2 text-sm text-muted">
          <Lock className="size-4" /> Aucun de ces éléments n'est joignable depuis un autre ordinateur ou depuis Internet.
        </p>
      </section>

      <div className="mb-10 grid gap-6 md:grid-cols-2">
        <Steps title="Quand vous importez un document" steps={IMPORT_STEPS} />
        <Steps title="Quand vous posez une question" steps={QUESTION_STEPS} />
      </div>

      <section className="mb-10">
        <h2 className="mb-1 text-xl font-bold">Les choix techniques et leurs raisons</h2>
        <p className="mb-4 text-muted">
          Trois critères ont guidé chaque choix : fonctionner sans Internet ni droits administrateur, utiliser des logiciels libres sous licence
          permissive, et pouvoir évoluer plus tard vers une version partagée sur un serveur.
        </p>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-left">
                <th className="px-4 py-3 font-semibold">Rôle</th>
                <th className="px-4 py-3 font-semibold">Choix</th>
                <th className="px-4 py-3 font-semibold">Pourquoi</th>
                <th className="px-4 py-3 font-semibold">Écarté</th>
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
        <h2 className="mb-4 text-xl font-bold">Sécurité et confidentialité</h2>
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
        <h2 className="mb-2 text-xl font-bold">Limites connues</h2>
        <ul className="list-disc space-y-1.5 pl-5 text-muted">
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
