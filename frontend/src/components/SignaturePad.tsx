import { useEffect, useRef, useState } from "react";
import { Eraser, ImageUp } from "lucide-react";
import { t } from "../i18n";

/** Zone de signature à la souris, au doigt ou au stylet ; ou import d'une image. Renvoie une image PNG (data URL). */
export default function SignaturePad({ onChange }: { onChange: (dataUrl: string | null) => void }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);
  const [empty, setEmpty] = useState(true);

  useEffect(() => {
    const c = ref.current!;
    const ratio = window.devicePixelRatio || 1;
    c.width = c.offsetWidth * ratio;
    c.height = c.offsetHeight * ratio;
    const ctx = c.getContext("2d")!;
    ctx.scale(ratio, ratio);
    ctx.lineWidth = 2.4;
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    ctx.strokeStyle = "#0b2a6f";
  }, []);

  const pos = (e: React.PointerEvent) => {
    const r = ref.current!.getBoundingClientRect();
    return [e.clientX - r.left, e.clientY - r.top];
  };

  function exportTrimmed() {
    const c = ref.current!;
    const ctx = c.getContext("2d")!;
    const { width, height } = c;
    const data = ctx.getImageData(0, 0, width, height).data;
    let x0 = width, y0 = height, x1 = 0, y1 = 0;
    for (let y = 0; y < height; y++)
      for (let x = 0; x < width; x++)
        if (data[(y * width + x) * 4 + 3] > 0) {
          if (x < x0) x0 = x;
          if (y < y0) y0 = y;
          if (x > x1) x1 = x;
          if (y > y1) y1 = y;
        }
    if (x1 <= x0 || y1 <= y0) return onChange(null);
    const pad = 8;
    const out = document.createElement("canvas");
    out.width = x1 - x0 + pad * 2;
    out.height = y1 - y0 + pad * 2;
    out.getContext("2d")!.drawImage(c, x0 - pad, y0 - pad, out.width, out.height, 0, 0, out.width, out.height);
    onChange(out.toDataURL("image/png"));
  }

  function clear() {
    const c = ref.current!;
    c.getContext("2d")!.clearRect(0, 0, c.width, c.height);
    setEmpty(true);
    onChange(null);
  }

  function importImage(file: File | undefined) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const c = ref.current!;
        const ctx = c.getContext("2d")!;
        ctx.save();
        ctx.setTransform(1, 0, 0, 1, 0, 0);
        ctx.clearRect(0, 0, c.width, c.height);
        const s = Math.min(c.width / img.width, c.height / img.height) * 0.9;
        ctx.drawImage(img, (c.width - img.width * s) / 2, (c.height - img.height * s) / 2, img.width * s, img.height * s);
        ctx.restore();
        setEmpty(false);
        onChange(String(reader.result));
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  }

  return (
    <div>
      <canvas
        ref={ref}
        className="h-40 w-full touch-none rounded-lg border border-dashed border-line bg-white"
        onPointerDown={(e) => {
          drawing.current = true;
          (e.target as HTMLCanvasElement).setPointerCapture(e.pointerId);
          const [x, y] = pos(e);
          const ctx = ref.current!.getContext("2d")!;
          ctx.beginPath();
          ctx.moveTo(x, y);
        }}
        onPointerMove={(e) => {
          if (!drawing.current) return;
          const [x, y] = pos(e);
          const ctx = ref.current!.getContext("2d")!;
          ctx.lineTo(x, y);
          ctx.stroke();
          setEmpty(false);
        }}
        onPointerUp={() => {
          drawing.current = false;
          exportTrimmed();
        }}
        aria-label={t("Zone de signature")}
      />
      <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
        <span className="text-muted">{empty ? t("Signez dans le cadre ci-dessus") : t("Signature prête")}</span>
        <button type="button" className="btn-ghost ms-auto px-2 py-1" onClick={clear}>
          <Eraser className="size-4" /> {" "}{t("Effacer")}
        </button>
        <label className="btn-ghost cursor-pointer px-2 py-1">
          <ImageUp className="size-4" /> {" "}{t("Importer une image")}
          <input type="file" accept="image/png,image/jpeg" hidden onChange={(e) => importImage(e.target.files?.[0])} />
        </label>
      </div>
    </div>
  );
}
