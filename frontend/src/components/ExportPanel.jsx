"use client";

import {
  Braces,
  Box,
  Download,
  FileCode2,
  Layers3,
  Triangle,
} from "lucide-react";
import { Badge, Button, Section } from "./ui";

const FORMATS = [
  {
    id: "glb",
    label: "GLB",
    description: "Binary glTF of the full building scene",
    icon: Box,
  },
  {
    id: "obj",
    label: "OBJ",
    description: "Wavefront mesh, no materials",
    icon: Triangle,
  },
  {
    id: "json",
    label: "JSON",
    description: "Geometry in metres, with openings",
    icon: Braces,
  },
  {
    id: "ifc",
    label: "IFC",
    description: "IFC4 walls and floor slabs",
    icon: FileCode2,
  },
];

export default function ExportPanel({
  geometry,
  ifc,
  busy,
  onExport,
}) {
  const ifcAvailable = Boolean(ifc?.available);

  return (
    <div className="space-y-4">
      <div className="rounded-md border border-line-soft bg-panel-2/50 px-3 py-2.5">
        <div className="flex items-center gap-2 text-[11px] text-muted">
          <Layers3 size={12} />
          <span>Exporting the generated model</span>
        </div>
        <div className="mt-1.5 grid grid-cols-3 gap-2 font-mono text-[11px] text-ink-text/85">
          <span>{geometry?.stats?.walls ?? 0} walls</span>
          <span>{geometry?.stats?.rooms ?? 0} rooms</span>
          <span>{(geometry?.stats?.doors ?? 0) + (geometry?.stats?.windows ?? 0)} openings</span>
        </div>
      </div>

      <div className="grid gap-1.5">
        {FORMATS.map((format) => {
          const Icon = format.icon;
          const disabled =
            busy ||
            !geometry ||
            (format.id === "ifc" && !ifcAvailable);
          return (
            <button
              key={format.id}
              type="button"
              disabled={disabled}
              onClick={() => onExport(format.id)}
              className="group flex items-center gap-3 rounded-md border border-line bg-panel-2/40 px-3 py-2.5 text-left transition enabled:hover:border-accent/40 enabled:hover:bg-panel-2 disabled:opacity-45"
            >
              <span className="flex h-7 w-7 items-center justify-center rounded border border-line bg-panel text-muted transition group-enabled:group-hover:text-accent">
                <Icon size={14} />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-[12.5px] font-medium text-ink-text/90">
                  {format.label}
                </span>
                <span className="block truncate text-[10.5px] text-muted">
                  {format.description}
                </span>
              </span>
              <Download size={13} className="text-muted" />
            </button>
          );
        })}
      </div>

      <div className="rounded-md border border-line-soft bg-panel-2/40 px-3 py-2.5">
        <div className="flex items-center justify-between">
          <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
            IFC support
          </span>
          <Badge tone={ifcAvailable ? "accent" : "warn"}>
            {ifcAvailable ? "available" : "unavailable"}
          </Badge>
        </div>
        <p className="mt-1.5 text-[10.5px] leading-relaxed text-muted">
          {ifcAvailable
            ? `IfcOpenShell ${ifc.version} detected. Walls are emitted as solids split around openings, with floor slabs.`
            : ifc?.reason ||
              "IfcOpenShell is not installed on the backend. IFC export is disabled rather than producing an invalid file."}
        </p>
      </div>

      <Section title="Notes" defaultOpen>
        <ul className="space-y-1.5 text-[10.5px] leading-relaxed text-muted">
          <li>GLB and OBJ are exported from the live 3D scene, not a mock file.</li>
          <li>JSON contains every wall, opening, room polygon and slab in metres.</li>
          <li>IFC represents door and window openings as real gaps in the wall solids.</li>
          <li>
            A uniform thickness override in the Model tab affects the viewport and
            GLB/OBJ; JSON and IFC keep the thickness stored per wall.
          </li>
          <li>Detected geometry is unvalidated for construction use.</li>
        </ul>
      </Section>
    </div>
  );
}
