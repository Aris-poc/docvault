import { useEffect, useState } from "react";
import { Activity, Cpu, FileText, History, Home as HomeIcon, KeyRound, Menu, MessagesSquare, Network, SquarePen, Wrench, X } from "lucide-react";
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
import Assistant from "./pages/Assistant";
import LangMenu from "./components/LangMenu";
import { loadModels } from "./modelsStore";
import { t } from "./i18n";
import { tj } from "./i18n/rich";

export type Route = { name: string; id?: string; arg?: string };

function parse(hash: string): Route {
  const [name = "accueil", id, arg] = hash.replace(/^#\/?/, "").split("/");
  return { name: name || "accueil", id, arg };
}

export function go(path: string) {
  window.location.hash = path;
}

const NAV = [
  {
    group: t("Vos documents"),
    items: [
      { name: "accueil", label: t("Accueil"), icon: HomeIcon },
      { name: "documents", label: t("Mes documents"), icon: FileText },
      { name: "assistant", label: t("Croiser des documents"), icon: MessagesSquare },
      { name: "outils", label: t("Outils PDF"), icon: Wrench },
      { name: "editeur", label: t("Éditeur PDF"), icon: SquarePen },
    ],
  },
  {
    group: t("Ce poste"),
    items: [
      { name: "modeles", label: t("Modèles d'IA"), icon: Cpu },
      { name: "historique", label: t("Historique"), icon: History },
      { name: "etat", label: t("État du système"), icon: Activity },
      { name: "architecture", label: t("Architecture"), icon: Network },
    ],
  },
];

export default function App() {
  const [version, setVersion] = useState("");
  useEffect(() => {
    api.get<{ version: string }>("/api/capabilities").then((c) => setVersion(c.version)).catch(() => undefined);
  }, []);
  useEffect(() => {
    // préchargement : la page Modèles d'IA et le sélecteur du chat s'affichent sans attente
    const timer = setTimeout(() => loadModels().catch(() => undefined), 800);
    return () => clearTimeout(timer);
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
          <h1 className="mb-2 text-xl font-bold">{t("Ouvrez DocVault depuis son lien")}</h1>
          <p className="text-muted">
            {tj("Pour protéger vos documents, DocVault n'accepte que le lien personnel affiché dans la fenêtre où vous l'avez démarré (il commence par {url}). Copiez-le dans la barre d'adresse.", { url: <code>http://127.0.0.1</code> })}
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
    case "assistant":
      page = (
        <div className="h-[calc(100%-49px)] lg:h-full">
          <Assistant id={route.id} arg={route.arg} />
        </div>
      );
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
        className={`fixed inset-y-0 start-0 z-30 flex w-60 flex-col bg-ink text-white transition-transform lg:static lg:translate-x-0 lg:rtl:translate-x-0 ${
          menu ? "translate-x-0" : "-translate-x-full rtl:translate-x-full"
        }`}
      >
        <div className="flex items-center gap-3 px-5 pb-6 pt-6">
          <img src="/favicon.svg" alt="" className="size-9" />
          <div>
            <div className="text-[18px] font-bold leading-none tracking-tight">{t("DocVault")}</div>
            <div className="mt-1 text-[11.5px] text-white/55">{t("IA documentaire sur ce poste")}</div>
          </div>
          <button className="ms-auto p-1 lg:hidden" onClick={() => setMenu(false)} aria-label={t("Fermer le menu")}>
            <X className="size-5" />
          </button>
        </div>
        <nav className="flex flex-col gap-5 px-3" aria-label={t("Navigation principale")}>
          {NAV.map((g) => (
            <div key={g.group}>
              <div className="px-3 pb-1.5 text-[11.5px] font-semibold text-white/40">{g.group}</div>
              <div className="flex flex-col gap-0.5">
                {g.items.map((n) => {
                  const on = active === n.name;
                  return (
                    <a
                      key={n.name}
                      href={`#/${n.name}`}
                      onClick={() => setMenu(false)}
                      aria-current={on ? "page" : undefined}
                      className={`relative flex items-center gap-3 rounded-lg px-3 py-2 text-[14px] font-medium ${
                        on ? "bg-white/10 text-white" : "text-white/68 hover:bg-white/5 hover:text-white"
                      }`}
                    >
                      {on && <span className="absolute inset-y-1.5 -start-3 w-1 rounded-e bg-[#4fd1c0]" aria-hidden />}
                      <n.icon className={`size-[17px] ${on ? "text-[#4fd1c0]" : ""}`} />
                      {n.label}
                    </a>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>
        <div className="mt-auto" />
        <LangMenu />
        <div className="mx-3 mb-4 rounded-xl bg-white/5 px-3.5 py-3 text-[11.5px] leading-snug text-white/55">
          <div className="mb-1 flex items-center gap-1.5 font-semibold text-white/80">
            <span className="size-1.5 rounded-full bg-[#4fd1c0]" aria-hidden /> {" "}{t("Hors ligne par conception")}
          </div>
          {t("Vos documents, questions et réponses restent sur ce poste. Internet ne sert qu'à télécharger un modèle, à votre demande.")}
          <div className="mt-2 text-white/35" title={t("Version installée")}>{t("DocVault {version}", { version })}</div>
        </div>
      </aside>
      {menu && <div className="fixed inset-0 z-20 bg-black/40 lg:hidden" onClick={() => setMenu(false)} />}
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="sticky top-0 z-10 flex items-center gap-3 border-b border-line bg-white px-4 py-3 lg:hidden">
          <button onClick={() => setMenu(true)} aria-label={t("Ouvrir le menu")}>
            <Menu className="size-6" />
          </button>
          <span className="font-bold">{t("DocVault")}</span>
        </div>
        {page}
      </main>
    </div>
  );
}
