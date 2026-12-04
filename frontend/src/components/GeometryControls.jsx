"use client";

import { useEffect, useState } from "react";
import { Boxes, Layers, Monitor, RotateCcw, Ruler } from "lucide-react";
import { Button, Section, SliderField, Toggle } from "./ui";

export default function GeometryControls({
  geometry,
  onWallHeight,
  thicknessOverride,
  onThicknessOverride,
  layers,
  onLayers,
  wireframe,
  onWireframe,
  section,
  onSection,
  onResetView,
  busy,
}) {
  const [height, setHeight] = useState(geometry?.wall_height_m ?? 3);
  useEffect(() => {
    setHeight(geometry?.wall_height_m ?? 3);
  }, [geometry?.wall_height_m]);

  const hasOverride = thicknessOverride !== null;

  return (
    <div className="space-y-0">
      <Section title="Dimensions" icon={Ruler}>
        <SliderField
          label="Wall height (all walls)"
          value={height}
          min={2.2}
          max={5}
          step={0.05}
          format={(value) => `${Number(value).toFixed(2)} m`}
          onChange={setHeight}
          disabled={busy || !geometry}
        />
        <div className="mt-1 flex justify-end">
          <Button
            variant="secondary"
            className="px-2 py-1 text-[11px]"
            disabled={busy || !geometry || Math.abs(height - (geometry?.wall_height_m ?? 3)) < 0.001}
            onClick={() => onWallHeight(height)}
          >
            Apply height
          </Button>
        </div>

        <div className="mt-2 border-t border-line-soft pt-2">
          <Toggle
            label="Uniform wall thickness"
            hint={
              hasOverride
                ? `Viewport and GLB/OBJ use ${thicknessOverride.toFixed(2)} m; JSON/IFC keep detected values`
                : "Use the thickness detected per wall"
            }
            checked={hasOverride}
            onChange={(checked) => onThicknessOverride(checked ? 0.15 : null)}
          />
          {hasOverride && (
            <SliderField
              label="Thickness"
              value={thicknessOverride}
              min={0.06}
              max={0.4}
              step={0.01}
              format={(value) => `${Number(value).toFixed(2)} m`}
              onChange={onThicknessOverride}
            />
          )}
        </div>
      </Section>

      <Section title="Layers" icon={Layers}>
        <Toggle
          label="Walls"
          checked={layers.walls}
          onChange={(value) => onLayers({ ...layers, walls: value })}
        />
        <Toggle
          label="Floors & rooms"
          checked={layers.floors}
          onChange={(value) => onLayers({ ...layers, floors: value })}
        />
        <Toggle
          label="Ceiling"
          checked={layers.ceilings}
          onChange={(value) => onLayers({ ...layers, ceilings: value })}
        />
        <Toggle
          label="Window glass"
          checked={layers.windows}
          onChange={(value) => onLayers({ ...layers, windows: value })}
        />
        <Toggle
          label="Room labels"
          checked={layers.labels}
          onChange={(value) => onLayers({ ...layers, labels: value })}
        />
      </Section>

      <Section title="Display" icon={Monitor}>
        <Toggle
          label="Wireframe"
          hint="Check the raw wall solids"
          checked={wireframe}
          onChange={onWireframe}
        />
        <Toggle
          label="Section cut"
          hint="Clip the model along the X axis"
          checked={section.enabled}
          onChange={(value) => onSection({ ...section, enabled: value })}
        />
        {section.enabled && (
          <SliderField
            label="Cut position"
            value={section.value}
            min={-15}
            max={15}
            step={0.1}
            format={(value) => `${Number(value).toFixed(1)} m`}
            onChange={(value) => onSection({ ...section, value })}
          />
        )}
        <div className="mt-2 flex gap-2">
          <Button variant="secondary" className="flex-1" onClick={onResetView}>
            <RotateCcw size={12} />
            Reset view
          </Button>
        </div>
      </Section>

      <Section title="Model" icon={Boxes} defaultOpen={false}>
        <dl className="space-y-1.5 text-[11.5px]">
          {[
            ["Walls", geometry?.stats?.walls ?? "—"],
            ["Rooms", geometry?.stats?.rooms ?? "—"],
            ["Doors", geometry?.stats?.doors ?? "—"],
            ["Windows", geometry?.stats?.windows ?? "—"],
            ["Floor area", geometry ? `${geometry.stats.total_floor_area_m2} m²` : "—"],
            ["Wall length", geometry ? `${geometry.stats.total_wall_length_m} m` : "—"],
            [
              "Envelope",
              geometry
                ? `${geometry.bounds.width_m} × ${geometry.bounds.depth_m} m`
                : "—",
            ],
          ].map(([label, value]) => (
            <div key={label} className="flex items-center justify-between">
              <dt className="text-muted">{label}</dt>
              <dd className="font-mono tabular-nums text-ink-text/90">{value}</dd>
            </div>
          ))}
        </dl>
      </Section>
    </div>
  );
}
