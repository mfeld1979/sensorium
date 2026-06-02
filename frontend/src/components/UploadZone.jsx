import { useRef, useState } from "react";

const ACCEPT = ".pdf,.png,.jpg,.jpeg,.webp,.tiff,.tif,.bmp,.heic,.heif,.gif,.pptx,.docx,.xlsx,.txt,.md,.markdown,.csv,.tsv,.html,.htm,.rtf,.odt,.ods,.odp,.epub,.eml,.msg,.json,.xml";

export default function UploadZone({ onFile, running }) {
  const inputRef = useRef(null);
  const [drag, setDrag] = useState(false);
  const [name, setName] = useState("");

  const pick = (file) => {
    if (!file) return;
    setName(file.name);
    onFile(file);
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault(); setDrag(false);
        pick(e.dataTransfer.files?.[0]);
      }}
      onClick={() => !running && inputRef.current?.click()}
      className={`rounded-xl border-2 border-dashed p-8 text-center cursor-pointer transition
        ${drag ? "border-blue-500 bg-blue-50" : "border-slate-300 bg-white hover:border-slate-400"}
        ${running ? "opacity-60 pointer-events-none" : ""}`}
    >
      <input ref={inputRef} type="file" accept={ACCEPT} className="hidden"
        onChange={(e) => pick(e.target.files?.[0])} />
      <div className="text-4xl mb-2">📄⬆️</div>
      <div className="font-medium">
        {name ? `Datei: ${name}` : "Dokument hierher ziehen oder klicken"}
      </div>
      <div className="text-sm text-slate-500 mt-1">
        PDF · Bilder · Office (PPTX/DOCX/XLSX) · Text/Markdown/CSV/HTML ·
        RTF · OpenDocument · EPUB · E-Mail · JSON/XML
      </div>
      {running && (
        <div className="text-sm text-blue-600 mt-3 animate-pulse">
          Verarbeite&hellip;
        </div>
      )}
    </div>
  );
}
