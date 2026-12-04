"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  DoorOpen,
  Info,
  Ruler,
  Square,
  BrickWall,
  Waypoints,
  AppWindow,
  Trash2,
} from "lucide-react";
import { Badge, EmptyHint, Stat } from "./ui";
import { formatArea, formatMetres } from "@/utils/geometry";

function Confidence({ value }) {
  const percent = Math.round((value ?? 0) * 100);
  const tone =
    percent >= 75 ? "bg-accent" : percent >= 50 ? "bg-warn" : "bg-danger";
  return (
    <div className="flex items-center gap-2">
      <div className="h-1 flex-1 overflow-hidden rounded-full bg-line">
        <div className={`h-full ${tone}`} style={{ width: `${percent}%` }} />
      </div>
      <span className="w-8 text-right font-mono text-[10.5px] tabular-nums text-muted">
        {percent}%
      </span>
    </div>
  );
}

function RoomDetails({ room, onRename, onDelete, busy }) {
  const [name, setName] = useState(room.name);

  useEffect(() => {
    setName(room.name);
  }, [room.id, room.name]);

  function commit() {
    const trimmed = name.trim();
    if (trimmed && trimmed !== room.name) onRename(room.id, trimmed);
    if (!trimmed) setName(room.name);
  }

  return (
    <div className="space-y-3 fade-in">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="text-[10px] uppercase tracking-[0.16em] text-muted">
            Room · {room.id}
          </div>
          <input
            value={name}
            disabled={busy}
            onChange={(event) => setName(event.target.value)}
            onBlur={commit}
            onKeyDown={(event) => {
              if (event.key === "Enter") event.currentTarget.blur();
              if (event.key === "Escape") setName(room.name);
            }}
            className="mt-1 w-full rounded border border-transparent bg-transparent px-1 py-0.5 text-[15px] font-medium text-ink-text outline-none transition hover:border-line focus:border-accent/50 focus:bg-panel-2"
          />
        </div>
        <Badge tone={room.valid ? "accent" : "danger"}>
          {room.valid ? "valid" : "invalid"}
        </Badge>
      </div>

      <div className="grid grid-cols-2 gap-1.5">
        <Stat label="Floor area" value={formatArea(room.area_m2)} />
        <Stat label="Perimeter" value={formatMetres(room.perimeter_m)} />
        <Stat label="Wall height" value={formatMetres(room.height_m)} />
        <Stat label="Vertices" value={room.polygon.length} hint="polygon points" />
      </div>

      <div className="space-y-1.5 rounded-md border border-line-soft bg-panel-2/50 px-3 py-2.5">
        <div className="flex items-center justify-between text-[11px] text-muted">
          <span>Detection confidence</span>
          <Badge tone={room.source === "manual" ? "warn" : "neutral"}>
            {room.source}
          </Badge>
        </div>
        <Confidence value={room.confidence} />
        <div className="pt-1 text-[10.5px] text-muted">
          Method:{" "}
          <span className="font-mono text-ink-text/80">
            {room.method === "manual"
              ? "drawn by hand"
              : room.method === "mask_regions"
                ? "free-space segmentation"
                : room.method === "flood_fill"
                  ? "free-space flood fill"
                  : "wall-centreline faces"}
          </span>
        </div>
      </div>

      <div className="flex items-start gap-2 rounded-md border border-line-soft bg-panel-2/40 px-2.5 py-2 text-[10.5px] leading-relaxed text-muted">
        <Info size={12} className="mt-0.5 shrink-0" />
        Areas are measured to wall centrelines. OCR may suggest room names when
        Tesseract is available; verify or rename them as needed.
      </div>

      <button
        type="button"
        disabled={busy}
        onClick={() => onDelete(room.id)}
        className="flex w-full items-center justify-center gap-1.5 rounded-md border border-danger/30 px-2 py-1.5 text-[11px] text-danger transition hover:bg-danger/10 disabled:opacity-40"
      >
        <Trash2 size={12} />
        Delete room
      </button>
    </div>
  );
}

