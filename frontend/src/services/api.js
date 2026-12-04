const BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const TIMEOUT_MS = 30000;

async function request(path, options = {}) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(`${BASE}${path}`, {
      cache: "no-store",
      signal: controller.signal,
      ...options,
    });
    const contentType = response.headers.get("content-type") || "";
    let body = null;
    if (contentType.includes("application/json")) {
      body = await response.json().catch(() => null);
    } else {
      body = await response.text().catch(() => "");
    }
    if (!response.ok) {
      const detail =
        (body && typeof body === "object" && body.detail) ||
        (typeof body === "string" && body) ||
        `Request failed (${response.status})`;
      const error = new Error(
        typeof detail === "string" ? detail : JSON.stringify(detail),
      );
      error.status = response.status;
      throw error;
    }
    return body;
  } finally {
    clearTimeout(timeoutId);
  }
}

export const api = {
  base: BASE,

  asset(path) {
    if (!path) return null;
    if (path.startsWith("http")) return path;
    return `${BASE}${path}`;
  },

  health() {
    return request("/api/health");
  },

  listProjects() {
    return request("/api/projects");
  },

  getProject(id) {
    return request(`/api/projects/${id}`);
  },

  uploadProject(file, name) {
    const form = new FormData();
    form.append("file", file);
    if (name) form.append("name", name);
    return request("/api/projects", { method: "POST", body: form });
  },

  processProject(id, options) {
    return request(`/api/projects/${id}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(options),
    });
  },

  calibrate(id, payload) {
    return request(`/api/projects/${id}/calibration`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updateProject(id, payload) {
    return request(`/api/projects/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updateRoom(id, roomId, payload) {
    return request(`/api/projects/${id}/rooms/${roomId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  createRoom(id, payload) {
    return request(`/api/projects/${id}/rooms`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  createWall(id, payload) {
    return request(`/api/projects/${id}/walls`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  deleteRoom(id, roomId) {
    return request(`/api/projects/${id}/rooms/${roomId}`, { method: "DELETE" });
  },

  updateOpening(id, openingId, payload) {
    return request(`/api/projects/${id}/openings/${openingId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updateWall(id, wallId, payload) {
    return request(`/api/projects/${id}/walls/${wallId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  eraseLines(id, wallIds, page) {
    return request(`/api/projects/${id}/erase`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ wall_ids: wallIds, page }),
    });
  },

  deleteProject(id) {
    return request(`/api/projects/${id}`, { method: "DELETE" });
  },

  exportStatus() {
    return request("/api/export/status");
  },

  jsonUrl(id) {
    return `${BASE}/api/projects/${id}/export.json`;
  },

  ifcUrl(id) {
    return `${BASE}/api/export/ifc/${id}`;
  },

  pageUrl(id, page = 0) {
    return `${BASE}/api/projects/${id}/page/${page}.png`;
  },

  overlayUrl(id) {
    return `${BASE}/api/projects/${id}/overlay.png`;
  },
};
