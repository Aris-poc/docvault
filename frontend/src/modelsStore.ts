import { useCallback, useEffect, useState } from "react";
import { api, type ModelsInfo } from "./api";

/**
 * Inventaire des modèles partagé entre le sélecteur du chat et la page Modèles d'IA.
 * La dernière liste connue s'affiche tout de suite ; une mise à jour se fait en arrière-plan.
 */
let cache: ModelsInfo | null = null;
let inflight: Promise<ModelsInfo> | null = null;
const listeners = new Set<(i: ModelsInfo) => void>();

let seq = 0;

/**
 * Recharge l'inventaire. Deux appels rapprochés partagent la même requête ; une fois la réponse reçue,
 * l'appel suivant en refait une (sinon la liste resterait figée sur la première réponse).
 * Après une action (téléchargement, suppression…), `after` force une requête neuve.
 */
export function loadModels(fresh = false, after = false): Promise<ModelsInfo> {
  if (inflight && !fresh && !after) return inflight;
  const id = ++seq;
  const req = api
    .get<ModelsInfo>(`/api/models${fresh ? "?fresh=1" : ""}`)
    .then((info) => {
      if (id === seq || !cache) {
        // une réponse plus ancienne ne remplace jamais une plus récente
        cache = info;
        listeners.forEach((l) => l(info));
      }
      return info;
    })
    .finally(() => {
      if (inflight === req) inflight = null;
    });
  inflight = req;
  return req;
}

export function useModels(autoload = true) {
  const [info, setInfo] = useState<ModelsInfo | null>(cache);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    listeners.add(setInfo);
    if (autoload) loadModels().catch((e) => setError((e as Error).message));
    return () => {
      listeners.delete(setInfo);
    };
  }, [autoload]);
  const refresh = useCallback(
    (fresh = false, after = false) => loadModels(fresh, after).catch((e) => setError((e as Error).message)),
    [],
  );
  return { info, error, refresh };
}