function WallDetails({ wall, onChangeThickness, onOpeningChange, busy }) {
  const [thickness, setThickness] = useState(wall.thickness_m);
  useEffect(() => setThickness(wall.thickness_m), [wall.id, wall.thickness_m]);

  function commitThickness() {
    if (thickness > 0 && Math.abs(thickness - wall.thickness_m) > 0.001) {
      onChangeThickness(wall.id, thickness);
    }
  }

  const doors = wall.openings.filter((opening) => opening.type === "door").length;
  const windows = wall.openings.filter((opening) => opening.type === "window").length;

  return (
    <div className="space-y-3 fade-in">
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-[0.16em] text-muted">
            Wall · {wall.id}
          </div>
          <div className="mt-1 font-mono text-[13px] text-ink-text/90">
            {wall.start[0].toFixed(2)}, {wall.start[1].toFixed(2)} →{" "}
            {wall.end[0].toFixed(2)}, {wall.end[1].toFixed(2)}
          </div>
        </div>
        <Badge tone="neutral">{wall.source}</Badge>
      </div>

      <div className="grid grid-cols-2 gap-1.5">
        <Stat label="Length" value={formatMetres(wall.length_m)} />
        <Stat label="Height" value={formatMetres(wall.height_m)} />
        <Stat label="Doors" value={doors} />
        <Stat label="Windows" value={windows} />
      </div>

      <div className="rounded-md border border-line-soft bg-panel-2/50 px-3 py-2.5">
        <div className="mb-1 flex items-center justify-between">
          <span className="text-[11px] text-muted">Thickness</span>
          <span className="flex items-center gap-1 rounded border border-line bg-panel px-2 py-0.5">
            <input
              type="number"
              min={0.06}
              max={0.6}
              step={0.01}
              value={thickness}
              disabled={busy}
              onChange={(event) => setThickness(Number(event.target.value))}
              onBlur={commitThickness}
              onKeyDown={(event) => {
                if (event.key === "Enter") event.currentTarget.blur();
              }}
              className="w-12 bg-transparent text-right font-mono text-[11.5px] text-ink-text outline-none"
            />
            <span className="text-[10px] text-muted">m</span>
          </span>
        </div>
        <Confidence value={wall.confidence} />
      </div>

      <div>
        <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
          Openings ({wall.openings.length})
        </div>
        {wall.openings.length === 0 && (
          <EmptyHint>No openings detected on this wall.</EmptyHint>
        )}
        <div className="space-y-1.5">
          {wall.openings.map((opening) => (
            <div
              key={opening.id}
              className="rounded-md border border-line-soft bg-panel-2/60 px-2.5 py-2"
            >
              <div className="flex items-center gap-2">
                {opening.type === "door" ? (
                  <DoorOpen size={13} className="text-sky-400" />
                ) : opening.type === "window" ? (
                  <AppWindow size={13} className="text-amber-300" />
                ) : (
                  <Square size={13} className="text-muted" />
                )}
                <select
                  value={opening.type}
                  disabled={busy}
                  onChange={(event) =>
                    onOpeningChange(opening.id, { type: event.target.value })
                  }
                  className="rounded border border-line bg-panel px-1.5 py-0.5 text-[11px] text-ink-text outline-none"
                >
                  <option value="door">Door</option>
                  <option value="window">Window</option>
                  <option value="opening">Opening</option>
                </select>
                <span className="ml-auto font-mono text-[10.5px] tabular-nums text-muted">
                  {opening.width_m.toFixed(2)} m wide
                </span>
              </div>
              <div className="mt-1 flex items-center justify-between text-[10px] text-muted">
                <span>at {opening.offset_m.toFixed(2)} m from start</span>
                <span className="flex items-center gap-1">
                  <Waypoints size={10} />
                  {Math.round((opening.confidence ?? 0) * 100)}%
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="flex items-start gap-2 rounded-md border border-line-soft bg-panel-2/40 px-2.5 py-2 text-[10.5px] leading-relaxed text-muted">
        <AlertTriangle size={12} className="mt-0.5 shrink-0" />
        Door/window types are inferred from the gap and the ink inside it. Change
        the type here if the detector guessed wrong.
      </div>
    </div>
  );
}

export default function RoomInspector({
  geometry,
  selected,
  onSelect,
  onRenameRoom,
  onDeleteRoom,
  onOpeningChange,
  onWallThickness,
  busy,
}) {
  if (!geometry) {
    return <EmptyHint>Load a drawing to inspect rooms and walls.</EmptyHint>;
  }

  const room =
    selected?.type === "room"
      ? geometry.rooms.find((item) => item.id === selected.id)
      : null;
  const wall =
    selected?.type === "wall"
      ? geometry.walls.find((item) => item.id === selected.id)
      : null;

  if (room) {
    return (
      <RoomDetails room={room} onRename={onRenameRoom} onDelete={onDeleteRoom} busy={busy} />
    );
  }
  if (wall) {
    return (
      <WallDetails
        wall={wall}
        onChangeThickness={onWallThickness}
        onOpeningChange={onOpeningChange}
        busy={busy}
      />
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-start gap-2 rounded-md border border-line-soft bg-panel-2/40 px-2.5 py-2 text-[11px] leading-relaxed text-muted">
        <Ruler size={13} className="mt-0.5 shrink-0" />
        Click a room or wall in either view to inspect it.
      </div>

      <div>
        <div className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
          <Square size={11} /> Rooms ({geometry.rooms.length})
        </div>
        <div className="space-y-1">
          {geometry.rooms.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect({ type: "room", id: item.id })}
              className="flex w-full items-center gap-2 rounded-md border border-transparent px-2 py-1.5 text-left transition hover:border-line hover:bg-panel-2"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-accent/70" />
              <span className="flex-1 truncate text-[12px] text-ink-text/90">
                {item.name}
              </span>
              <span className="font-mono text-[10.5px] tabular-nums text-muted">
                {item.area_m2.toFixed(1)} m²
              </span>
            </button>
          ))}
          {geometry.rooms.length === 0 && (
            <EmptyHint>No rooms were detected.</EmptyHint>
          )}
        </div>
      </div>

      <div>
        <div className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted">
          <BrickWall size={11} /> Walls ({geometry.walls.length})
        </div>
        <div className="max-h-52 space-y-1 overflow-y-auto pr-1">
          {geometry.walls.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect({ type: "wall", id: item.id })}
              className="flex w-full items-center gap-2 rounded-md border border-transparent px-2 py-1.5 text-left transition hover:border-line hover:bg-panel-2"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-amber/70" />
              <span className="flex-1 font-mono text-[11px] text-ink-text/80">
                {item.id}
              </span>
              <span className="font-mono text-[10.5px] tabular-nums text-muted">
                {item.length_m.toFixed(2)} m
              </span>
              <CheckCircle2
                size={11}
                className={item.confidence >= 0.6 ? "text-accent/70" : "text-warn"}
              />
            </button>
          ))}
          {geometry.walls.length === 0 && (
            <EmptyHint>No walls were detected.</EmptyHint>
          )}
        </div>
      </div>
    </div>
  );
}
