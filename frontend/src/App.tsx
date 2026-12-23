import { useEffect, useState } from "react";
import { Activity, Cpu, FileText, History, Home as HomeIcon, KeyRound, Menu, Network, SquarePen, Wrench, X } from "lucide-react";
import { api } from "./api";
import Home from "./pages/Home";
import Documents from "./pages/Documents";
import DocumentView from "./pages/DocumentView";
import Tools from "./pages/Tools";
import HistoryPage from "./pages/History";
import StatusPage from "./pages/Status";
import Editor from "./pages/Editor";
import Architecture from "./pages/Architecture";
import Models from "./pages/Models";
import { loadModels } from "./modelsStore";

export type Route = { name: string; id?: string; arg?: string };

function parse(hash: string): Route {
  const [name = "accueil", id, arg] = hash.replace(/^#\/?/, "").split("/");
  return { name: name || "accueil", id, arg };
}

export function go(path: string) {
  window.location.hash = path;
}

const NAV = [
  { name: "accueil", label: "Accueil", icon: HomeIcon },
  { name: "documents", label: "Mes documents", icon: FileText },
  { name: "outils", label: "Outils PDF", icon: Wrench },
  { name: "editeur", label: "Éditeur PDF", icon: SquarePen },
  { name: "modeles", label: "Modèles d'IA", icon: Cpu },
  { name: "historique", label: "Historique", icon: History },
  { name: "etat", label: "État du système", icon: Activity },
  { name: "architecture", label: "Architecture", icon: Network },
];

export default function App() {
  const [version, setVersion] = useState("");
  useEffect(() => {
    api.get<{ version: string }>("/api/capabilities").then((c) => setVersion(c.version)).catch(() => undefined);
  }, []);
  useEffect(() => {
    // préchargement : la page Modèles d'IA et le sélecteur du chat s'affichent sans attente
    const t = setTimeout(() => loadModels().catch(() => undefined), 800);
    return () => clearTimeout(t);
  }, []);

  const [route, setRoute] = useState<Route>(parse(window.location.hash));
  const [auth, setAuth] = useState<boolean | null>(null);
  const [menu, setMenu] = useState(false);

  useEffect(() => {
    const on = () => {
      setRoute(parse(window.location.hash));
      setMenu(false);
    };
    window.addEventListener("hashchange", on);
    const unauth = () => setAuth(false);
    window.addEventListener("docvault:unauthorized", unauth);
    api.get<{ authenticated: boolean }>("/api/session").then((s) => setAuth(s.authenticated)).catch(() => setAuth(false));
    return () => {
      window.removeEventListener("hashchange", on);
      window.removeEventListener("docvault:unauthorized", unauth);
    };
  }, []);

  if (auth === false) {
    return (
      <div className="grid h-full place-items-center p-6">
        <div className="card max-w-md p-8 text-center">
          <KeyRound className="mx-auto mb-3 size-8 text-brand" />
          <h1 className="mb-2 text-xl font-bold">Ouvrez DocVault depuis son lien</h1>
          <p className="text-muted">
            Pour protéger vos documents, DocVault n'accepte que le lien personnel affiché dans la fenêtre où vous l'avez démarré
            (il commence par <code>http://127.0.0.1</code>). Copiez-le dans la barre d'adresse.
          </p>
        </div>
      </div>
    );
  }
  if (auth === null) return null;

  const active = route.name === "document" ? "documents" : route.name;
  let page;
  switch (route.name) {
    case "documents":
      page = <Documents />;
      break;
    case "document":
      page = <DocumentView id={route.id!} initialTab={route.arg} />;
      break;
    case "outils":
      page = <Tools tool={route.id} />;
      break;
    case "editeur":
      page = <Editor id={route.id} />;
      break;
    case "historique":
      page = <HistoryPage />;
      break;
    case "etat":
      page = <StatusPage />;
      break;
    case "modeles":
      page = <Models />;
      break;
    case "architecture":
      page = <Architecture />;
      break;
    default:
      page = <Home />;
  }

  return (
    <div className="flex h-full">
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-60 flex-col bg-ink text-white transition-transform lg:static lg:translate-x-0 ${
          menu ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center gap-2.5 px-5 py-5">
          <img src="/favicon.svg" alt="" className="size-8" />
          <div>
            <div className="text-[17px] font-bold leading-none">DocVault</div>
            <div className="mt-1 text-[11px] text-white/55">IA documentaire on-premise</div>
          </div>
          <button className="ml-auto p-1 lg:hidden" onClick={() => setMenu(false)} aria-label="Fermer le menu">
            <X className="size-5" />
          </button>
        </div>
        <nav className="flex flex-col gap-0.5 px-3">
          {NAV.map((n) => (
            <a
              key={n.name}
              href={`#/${n.name}`}
              className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-[14.5px] font-medium ${
                active === n.name ? "bg-white/12 text-white" : "text-white/70 hover:bg-white/6 hover:text-white"
              }`}
            >
              <n.icon className={`size-[18px] ${active === n.name ? "text-brand" : ""}`} />
              {n.label}
            </a>
          ))}
        </nav>
        <div className="mt-auto px-5 py-4 text-[11.5px] leading-snug text-white/45">
          Vos documents, questions et réponses restent sur ce poste. Internet ne sert qu'à télécharger un modèle, à votre demande.
          <br />
          <span className="text-white/35" title="Version installée">DocVault {version}</span>
        </div>
      </aside>
      {menu && <div className="fixed inset-0 z-20 bg-black/40 lg:hidden" onClick={() => setMenu(false)} />}
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="sticky top-0 z-10 flex items-center gap-3 border-b border-line bg-white px-4 py-3 lg:hidden">
          <button onClick={() => setMenu(true)} aria-label="Ouvrir le menu">
            <Menu className="size-6" />
          </button>
          <span className="font-bold">DocVault</span>
        </div>
        {page}
      </main>
    </div>
  );
}
