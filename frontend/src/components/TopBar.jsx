"use client";

import { useEffect, useState } from "react";
import Image from "next/image";
import {
  Box,
  LayoutPanelTop,
  PanelRight,
  PanelTop,
  PenLine,
  Sidebar,
  Square,
} from "lucide-react";

const PRESETS = [
  { id: "iso", label: "Iso", icon: Box },
  { id: "top", label: "Top", icon: LayoutPanelTop },
  { id: "front", label: "Front", icon: Square },
  { id: "side", label: "Side", icon: Sidebar },
];

export default function TopBar({
  project,
  onRename,
  view,
  onView,
  preset,
  onPreset,
  onToggleInspector,
  online,
}) {
  const [name, setName] = useState(project?.name || "");
  useEffect(() => setName(project?.name || ""), [project?.id, project?.name]);

  function commitName() {
    const trimmed = name.trim();
    if (trimmed && trimmed !== project?.name) onRename(trimmed);
    if (!trimmed) setName(project?.name || "");
  }

  return (
    <header className="flex h-[52px] shrink-0 items-center gap-4 border-b border-line bg-surface px-4">
      <div className="flex items-center gap-2.5">
        <div className="flex h-8 w-8 shrink-0 items-center justify-center">
          <Image
            src="/plan2build-mark.png"
            alt=""
            width={24}
            height={27}
            priority
            className="h-7 w-6 object-contain"
          />
        </div>
        <div className="leading-none">
          <div className="text-[13px] font-semibold tracking-tight text-ink-text">
            Plan2Build<span className="text-accent"> </span>
          </div>
          <div className="mt-0.5 text-[9.5px] uppercase tracking-[0.18em] text-muted">
            Drawing → building
          </div>
        </div>
      </div>

      <div className="mx-1 h-6 w-px bg-line" />

      {project ? (
        <div className="flex min-w-0 items-center gap-1.5">
          <PenLine size={11} className="shrink-0 text-muted/70" />
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            onBlur={commitName}
            onKeyDown={(event) => {
              if (event.key === "Enter") event.currentTarget.blur();
              if (event.key === "Escape") setName(project.name);
            }}
            className="w-44 truncate rounded border border-transparent bg-transparent px-1.5 py-1 text-[12.5px] font-medium text-ink-text outline-none transition hover:border-line focus:border-accent/50 focus:bg-panel-2"
          />
          <span className="hidden font-mono text-[10px] text-muted/60 xl:inline">
            #{project.id}
          </span>
        </div>
      ) : (
        <span className="text-[12px] text-muted">No project open</span>
      )}

      <div className="flex flex-1 justify-center">
        {project && (
          <div className="flex items-center gap-2">
            <div className="flex rounded-md border border-line bg-panel p-0.5">
              {[
                { id: "2d", label: "2D Plan", icon: PanelTop },
                { id: "3d", label: "3D Model", icon: Box },
              ].map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => onView(id)}
                  className={`flex items-center gap-1.5 rounded px-2.5 py-1 text-[11.5px] transition ${
                    view === id
                      ? "bg-panel-2 text-ink-text shadow-[inset_0_1px_0_rgba(255,255,255,0.04)]"
                      : "text-muted hover:text-ink-text/80"
                  }`}
                >
                  <Icon size={12} />
                  {label}
                </button>
              ))}
            </div>

            {view === "3d" && (
              <div className="hidden items-center gap-0.5 rounded-md border border-line bg-panel p-0.5 md:flex">
                {PRESETS.map(({ id, label, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    title={`${label} view`}
                    onClick={() => onPreset(id)}
                    className={`flex items-center gap-1 rounded px-2 py-1 text-[11px] transition ${
                      preset === id
                        ? "bg-panel-2 text-accent"
                        : "text-muted hover:bg-panel-2 hover:text-ink-text/80"
                    }`}
                  >
                    <Icon size={11} />
                    <span className="hidden lg:inline">{label}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      <div className="flex items-center gap-3">
          
        <button
          type="button"
          onClick={onToggleInspector}
          title="Toggle inspector"
          className="rounded-md border border-line bg-panel p-1.5 text-muted transition hover:text-ink-text lg:hidden"
        >
          <PanelRight size={14} />
        </button>
      </div>
    </header>
  );
}
