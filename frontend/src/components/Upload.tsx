import { useEffect, useRef, useState } from "react";
import { FileUp, Loader2 } from "lucide-react";
import { api, upload, type UploadResult } from "../api";
import { localeTag, t } from "../i18n";

type Props = {
  analyze: boolean;
  multiple?: boolean;
  compact?: boolean;
  onDone: (results: UploadResult[]) => void;
};

let LIMITS = { mo: 400, pages: 4000 };

export default function Upload({ analyze, multiple = true, compact = false, onDone }: Props) {
  const [limits, setLimits] = useState(LIMITS);
  useEffect(() => {
    api.get<{ max_upload_mb: number; max_pages: number }>("/api/capabilities")
      .then((c) => { LIMITS = { mo: c.max_upload_mb, pages: c.max_pages }; setLimits(LIMITS); })
      .catch(() => undefined);
  }, []);
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [errors, setErrors] = useState<UploadResult[]>([]);

  async function send(list: FileList | null) {
    if (!list || !list.length) return;
    const files = Array.from(list);
    setBusy(true);
    setErrors([]);
    setProgress(0);
    try {
      const res = await upload(files, analyze, setProgress);
      setErrors(res.filter((r) => r.error));
      onDone(res);
    } catch (e) {
      setErrors([{ name: t("Envoi"), error: (e as Error).message }]);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <div>
      <div
        role="button"
        tabIndex={0}
        onClick={() => !busy && input.current?.click()}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          send(e.dataTransfer.files);
        }}
        className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed text-center transition-colors ${
          compact ? "gap-1 px-4 py-5" : "gap-2 px-6 py-10"
        } ${over ? "border-brand bg-brand-soft" : "border-line bg-white hover:border-brand/50"}`}
      >
        {busy ? <Loader2 className="size-7 animate-spin text-brand" /> : <FileUp className="size-7 text-brand" />}
        <div className="font-semibold">
          {busy ? t("Envoi… {p} %", { p: Math.round(progress * 100) }) : multiple ? t("Déposez vos PDF ici") : t("Déposez un PDF ici")}
        </div>
        {!busy && <div className="text-sm text-muted">{t("ou cliquez pour parcourir · PDF jusqu'à {mo} Mo et {pages} pages", { mo: limits.mo, pages: limits.pages.toLocaleString(localeTag()) })}</div>}
        <input ref={input} type="file" accept="application/pdf,.pdf" multiple={multiple} hidden onChange={(e) => send(e.target.files)} />
      </div>
      {errors.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm text-brand-dark">
          {errors.map((e, i) => (
            <li key={i}>
              <b>{e.name}</b> : {e.error}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
