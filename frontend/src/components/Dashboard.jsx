"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Box,
  ChevronDown,
  Crosshair,
  Download,
  FileCode2,
  FolderOpen,
  Layers3,
  Loader2,
  PanelTop,
  Pencil,
  RefreshCw,
  ScanLine,
  Sparkles,
  Trash2,
  Upload,
  Eraser,
  X,
} from "lucide-react";
import { api } from "@/services/api";
import { downloadBlob } from "@/utils/geometry";
import TopBar from "./TopBar";
import UploadPanel from "./UploadPanel";
import FloorPlanViewer from "./FloorPlanViewer";
import RoomInspector from "./RoomInspector";
import GeometryControls from "./GeometryControls";
import ExportPanel from "./ExportPanel";
import CalibrationCard from "./CalibrationCard";
import { Badge, Button, Section, Spinner } from "./ui";

const Building3DViewer = dynamic(() => import("./Building3DViewer"), {
  ssr: false,
  loading: () => (
    <div className="flex h-full items-center justify-center gap-2 text-[12px] text-muted">
      <Loader2 size={14} className="spin" />
      Preparing 3D viewport
    </div>
  ),
});

const TABS = [
  { id: "inspect", label: "Inspect", icon: ScanLine },
  { id: "model", label: "Model", icon: Layers3 },
  { id: "export", label: "Export", icon: Download },
];

