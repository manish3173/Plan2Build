"use client";

import { useEffect, useState } from "react";
import { Crosshair, Gauge, Ruler, X } from "lucide-react";
import { Badge, Button, EmptyHint } from "./ui";

export default function CalibrationCard({
  geometry,
  calibrating,
  onToggleCalibrating,
  points,
  onClearPoints,
  onCalibrate,
  busy,
}) {
  const [length, setLength] = useState("");
  const [directScale, setDirectScale] = useState("");
  const [showDirect, setShowDirect] = useState(false);

  useEffect(() => {
    if (points.length === 0) {
      setLength("");
    }
  }, [points.length]);

  useEffect(() => {
    setDirectScale(geometry ? String(geometry.calibration.px_per_m.toFixed(2)) : "");
  }, [geometry?.calibration.px_per_m]);

  if (!geometry) {
    return <EmptyHint>Upload a drawing to set its scale.</EmptyHint>;
  }

  const calibrated = geometry.calibration.calibrated;
  const pixelDistance =
    points.length === 2
      ? Math.hypot(points[1][0] - points[0][0], points[1][1] - points[0][1])
      : null;

  return (
    <div className="space-y-2.5">
      <div className="flex items-center justify-between rounded-md border border-line-soft bg-panel-2/60 px-3 py-2">
        <div>
          <div className="text-[10px] uppercase tracking-wide text-muted">Scale</div>
          <div className="mt-0.5 font-mono text-[13px] tabular-nums text-ink-text">
            {geometry.calibration.px_per_m.toFixed(2)} px / m
          </div>
        </div>
        <Badge tone={calibrated ? "accent" : "warn"}>
          {calibrated ? geometry.calibration.source : "assumed"}
        </Badge>
      </div>

      {!calibrated && (
        <p className="rounded-md border border-warn/30 bg-warn/10 px-2.5 py-2 text-[10.5px] leading-relaxed text-warn">
          Areas and lengths use an estimated {geometry.calibration.px_per_m.toFixed(1)} px/m scale. Calibrate against a
          dimension printed on the drawing before trusting them.
        </p>
      )}

      {!calibrating && points.length === 0 && (
        <div className="flex gap-2">
          <Button
            variant={calibrated ? "secondary" : "primary"}
            className="flex-1"
            onClick={onToggleCalibrating}
            disabled={busy}
          >
            <Crosshair size={12} />
            Calibrate
          </Button>
          <Button variant="ghost" onClick={() => setShowDirect((value) => !value)}>
            <Gauge size={12} />
          </Button>
        </div>
      )}

      {showDirect && (
        <div className="rounded-md border border-line-soft bg-panel-2/50 px-2.5 py-2">
          <div className="text-[10px] uppercase tracking-wide text-muted">
            Set pixels per metre
          </div>
          <div className="mt-1.5 flex gap-1.5">
            <input
              type="number"
              value={directScale}
              step="0.01"
              min="1"
              onChange={(event) => setDirectScale(event.target.value)}
              className="min-w-0 flex-1 rounded border border-line bg-panel px-2 py-1 font-mono text-[11.5px] text-ink-text outline-none focus:border-accent/50"
            />
            <Button
              variant="primary"
              className="px-2 py-1"
              disabled={busy || !(Number(directScale) > 0)}
              onClick={() => onCalibrate({ px_per_m: Number(directScale) })}
            >
              Set
            </Button>
          </div>
        </div>
      )}

      {calibrating && (
        <div className="rounded-md border border-accent/30 bg-accent-soft/40 px-2.5 py-2">
          <div className="flex items-center justify-between">
            <span className="text-[10px] font-semibold uppercase tracking-wide text-accent">
              {points.length === 0
                ? "Click the first end"
                : points.length === 1
                  ? "Click the second end"
                  : "Enter the real length"}
            </span>
            <button
              type="button"
              onClick={() => {
                onClearPoints();
                onToggleCalibrating(false);
              }}
              className="text-muted hover:text-ink-text"
              aria-label="Cancel calibration"
            >
              <X size={12} />
            </button>
          </div>

          {points.length === 2 && (
            <>
              <div className="mt-1 font-mono text-[10.5px] text-muted">
                {pixelDistance.toFixed(1)} px between points
              </div>
              <div className="mt-1.5 flex gap-1.5">
                <div className="flex min-w-0 flex-1 items-center gap-1 rounded border border-line bg-panel px-2 py-1">
                  <input
                    autoFocus
                    type="number"
                    min="0.1"
                    step="0.01"
                    placeholder="e.g. 4.20"
                    value={length}
                    onChange={(event) => setLength(event.target.value)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" && Number(length) > 0) {
                        onCalibrate({
                          p1: points[0],
                          p2: points[1],
                          length_m: Number(length),
                        });
                      }
                    }}
                    className="min-w-0 flex-1 bg-transparent font-mono text-[11.5px] text-ink-text outline-none"
                  />
                  <span className="text-[10px] text-muted">m</span>
                </div>
                <Button
                  variant="primary"
                  className="px-2 py-1"
                  disabled={busy || !(Number(length) > 0)}
                  onClick={() =>
                    onCalibrate({
                      p1: points[0],
                      p2: points[1],
                      length_m: Number(length),
                    })
                  }
                >
                  Apply
                </Button>
              </div>
            </>
          )}

          {points.length === 1 && (
            <p className="mt-1 text-[10px] text-muted">
              The line is measured in page pixels; enter its real length next.
            </p>
          )}
        </div>
      )}

      {!calibrating && points.length === 0 && (
        <p className="flex items-start gap-1.5 text-[10px] leading-relaxed text-muted">
          <Ruler size={11} className="mt-0.5 shrink-0" />
          Pick a dimension you know — a door width or a labelled wall — and enter
          its real length.
        </p>
      )}
    </div>
  );
}
