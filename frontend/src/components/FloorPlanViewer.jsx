"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Minus, Plus, ScanLine } from "lucide-react";
import {
  distanceToSegment,
  pointInPolygon,
} from "@/utils/geometry";

const WALL = "#f0b45c";
const WALL_SELECTED = "#e8e2d6";
const ROOM = "rgba(94, 234, 212, 0.55)";
const ROOM_FILL = "rgba(94, 234, 212, 0.07)";
const ROOM_SELECTED = "rgba(240, 180, 92, 0.22)";
const DOOR = "#38bdf8";
const WINDOW = "#fbbf24";

export default function FloorPlanViewer({
  geometry,
  pageUrl,
  selected,
  onSelect,
  showOverlay = true,
  calibrating = false,
  calibrationPoints = [],
  onCanvasClick,
  drawing = false,
  onDrawComplete,
  erasing = false,
  eraseSelection = [],
  onEraseToggle,
  onEraseApply,
  wallThicknessM = 0.15,
}) {
  const containerRef = useRef(null);
  const contentRef = useRef(null);
  const canvasRef = useRef(null);
  const [zoom, setZoom] = useState(1);
  const [box, setBox] = useState({ width: 0, height: 0 });
  const [failed, setFailed] = useState(false);
  const [draft, setDraft] = useState([]);
  const [previewPoint, setPreviewPoint] = useState(null);

  const imageWidth = geometry?.page?.width || 0;
  const imageHeight = geometry?.page?.height || 0;

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return undefined;
    const observer = new ResizeObserver((entries) => {
      const { width, height } = entries[0].contentRect;
      setBox({ width, height });
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    setZoom(1);
    setFailed(false);
  }, [pageUrl]);

  useEffect(() => {
    if (!drawing) {
      setDraft([]);
      setPreviewPoint(null);
    }
  }, [drawing]);

  useEffect(() => {
    if (!drawing) return undefined;
    function onKey(event) {
      if (event.key === "Escape") setDraft([]);
      if (event.key === "Enter" && draft.length >= 3) {
        onDrawComplete?.(draft.map((point) => [...point]));
        setDraft([]);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawing, draft, onDrawComplete]);

  const fit = useMemo(() => {
    if (!imageWidth || !imageHeight || !box.width || !box.height) {
      return { width: 0, height: 0, scale: 1 };
    }
    const availableW = Math.max(120, box.width - 40);
    const availableH = Math.max(120, box.height - 40);
    const scale = Math.min(availableW / imageWidth, availableH / imageHeight);
    return {
      width: imageWidth * scale,
      height: imageHeight * scale,
      scale,
    };
  }, [box, imageWidth, imageHeight]);

  const displayWidth = fit.width * zoom;
  const displayHeight = fit.height * zoom;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !geometry || !imageWidth || !imageHeight) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, imageWidth, imageHeight);
    if (!showOverlay) return;

    const font = Math.max(11, Math.round(imageWidth / 95));
    const lineScale = Math.max(1, imageWidth / 1100);

    // Rooms
    for (const room of geometry.rooms) {
      const polygon = room.polygon.map(([x, z]) => [
        ((x + 0) * geometry.calibration.px_per_m) + imageWidth / 2,
        ((z + 0) * geometry.calibration.px_per_m) + imageHeight / 2,
      ]);
      if (polygon.length < 3) continue;
      const isSelected = selected?.type === "room" && selected.id === room.id;
      ctx.beginPath();
      polygon.forEach(([x, y], index) => {
        if (index === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.closePath();
      ctx.fillStyle = isSelected ? ROOM_SELECTED : ROOM_FILL;
      ctx.fill();
      ctx.strokeStyle = isSelected ? WALL_SELECTED : ROOM;
      ctx.lineWidth = (isSelected ? 2.4 : 1.4) * lineScale;
      ctx.stroke();

      const [cx, cz] = room.centroid;
      const px = cx * geometry.calibration.px_per_m + imageWidth / 2;
      const py = cz * geometry.calibration.px_per_m + imageHeight / 2;

      const label = `${room.name} · ${room.area_m2.toFixed(1)} m²`;
      ctx.font = `600 ${font}px ui-sans-serif, system-ui, sans-serif`;
      const labelWidth = ctx.measureText(label).width;
      const chipWidth = labelWidth + 14 * lineScale;
      const chipHeight = font * 1.55;
      const chipCenterY = py - font * 1.7;
      const chipX = px - chipWidth / 2;
      const chipY = chipCenterY - chipHeight / 2;

      ctx.beginPath();
      ctx.roundRect(chipX, chipY, chipWidth, chipHeight, 4 * lineScale);
      ctx.fillStyle = isSelected
        ? "rgba(240, 180, 92, 0.94)"
        : "rgba(8, 13, 15, 0.76)";
      ctx.fill();

      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillStyle = isSelected ? "#1c1206" : "rgba(240, 246, 246, 0.96)";
      ctx.fillText(label, px, chipCenterY);
    }

    // Walls
    for (const wall of geometry.walls) {
      const ppm = geometry.calibration.px_per_m;
      const x1 = wall.start[0] * ppm + imageWidth / 2;
      const y1 = wall.start[1] * ppm + imageHeight / 2;
      const x2 = wall.end[0] * ppm + imageWidth / 2;
      const y2 = wall.end[1] * ppm + imageHeight / 2;
      const isSelected = selected?.type === "wall" && selected.id === wall.id;
      const isEraseSelected = erasing && eraseSelection.includes(wall.id);
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(x2, y2);
      ctx.strokeStyle = isEraseSelected
        ? "#ff4d4f"
        : isSelected
          ? WALL_SELECTED
          : WALL;
      ctx.lineWidth = Math.max(2, wall.thickness_m * ppm * 0.85);
      ctx.lineCap = "butt";
      ctx.stroke();
      if (isEraseSelected) {
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.strokeStyle = "#ff4d4f";
        ctx.lineWidth = Math.max(4, wall.thickness_m * ppm * 0.85 + 2);
        ctx.setLineDash([6 * lineScale, 4 * lineScale]);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }

    // Openings
    for (const wall of geometry.walls) {
      const ppm = geometry.calibration.px_per_m;
      const angle = Math.atan2(
        wall.end[1] - wall.start[1],
        wall.end[0] - wall.start[0],
      );
      const ux = Math.cos(angle);
      const uy = Math.sin(angle);
      for (const opening of wall.openings) {
        const a = opening.offset_m;
        const b = a + opening.width_m;
        const ax = (wall.start[0] + ux * a) * ppm + imageWidth / 2;
        const ay = (wall.start[1] + uy * a) * ppm + imageHeight / 2;
        const bx = (wall.start[0] + ux * b) * ppm + imageWidth / 2;
        const by = (wall.start[1] + uy * b) * ppm + imageHeight / 2;
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(bx, by);
        ctx.strokeStyle = opening.type === "door" ? DOOR : WINDOW;
        ctx.lineWidth = Math.max(3, wall.thickness_m * ppm);
        ctx.stroke();
      }
    }

    // Selected room outline on top of the wall strokes
    if (selected?.type === "room") {
      const room = geometry.rooms.find((item) => item.id === selected.id);
      if (room && room.polygon.length >= 3) {
        const ppm = geometry.calibration.px_per_m;
        ctx.beginPath();
        room.polygon.forEach(([x, z], index) => {
          const px = x * ppm + imageWidth / 2;
          const py = z * ppm + imageHeight / 2;
          if (index === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        });
        ctx.closePath();
        ctx.strokeStyle = WALL_SELECTED;
        ctx.lineWidth = 2.5 * lineScale;
        ctx.setLineDash([7 * lineScale, 5 * lineScale]);
        ctx.stroke();
        ctx.setLineDash([]);
      }
    }

    // Draft wall being drawn — yellow, matches existing wall thickness
    if (draft.length > 0) {
      const ppm = geometry?.calibration?.px_per_m || 100;
      const lineWidth = Math.max(2, wallThicknessM * ppm * 0.85);

      // Line from start point to current preview position (live while drawing)
      const endPoint = previewPoint ?? draft[draft.length - 1];
      ctx.beginPath();
      ctx.moveTo(draft[0][0], draft[0][1]);
      ctx.lineTo(endPoint[0], endPoint[1]);
      ctx.strokeStyle = WALL;
      ctx.lineWidth = lineWidth;
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      ctx.stroke();

      // Endpoint dots
      ctx.beginPath();
      ctx.arc(draft[0][0], draft[0][1], 4 * lineScale, 0, Math.PI * 2);
      ctx.fillStyle = WALL;
      ctx.fill();
      if (previewPoint) {
        ctx.beginPath();
        ctx.arc(previewPoint[0], previewPoint[1], 4 * lineScale, 0, Math.PI * 2);
        ctx.fillStyle = WALL;
        ctx.fill();
      }
    }

    // Calibration points
    if (calibrationPoints.length > 0) {
      ctx.fillStyle = "#5eead4";
      calibrationPoints.forEach(([x, y]) => {
        ctx.beginPath();
        ctx.arc(x, y, 5 * lineScale, 0, Math.PI * 2);
        ctx.fill();
        ctx.strokeStyle = "#08110f";
        ctx.lineWidth = 2 * lineScale;
        ctx.stroke();
      });
      if (calibrationPoints.length === 2) {
        const [[x1, y1], [x2, y2]] = calibrationPoints;
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.strokeStyle = "#5eead4";
        ctx.lineWidth = 2 * lineScale;
        ctx.setLineDash([8 * lineScale, 6 * lineScale]);
        ctx.stroke();
        ctx.setLineDash([]);
        const midX = (x1 + x2) / 2;
        const midY = (y1 + y2) / 2;
        const distance = Math.hypot(x2 - x1, y2 - y1) / geometry.calibration.px_per_m;
        ctx.font = `600 ${font}px ui-sans-serif, system-ui, sans-serif`;
        ctx.textAlign = "center";
        ctx.fillStyle = "#5eead4";
        ctx.fillText(`${distance.toFixed(2)} m`, midX, midY - 10 * lineScale);
      }
    }

    // Scale bar
    if (geometry.calibration.px_per_m > 0) {
      const ppm = geometry.calibration.px_per_m;
      const targetPx = imageWidth * 0.12;
      const rawMetres = targetPx / ppm;
      const nice = [0.5, 1, 2, 5, 10, 20, 50].reduce(
        (best, value) => (Math.abs(value - rawMetres) < Math.abs(best - rawMetres) ? value : best),
        1,
      );
      const barPx = nice * ppm;
      const x = 24 * lineScale;
      const y = imageHeight - 28 * lineScale;
      const label = `${nice} m`;
      const labelY = y - 9 * lineScale;

      ctx.font = `500 ${font * 0.9}px ui-sans-serif, system-ui, sans-serif`;
      ctx.textAlign = "left";
      ctx.textBaseline = "bottom";
      const textWidth = ctx.measureText(label).width;
      const pad = 5 * lineScale;
      const chipTop = labelY - font * 0.9 - pad;
      const chipBottom = y + 6 * lineScale;
      ctx.beginPath();
      ctx.roundRect(
        x - pad,
        chipTop,
        Math.max(barPx, textWidth) + pad * 2,
        chipBottom - chipTop,
        3 * lineScale,
      );
      ctx.fillStyle = "rgba(255, 255, 255, 0.82)";
      ctx.fill();

      ctx.strokeStyle = "rgba(20, 28, 34, 0.9)";
      ctx.lineWidth = 2 * lineScale;
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x + barPx, y);
      ctx.moveTo(x, y - 5 * lineScale);
      ctx.lineTo(x, y + 5 * lineScale);
      ctx.moveTo(x + barPx, y - 5 * lineScale);
      ctx.lineTo(x + barPx, y + 5 * lineScale);
      ctx.stroke();
      ctx.fillStyle = "rgba(20, 28, 34, 0.92)";
      ctx.fillText(label, x, labelY);
    }
  }, [geometry, selected, showOverlay, calibrationPoints, imageWidth, imageHeight, draft, erasing, eraseSelection]);

  function handleMouseMove(event) {
    if (!drawing || !contentRef.current || draft.length === 0) return;
    const rect = contentRef.current.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * imageWidth;
    const y = ((event.clientY - rect.top) / rect.height) * imageHeight;
    setPreviewPoint([x, y]);
  }

  function handleMouseLeave() {
    setPreviewPoint(null);
  }

  function handleClick(event) {
    if (!geometry || !contentRef.current) return;
    const rect = contentRef.current.getBoundingClientRect();
    const x = ((event.clientX - rect.left) / rect.width) * imageWidth;
    const y = ((event.clientY - rect.top) / rect.height) * imageHeight;

    if (calibrating) {
      onCanvasClick?.({ x, y });
      return;
    }

    if (drawing) {
      if (draft.length >= 1) {
        // Second click completes the wall segment.
        onDrawComplete?.([draft[0], [x, y]]);
        setDraft([]);
        setPreviewPoint(null);
        return;
      }
      // First click records the start point.
      setDraft([[x, y]]);
      setPreviewPoint(null);
      return;
    }

    const ppm = geometry.calibration.px_per_m;
    const toImage = ([mx, mz]) => [
      mx * ppm + imageWidth / 2,
      mz * ppm + imageHeight / 2,
    ];

    const rooms = [...geometry.rooms]
      .map((room) => ({ room, polygon: room.polygon.map(toImage) }))
      .filter(({ polygon }) => polygon.length >= 3 && pointInPolygon([x, y], polygon))
      .sort((a, b) => a.room.area_m2 - b.room.area_m2);
    if (rooms.length > 0) {
      onSelect?.({ type: "room", id: rooms[0].room.id });
      return;
    }

    let hit = null;
    let best = Infinity;
    for (const wall of geometry.walls) {
      const distance = distanceToSegment(
        [x, y],
        toImage(wall.start),
        toImage(wall.end),
      );
      const tolerance = Math.max(6, (wall.thickness_m * ppm) / 2 + 4);
      if (distance < tolerance && distance < best) {
        best = distance;
        hit = { type: "wall", id: wall.id };
      }
    }
    if (erasing && hit) {
      onEraseToggle?.(hit.id);
      return;
    }
    onSelect?.(hit);
  }

  return (
    <div className="relative flex h-full flex-col">
      <div
        ref={containerRef}
        className="viewport-grid relative flex-1 overflow-auto p-5"
      >
        {!imageWidth && (
          <div className="flex h-full items-center justify-center text-sm text-muted">
            No drawing loaded
          </div>
        )}
        {imageWidth > 0 && (
          <div className="flex min-h-full min-w-full">
            <div
              ref={contentRef}
              onClick={handleClick}
              onMouseMove={handleMouseMove}
              onMouseLeave={handleMouseLeave}
              className={`relative m-auto shrink-0 overflow-hidden rounded-md border border-line bg-white shadow-[0_20px_60px_rgba(0,0,0,0.45)] ${
                calibrating || drawing || erasing ? "cursor-crosshair" : "cursor-default"
              }`}
              style={{ width: displayWidth || fit.width, height: displayHeight || fit.height }}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={pageUrl}
                alt="Floor plan"
                draggable={false}
                onError={() => setFailed(true)}
                className="pointer-events-none h-full w-full select-none object-fill"
              />
              <canvas
                ref={canvasRef}
                width={imageWidth}
                height={imageHeight}
                className="pointer-events-none absolute inset-0 h-full w-full"
              />
            </div>
          </div>
        )}
        {failed && (
          <div className="absolute inset-x-0 top-4 mx-auto w-fit rounded-md border border-danger/40 bg-danger/10 px-3 py-1.5 text-xs text-danger">
            Could not load the drawing image.
          </div>
        )}
      </div>

      <div className="pointer-events-none absolute right-4 top-4 flex flex-col items-end gap-2">
        <div className="pointer-events-auto flex items-center gap-1 rounded-lg border border-line bg-panel/95 p-1 shadow-lg backdrop-blur">
          <button
            type="button"
            aria-label="Zoom out"
            onClick={() => setZoom((value) => Math.max(1, Number((value - 0.25).toFixed(2))))}
            className="rounded p-1.5 text-muted transition hover:bg-panel-2 hover:text-ink-text"
          >
            <Minus size={14} />
          </button>
          <span className="w-10 text-center text-[11px] tabular-nums text-muted">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            aria-label="Zoom in"
            onClick={() => setZoom((value) => Math.min(4, Number((value + 0.25).toFixed(2))))}
            className="rounded p-1.5 text-muted transition hover:bg-panel-2 hover:text-ink-text"
          >
            <Plus size={14} />
          </button>
        </div>
        {calibrating && (
          <div className="pointer-events-auto flex items-center gap-2 rounded-lg border border-accent/30 bg-accent-soft/70 px-3 py-2 text-[11px] text-accent backdrop-blur">
            <ScanLine size={13} />
            Click two points on a known dimension
          </div>
        )}
        {drawing && (
          <div className="pointer-events-auto flex w-56 flex-col gap-2 rounded-lg border border-amber/40 bg-panel/95 p-3 text-[11px] text-ink-text shadow-lg backdrop-blur">
            <span className="text-muted">
              Click start point, then end point to draw a wall.
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={draft.length < 2}
                onClick={() => {
                  onDrawComplete?.(draft.map((point) => [...point]));
                  setDraft([]);
                }}
                className="flex-1 rounded bg-amber px-2 py-1.5 font-semibold text-[#1c1206] transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Finish ({draft.length})
              </button>
              <button
                type="button"
                onClick={() => setDraft([])}
                className="rounded border border-line px-2 py-1.5 text-muted transition hover:text-ink-text"
              >
                Clear
              </button>
            </div>
          </div>
        )}
        {erasing && (
          <div className="pointer-events-auto flex w-56 flex-col gap-2 rounded-lg border border-danger/40 bg-panel/95 p-3 text-[11px] text-ink-text shadow-lg backdrop-blur">
            <span className="text-muted">
              Click walls to select them for removal.
            </span>
            <span className="text-[10px] text-muted">
              Selected: {eraseSelection.length}
            </span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={eraseSelection.length === 0}
                onClick={() => {
                  onEraseApply?.(eraseSelection);
                }}
                className="flex-1 rounded bg-danger px-2 py-1.5 font-semibold text-[#1c1206] transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40"
              >
                Erase selected
              </button>
              <button
                type="button"
                onClick={() => onEraseToggle?.()}
                className="rounded border border-line px-2 py-1.5 text-muted transition hover:text-ink-text"
              >
                Clear selection
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
