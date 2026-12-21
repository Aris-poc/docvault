import { useRef, useState } from "react";
import { FileUp, Loader2 } from "lucide-react";
import { upload, type UploadResult } from "../api";

type Props = {
  analyze: boolean;
  multiple?: boolean;
  compact?: boolean;
  onDone: (results: UploadResult[]) => void;
};

export default function Upload({ analyze, multiple = true, compact = false, onDone }: Props) {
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
      setErrors([{ name: "Envoi", error: (e as Error).message }]);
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
          {busy ? `Envoi… ${Math.round(progress * 100)} %` : multiple ? "Déposez vos PDF ici" : "Déposez un PDF ici"}
        </div>
        {!busy && <div className="text-sm text-muted">ou cliquez pour parcourir · PDF jusqu'à 200 Mo</div>}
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
