"use client";

import { useRef, useState } from "react";
import { FileUp, Image as ImageIcon, Loader2 } from "lucide-react";
import { Button } from "./ui";

const ACCEPT = ".pdf,.png,.jpg,.jpeg,.webp,.tif,.tiff";
const MAX_MB = 40;

export default function UploadPanel({ onUpload, busy, project }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const [localError, setLocalError] = useState(null);

  function handleFiles(files) {
    setLocalError(null);
    const file = files?.[0];
    if (!file) return;
    const extension = `.${file.name.split(".").pop().toLowerCase()}`;
    if (!ACCEPT.split(",").includes(extension)) {
      setLocalError("Use a PDF, PNG, JPG or WebP file.");
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setLocalError(`File is larger than ${MAX_MB} MB.`);
      return;
    }
    onUpload(file);
  }

  return (
    <div className="space-y-3">
      <div
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          handleFiles(event.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
        }}
        className={`group cursor-pointer rounded-lg border border-dashed px-3 py-5 text-center transition ${
          dragging
            ? "border-accent/70 bg-accent/5"
            : "border-line bg-panel-2/40 hover:border-line hover:bg-panel-2/80"
        }`}
      >
        <div className="mx-auto mb-2 flex h-8 w-8 items-center justify-center rounded-md border border-line bg-panel text-muted group-hover:text-accent">
          {busy ? <Loader2 size={15} className="spin" /> : <FileUp size={15} />}
        </div>
        <p className="text-[12px] font-medium text-ink-text/90">
          Drop a floor plan
        </p>
        <p className="mt-0.5 text-[10.5px] text-muted">
          PDF, PNG or JPG · up to {MAX_MB} MB
        </p>
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPT}
          className="hidden"
          onChange={(event) => {
            handleFiles(event.target.files);
            event.target.value = "";
          }}
        />
      </div>

      {localError && (
        <p className="rounded border border-danger/30 bg-danger/10 px-2.5 py-1.5 text-[11px] text-danger">
          {localError}
        </p>
      )}

      {project?.source && (
        <div className="rounded-md border border-line-soft bg-panel-2/50 px-3 py-2">
          <div className="flex items-center gap-2 text-[11.5px] text-ink-text/85">
            <ImageIcon size={12} className="text-muted" />
            <span className="truncate">{project.source.filename}</span>
          </div>
          <div className="mt-1 flex gap-3 font-mono text-[10.5px] text-muted">
            <span>
              {project.source.width} × {project.source.height} px
            </span>
            <span>
              {project.source.kind === "pdf"
                ? `${project.source.pages} page${project.source.pages > 1 ? "s" : ""}`
                : "raster"}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