function StatusBar({ geometry, selected, busy, project }) {
  const room =
    selected?.type === "room"
      ? geometry?.rooms.find((item) => item.id === selected.id)
      : null;
  const wall =
    selected?.type === "wall"
      ? geometry?.walls.find((item) => item.id === selected.id)
      : null;

  return (
    <footer className="flex h-7 shrink-0 items-center gap-4 border-t border-line bg-surface px-4 text-[10.5px] text-muted">
      <span className="flex items-center gap-1.5">
        <span
          className={`h-1.5 w-1.5 rounded-full ${busy ? "bg-warn" : "bg-accent/70"}`}
        />
        {busy || "ready"}
      </span>
      {room && (
        <span className="truncate text-ink-text/80">
          {room.name} · {room.area_m2.toFixed(2)} m² · {room.perimeter_m.toFixed(2)} m perimeter
        </span>
      )}
      {wall && (
        <span className="truncate text-ink-text/80">
          {wall.id} · {wall.length_m.toFixed(2)} m · {wall.thickness_m.toFixed(2)} m thick
        </span>
      )}
      {!room && !wall && geometry && (
        <span>
          {geometry.stats.walls} walls · {geometry.stats.rooms} rooms ·{" "}
          {geometry.stats.total_floor_area_m2.toFixed(1)} m² floor
        </span>
      )}
      <span className="ml-auto font-mono">
        {geometry ? `${geometry.calibration.px_per_m.toFixed(1)} px/m` : "—"}
      </span>
      <span className="font-mono">metres</span>
      {project && <span className="font-mono">#{project.id}</span>}
    </footer>
  );
}

function EmptyViewport({ onUpload, busy }) {
  return (
    <div className="flex h-full items-center justify-center p-8">
      <div className="w-full max-w-lg fade-in">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-lg border border-accent/25 bg-accent/10">
            <Box size={20} className="text-accent" />
          </div>
          <div>
            <h1 className="text-[20px] font-semibold tracking-tight text-ink-text">
              From drawing to building
            </h1>
            <p className="text-[12px] text-muted">
              Detect walls, rooms and openings, then walk the result in 3D.
            </p>
          </div>
        </div>

        <div className="rounded-lg border border-line bg-panel/70 p-4">
          <UploadPanel onUpload={onUpload} busy={busy} />
        </div>

        <div className="mt-5 grid grid-cols-3 gap-2 text-[10.5px] text-muted">
          {[
            ["1 · Detect", "OpenCV reads walls, gaps and rooms"],
            ["2 · Verify", "Every detection has a confidence"],
            ["3 · Build", "Extrude, inspect, export"],
          ].map(([title, body]) => (
            <div key={title} className="rounded-md border border-line-soft bg-panel/40 px-2.5 py-2">
              <div className="mb-0.5 font-medium text-ink-text/80">{title}</div>
              {body}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function Dashboard() {
  const [bundle, setBundle] = useState(null);
  const [projects, setProjects] = useState([]);
  const [online, setOnline] = useState(null);
  const [ifc, setIfc] = useState(null);
  const [busy, setBusy] = useState(null);
  const [toast, setToast] = useState(null);
  const [view, setView] = useState("3d");
  const [preset, setPreset] = useState("iso");
  const [viewNonce, setViewNonce] = useState(0);
  const [selected, setSelected] = useState(null);
  const [tab, setTab] = useState("inspect");
  const [showOverlay, setShowOverlay] = useState(true);
  const [calibrating, setCalibrating] = useState(false);
  const [calPoints, setCalPoints] = useState([]);
  const [drawingRoom, setDrawingRoom] = useState(false);
  const [erasing, setErasing] = useState(false);
  const [eraseSelection, setEraseSelection] = useState([]);
  const [layers, setLayers] = useState({
    walls: true,
    floors: true,
    ceilings: false,
    windows: true,
    labels: true,
  });
  const [wireframe, setWireframe] = useState(false);
  const [section, setSection] = useState({ enabled: false, value: 0 });
  const [thicknessOverride, setThicknessOverride] = useState(null);
  const [warningsDismissed, setWarningsDismissed] = useState(false);
  const [rightOpen, setRightOpen] = useState(false);

  const viewerRef = useRef(null);
  const toastTimer = useRef(null);

  const project = bundle?.project ?? null;
  const geometry = bundle?.geometry ?? null;

  const notify = useCallback((message, tone = "info") => {
    setToast({ message, tone });
    if (toastTimer.current) clearTimeout(toastTimer.current);
    toastTimer.current = setTimeout(() => setToast(null), 4500);
  }, []);

  const refreshProjects = useCallback(async () => {
    const list = await api.listProjects();
    setProjects(list);
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [health, status, list] = await Promise.all([
          api.health(),
          api.exportStatus(),
          api.listProjects(),
        ]);
        if (cancelled) return;
        setOnline(health.status === "ok");
        setIfc(status.ifc);
        setProjects(list);
        if (list.length > 0) {
          const latest = await api.getProject(list[0].id);
          if (!cancelled) setBundle(latest);
        }
      } catch (error) {
        if (!cancelled) {
          setOnline(false);
          notify(
            `Backend unavailable at ${api.base}. Start it with uvicorn.`,
            "error",
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [notify]);

  useEffect(() => {
    if (!selected) return;
    const exists =
      selected.type === "room"
        ? geometry?.rooms.some((room) => room.id === selected.id)
        : geometry?.walls.some((wall) => wall.id === selected.id);
    if (!exists) setSelected(null);
  }, [geometry, selected]);

  useEffect(() => {
    setWarningsDismissed(false);
    setCalPoints([]);
    setCalibrating(false);
    setDrawingRoom(false);
  }, [project?.id]);

  useEffect(() => {
    function onKey(event) {
      if (event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement) {
        return;
      }
      if (event.key === "2") setView("2d");
      if (event.key === "3") setView("3d");
      if (event.key === "Escape") {
        setSelected(null);
        setCalibrating(false);
        setCalPoints([]);
        setDrawingRoom(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const withBusy = useCallback(
    async (label, action, success) => {
      setBusy(label);
      try {
        const result = await action();
        if (result?.geometry) setBundle(result);
        if (success) notify(success, "success");
        return result;
      } catch (error) {
        notify(error.message || "Something went wrong", "error");
        return null;
      } finally {
        setBusy(null);
      }
    },
    [notify],
  );

  const openProject = (id) =>
    withBusy("Opening project", () => api.getProject(id));

  const handleUpload = (file) =>
    withBusy(
      "Reading drawing",
      async () => {
        const created = await api.uploadProject(file);
        setBundle(created);
        const processed = await api.processProject(created.project.id, {
          page: 0,
          wall_height_m: 3,
        });
        await refreshProjects();
        setView("2d");
        return processed;
      },
      "Drawing processed — verify the detection overlay",
    );

  const handleReprocess = (pageOverride) =>
    withBusy(
      "Detecting geometry",
      () =>
        api.processProject(project.id, {
          page: pageOverride ?? project?.source?.page ?? 0,
          wall_height_m: geometry?.wall_height_m ?? 3,
          min_room_area_m2: 1.5,
        }),
      "Detection updated",
    );

  const handleCalibrate = async (payload) => {
    const result = await withBusy(
      "Recalibrating",
      () => api.calibrate(project.id, payload),
      "Scale updated",
    );
    if (result) {
      setCalPoints([]);
      setCalibrating(false);
    }
  };

  const handleRenameRoom = (roomId, name) =>
    withBusy("Saving room", () => api.updateRoom(project.id, roomId, { name }), "Room renamed");

  const handleOpeningChange = (openingId, patch) =>
    withBusy("Saving opening", () => api.updateOpening(project.id, openingId, patch), "Opening updated");

  const handleWallThickness = (wallId, thickness) =>
    withBusy(
      "Saving wall",
      () => api.updateWall(project.id, wallId, { thickness_m: thickness }),
      "Wall updated",
    );

  const handleWallHeight = (height) =>
    withBusy(
      "Applying wall height",
      () => api.updateProject(project.id, { wall_height_m: height }),
      "Wall height applied",
    );

  const handleProjectRename = async (name) => {
    const result = await withBusy("Renaming project", () =>
      api.updateProject(project.id, { name }),
    );
    if (result) await refreshProjects();
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this project and its drawing?")) return;
    const ok = await withBusy("Deleting project", () => api.deleteProject(id));
    if (ok !== null) {
      if (project?.id === id) setBundle(null);
      await refreshProjects();
      notify("Project deleted");
    }
  };

  const handleExport = async (format) => {
    if (!project) return;
    if (format === "glb" || format === "obj") {
      setBusy(`Exporting ${format.toUpperCase()}`);
      try {
        if (view !== "3d") {
          setView("3d");
        }
        // Wait for the dynamically imported 3D viewer to mount, up to 5s.
        let waited = 0;
        while (!viewerRef.current && waited < 5000) {
          await new Promise((resolve) => setTimeout(resolve, 100));
          waited += 100;
        }
        if (!viewerRef.current) {
          throw new Error("3D viewer did not mount in time — try again");
        }
        if (format === "glb") await viewerRef.current.exportGLB();
        else viewerRef.current.exportOBJ();
        notify(`${format.toUpperCase()} exported`, "success");
      } catch (error) {
        notify(error.message || "Export failed", "error");
      } finally {
        setBusy(null);
      }
      return;
    }
    if (format === "json") {
      const link = document.createElement("a");
      link.href = api.jsonUrl(project.id);
      link.rel = "noopener";
      document.body.appendChild(link);
      link.click();
      link.remove();
      return;
    }
    if (format === "ifc") {
      setBusy("Exporting IFC");
      try {
        const response = await fetch(api.ifcUrl(project.id));
        if (!response.ok) {
          const body = await response.json().catch(() => null);
          throw new Error(body?.detail || `IFC export failed (${response.status})`);
        }
        const blob = await response.blob();
        downloadBlob(blob, `${project.id}-model.ifc`);
        notify("IFC exported", "success");
      } catch (error) {
        notify(error.message, "error");
      } finally {
        setBusy(null);
      }
    }
  };

  const handleCanvasClick = ({ x, y }) => {
    setCalPoints((points) => (points.length >= 2 ? [[x, y]] : [...points, [x, y]]));
  };

  const handleWallDrawn = async ([[x1, y1], [x2, y2]]) => {
    if (!project) return;
    const ppm = geometry?.calibration?.px_per_m || 100;
    const thicknessM = project?.settings?.wall_thickness_m ?? 0.15;
    const heightM = project?.settings?.wall_height_m ?? 3.0;
    const result = await withBusy(
      "Adding wall",
      () =>
        api.createWall(project.id, {
          x1,
          y1,
          x2,
          y2,
          thickness_m: thicknessM,
          height_m: heightM,
        }),
      "Wall added",
    );
    if (result) {
      setDrawingRoom(false);
      const added = (result.geometry?.walls ?? []).find(
        (w) =>
          Math.abs(w.x1 - x1) < 1 &&
          Math.abs(w.y1 - y1) < 1 &&
          Math.abs(w.x2 - x2) < 1 &&
          Math.abs(w.y2 - y2) < 1,
      );
      if (added) setSelected({ type: "wall", id: added.id });
    }
  };

  const handleEraseComplete = async (wallIds) => {
    if (!project) return;
    setErasing(false);
    setEraseSelection([]);
    const result = await withBusy(
      "Erasing walls",
      () => api.eraseLines(project.id, wallIds, project.source?.page ?? 0),
      "Walls erased — re-detecting rooms",
    );
    if (result) {
      setSelected(null);
    }
  };

  const handleDeleteRoom = (roomId) => {
    if (!project) return;
    if (!window.confirm("Delete this room outline?")) return;
    withBusy("Deleting room", () => api.deleteRoom(project.id, roomId), "Room deleted");
  };

  const renderGeometry = useMemo(() => {
    if (!geometry) return null;
    if (thicknessOverride === null) return geometry;
    return {
      ...geometry,
      walls: geometry.walls.map((wall) => ({
        ...wall,
        thickness_m: thicknessOverride,
      })),
    };
  }, [geometry, thicknessOverride]);

  const warnings = geometry?.warnings ?? [];
  const pages = project?.source?.pages ?? 1;

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-ink text-ink-text">
      <TopBar
        project={project}
        onRename={handleProjectRename}
        view={view}
        onView={setView}
        preset={preset}
        onPreset={setPreset}
        onToggleInspector={() => setRightOpen((value) => !value)}
        online={online}
      />

      <div className="relative flex min-h-0 flex-1">
        <aside className="flex w-[286px] shrink-0 flex-col overflow-y-auto border-r border-line bg-panel">
          <Section title="Projects" icon={FolderOpen} defaultOpen>
            <div className="space-y-1">
              {projects.length === 0 && (
                <p className="px-1 py-2 text-[11px] text-muted">
                  No saved projects yet.
                </p>
              )}
              {projects.map((item) => (
                <div
                  key={item.id}
                  className={`group flex items-center gap-2 rounded-md border px-2 py-1.5 transition ${
                    project?.id === item.id
                      ? "border-accent/25 bg-accent/5"
                      : "border-transparent hover:border-line hover:bg-panel-2"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => openProject(item.id)}
                    className="min-w-0 flex-1 text-left"
                  >
                    <span className="block truncate text-[12px] text-ink-text/90">
                      {item.name}
                    </span>
                    <span className="block font-mono text-[9.5px] text-muted">
                      {item.processed ? `${item.rooms} rooms` : "not processed"} · {item.id}
                    </span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(item.id)}
                    className="rounded p-1 text-muted/0 transition group-hover:text-muted hover:bg-danger/10 hover:text-danger"
                    aria-label={`Delete ${item.name}`}
                  >
                    <Trash2 size={11} />
                  </button>
                </div>
              ))}
            </div>
          </Section>

          <Section title="Import drawing" icon={Upload}>
            <UploadPanel
              onUpload={handleUpload}
              busy={busy}
              project={project}
            />
          </Section>

          <Section title="Calibration" icon={Crosshair}>
            <CalibrationCard
              geometry={geometry}
              calibrating={calibrating}
              onToggleCalibrating={() => {
                setCalibrating((value) => !value);
                setCalPoints([]);
                setDrawingRoom(false);
                setView("2d");
              }}
              points={calPoints}
              onClearPoints={() => setCalPoints([])}
              onCalibrate={handleCalibrate}
              busy={busy}
            />
          </Section>

          <Section title="Detection" icon={ScanLine}>
            {geometry ? (
              <div className="space-y-2.5">
                <div className="grid grid-cols-2 gap-1.5">
                  {[
                    ["Walls", geometry.stats.walls],
                    ["Rooms", geometry.stats.rooms],
                    ["Doors", geometry.stats.doors],
                    ["Windows", geometry.stats.windows],
                  ].map(([label, value]) => (
                    <div
                      key={label}
                      className="flex items-center justify-between rounded border border-line-soft bg-panel-2/50 px-2 py-1.5"
                    >
                      <span className="text-[10.5px] text-muted">{label}</span>
                      <span className="font-mono text-[12px] tabular-nums">{value}</span>
                    </div>
                  ))}
                </div>

                {pages > 1 && (
                  <label className="flex items-center justify-between gap-2 text-[11px] text-muted">
                    PDF page
                    <select
                      value={project?.source?.page ?? 0}
                      disabled={Boolean(busy)}
                      onChange={(event) => handleReprocess(Number(event.target.value))}
                      className="rounded border border-line bg-panel-2 px-2 py-1 text-[11px] text-ink-text outline-none"
                    >
                      {Array.from({ length: pages }, (_, index) => (
                        <option key={index} value={index}>
                          {index + 1} / {pages}
                        </option>
                      ))}
                    </select>
                  </label>
                )}

                <Button
                  variant="secondary"
                  className="w-full"
                  onClick={() => handleReprocess()}
                  disabled={Boolean(busy)}
                >
                  {busy ? <Spinner size={12} /> : <RefreshCw size={12} />}
                  Re-run detection
                </Button>
                <p className="text-[10px] leading-relaxed text-muted">
                  OpenCV pipeline: adaptive threshold → line masks → Hough →
                  centreline merge → planar room faces.
                </p>
              </div>
            ) : (
              <p className="text-[11px] text-muted">
                Load a drawing to see detection results.
              </p>
            )}
          </Section>

          {warnings.length > 0 && (
            <div className="mt-auto p-3">
              <div className="rounded-md border border-warn/25 bg-warn/5 p-2.5">
                <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-warn">
                  <AlertTriangle size={11} /> Check these
                </div>
                <ul className="space-y-1 text-[10px] leading-relaxed text-warn/80">
                  {warnings.slice(0, 4).map((warning, index) => (
                    <li key={index}>· {warning}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </aside>

        <main className="relative flex min-w-0 flex-1 flex-col bg-ink">
          {warnings.length > 0 && !warningsDismissed && (
            <div className="flex items-start gap-2 border-b border-warn/20 bg-warn/[0.06] px-4 py-1.5 text-[10.5px] text-warn">
              <AlertTriangle size={12} className="mt-0.5 shrink-0" />
              <span className="flex-1 leading-relaxed">{warnings[0]}</span>
              <button
                type="button"
                onClick={() => setWarningsDismissed(true)}
                className="text-warn/60 hover:text-warn"
                aria-label="Dismiss warning"
              >
                <X size={12} />
              </button>
            </div>
          )}

          <div className="relative min-h-0 flex-1">
            {!project ? (
              <EmptyViewport
                onUpload={handleUpload}
                busy={busy}
              />
            ) : view === "2d" ? (
              <>
                <div className="pointer-events-none absolute left-4 top-4 z-10 flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setShowOverlay((value) => !value)}
                    className={`pointer-events-auto flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] backdrop-blur transition ${
                      showOverlay
                        ? "border-accent/30 bg-accent/10 text-accent"
                        : "border-line bg-panel/90 text-muted hover:text-ink-text"
                    }`}
                  >
                    <Layers3 size={12} />
                    {showOverlay ? "Detections on" : "Detections off"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setDrawingRoom((value) => !value);
                      setCalibrating(false);
                      setCalPoints([]);
                    }}
                    className={`pointer-events-auto flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] backdrop-blur transition ${
                      drawingRoom
                        ? "border-amber/40 bg-amber/10 text-amber"
                        : "border-line bg-panel/90 text-muted hover:text-ink-text"
                    }`}
                  >
                    <Pencil size={12} />
                    {drawingRoom ? "Drawing wall" : "Draw wall"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setErasing((prev) => {
                        const next = !prev;
                        if (!next) setEraseSelection([]);
                        if (!prev) setDrawingRoom(false);
                        return next;
                      });
                    }}
                    className={`pointer-events-auto flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] backdrop-blur transition ${
                      erasing
                        ? "border-danger/40 bg-danger/10 text-danger"
                        : "border-line bg-panel/90 text-muted hover:text-ink-text"
                    }`}
                  >
                    <Eraser size={12} />
                    {erasing ? "Erasing" : "Erase lines"}
                  </button>
                  {project.source?.kind === "pdf" && (
                    <span className="pointer-events-auto rounded-md border border-line bg-panel/90 px-2 py-1.5 text-[10.5px] text-muted backdrop-blur">
                      Page {(project.source.page ?? 0) + 1} / {project.source.pages}
                    </span>
                  )}
                </div>
                <FloorPlanViewer
                  geometry={geometry}
                  pageUrl={api.pageUrl(project.id, project.source?.page ?? 0)}
                  selected={selected}
                  onSelect={setSelected}
                  showOverlay={showOverlay}
                  calibrating={calibrating}
                  calibrationPoints={calPoints}
                  onCanvasClick={handleCanvasClick}
                  drawing={drawingRoom}
                  onDrawComplete={handleWallDrawn}
                  wallThicknessM={project?.settings?.wall_thickness_m ?? 0.15}
                  erasing={erasing}
                  eraseSelection={eraseSelection}
                  onEraseToggle={(wallId) => {
                    if (wallId === undefined) {
                      setEraseSelection([]);
                      return;
                    }
                    setEraseSelection((prev) =>
                      prev.includes(wallId)
                        ? prev.filter((id) => id !== wallId)
                        : [...prev, wallId],
                    );
                  }}
                  onEraseApply={handleEraseComplete}
                />
              </>
            ) : renderGeometry ? (
              <Building3DViewer
                ref={viewerRef}
                geometry={renderGeometry}
                selected={selected}
                onSelect={setSelected}
                layers={layers}
                wireframe={wireframe}
                section={section}
                preset={preset}
                viewNonce={viewNonce}
                onError={(error) => notify(error.message || "3D error", "error")}
              />
            ) : (
              <div className="flex h-full flex-col items-center justify-center gap-2 text-[12px] text-muted">
                <PanelTop size={22} className="text-muted/60" />
                No 3D geometry yet. Run detection first.
              </div>
            )}
          </div>

          <StatusBar
            geometry={geometry}
            selected={selected}
            busy={busy}
            project={project}
          />
        </main>

        <aside
          className={`absolute inset-y-0 right-0 z-30 flex w-[310px] shrink-0 flex-col border-l border-line bg-panel shadow-2xl transition-transform duration-200 lg:static lg:z-auto lg:w-[318px] lg:translate-x-0 lg:shadow-none ${
            rightOpen ? "translate-x-0" : "translate-x-full"
          }`}
        >
          <div className="flex shrink-0 items-center gap-1 border-b border-line px-2 py-1.5">
            {TABS.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`flex flex-1 items-center justify-center gap-1.5 rounded px-2 py-1.5 text-[11px] transition ${
                  tab === id
                    ? "bg-panel-2 text-ink-text"
                    : "text-muted hover:text-ink-text/80"
                }`}
              >
                <Icon size={12} />
                {label}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setRightOpen(false)}
              className="ml-1 rounded p-1.5 text-muted hover:bg-panel-2 hover:text-ink-text lg:hidden"
              aria-label="Close inspector"
            >
              <X size={13} />
            </button>
          </div>

          <div className="min-h-0 flex-1 overflow-y-auto">
            {tab === "inspect" && (
              <div className="p-4">
                <RoomInspector
                  geometry={geometry}
                  selected={selected}
                  onSelect={setSelected}
                  onRenameRoom={handleRenameRoom}
                  onDeleteRoom={handleDeleteRoom}
                  onOpeningChange={handleOpeningChange}
                  onWallThickness={handleWallThickness}
                  busy={Boolean(busy)}
                />
              </div>
            )}
            {tab === "model" && (
              <GeometryControls
                geometry={geometry}
                onWallHeight={handleWallHeight}
                thicknessOverride={thicknessOverride}
                onThicknessOverride={setThicknessOverride}
                layers={layers}
                onLayers={setLayers}
                wireframe={wireframe}
                onWireframe={setWireframe}
                section={section}
                onSection={setSection}
                onResetView={() => {
                  setPreset("iso");
                  setViewNonce((value) => value + 1);
                }}
                busy={Boolean(busy)}
              />
            )}
            {tab === "export" && (
              <div className="p-4">
                <ExportPanel
                  geometry={geometry}
                  ifc={ifc}
                  busy={Boolean(busy)}
                  onExport={handleExport}
                />
              </div>
            )}
          </div>
        </aside>
      </div>

      {toast && (
        <div
          className={`fixed bottom-4 right-4 z-50 max-w-sm rounded-md border px-3.5 py-2.5 text-[11.5px] shadow-2xl fade-in ${
            toast.tone === "error"
              ? "border-danger/40 bg-[#1c1113] text-danger"
              : toast.tone === "success"
                ? "border-accent/30 bg-[#0d1a18] text-accent"
                : "border-line bg-panel text-ink-text"
          }`}
        >
          {toast.message}
        </div>
      )}
    </div>
  );
}
