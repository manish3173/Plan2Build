export function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

export function wallAngle(wall) {
  return Math.atan2(wall.end[1] - wall.start[1], wall.end[0] - wall.start[0]);
}

/**
 * Split a wall into solid boxes around its openings.
 * Returns boxes in wall-local coordinates: offset along the wall, z0..z1 vertical.
 */
export function wallSolids(wall) {
  const length = wall.length_m;
  const height = wall.height_m;
  const solids = [];
  let cursor = 0;

  const openings = [...(wall.openings || [])].sort((a, b) => a.offset_m - b.offset_m);
  for (const opening of openings) {
    const start = clamp(opening.offset_m, 0, length);
    const end = clamp(opening.offset_m + opening.width_m, start, length);
    if (start > cursor + 0.004) {
      solids.push({ offset: cursor, length: start - cursor, z0: 0, z1: height });
    }
    const top = opening.sill_m + opening.height_m;
    if (opening.type === "window" && opening.sill_m > 0.01) {
      solids.push({ offset: start, length: end - start, z0: 0, z1: opening.sill_m });
    }
    if (height > top + 0.01) {
      solids.push({ offset: start, length: end - start, z0: top, z1: height });
    }
    cursor = Math.max(cursor, end);
  }
  if (length > cursor + 0.004) {
    solids.push({ offset: cursor, length: length - cursor, z0: 0, z1: height });
  }
  return solids.filter((s) => s.length > 0.004 && s.z1 - s.z0 > 0.004);
}

export function polygonArea(points) {
  if (!points || points.length < 3) return 0;
  let total = 0;
  for (let i = 0; i < points.length; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    total += x1 * y2 - x2 * y1;
  }
  return Math.abs(total) / 2;
}

export function polygonCentroid(points) {
  if (!points || points.length === 0) return [0, 0];
  let area = 0;
  let cx = 0;
  let cy = 0;
  for (let i = 0; i < points.length; i += 1) {
    const [x1, y1] = points[i];
    const [x2, y2] = points[(i + 1) % points.length];
    const cross = x1 * y2 - x2 * y1;
    area += cross;
    cx += (x1 + x2) * cross;
    cy += (y1 + y2) * cross;
  }
  area *= 0.5;
  if (Math.abs(area) < 1e-9) {
    const n = points.length;
    return [
      points.reduce((sum, p) => sum + p[0], 0) / n,
      points.reduce((sum, p) => sum + p[1], 0) / n,
    ];
  }
  return [cx / (6 * area), cy / (6 * area)];
}

export function pointInPolygon([x, y], polygon) {
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i, i += 1) {
    const [xi, yi] = polygon[i];
    const [xj, yj] = polygon[j];
    const intersects =
      yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi || 1e-12) + xi;
    if (intersects) inside = !inside;
  }
  return inside;
}

export function distanceToSegment(point, a, b) {
  const [px, py] = point;
  const [ax, ay] = a;
  const [bx, by] = b;
  const dx = bx - ax;
  const dy = by - ay;
  const lengthSq = dx * dx + dy * dy;
  if (lengthSq === 0) return Math.hypot(px - ax, py - ay);
  let t = ((px - ax) * dx + (py - ay) * dy) / lengthSq;
  t = clamp(t, 0, 1);
  return Math.hypot(px - (ax + t * dx), py - (ay + t * dy));
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function formatMetres(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${Number(value).toFixed(digits)} m`;
}

export function formatArea(value) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${Number(value).toFixed(2)} m²`;
}
