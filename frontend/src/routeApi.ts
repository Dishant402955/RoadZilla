import type { TripValues } from "./routeTypes";

export type { RouteRiskSummary, RouteAnalysis, RoutedPath, WeatherCheckpoint, RouteResponse } from "./routeApiTypes";
import type { RouteResponse } from "./routeApiTypes";

const DEFAULT_API_BASE = import.meta.env.DEV ? "http://127.0.0.1:8001" : "";
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE).replace(/\/$/, "");

export async function fetchTruckRoutes(
  trip: TripValues,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const departureLocal = `${trip.departureDate.format("YYYY-MM-DD")}T${trip.departureTime}:00`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/routes/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        origin: {
          latitude: trip.originLocation.latitude,
          longitude: trip.originLocation.longitude,
        },
        destination: {
          latitude: trip.destinationLocation.latitude,
          longitude: trip.destinationLocation.longitude,
        },
        departureLocal,
        cargoWeightLb: trip.loadWeight,
        checkpointMiles: trip.checkpointMiles,
      }),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error(
      "Could not reach the RoadZilla routing backend. Start the backend or check VITE_API_BASE_URL.",
    );
  }

  const payload = (await response.json().catch(() => null)) as
    | RouteResponse
    | { error?: string }
    | null;
  if (!response.ok) {
    const message =
      payload && "error" in payload && payload.error
        ? payload.error
        : `Route request failed (HTTP ${response.status}).`;
    throw new Error(message);
  }
  if (
    !payload ||
    !("routes" in payload) ||
    !Array.isArray(payload.routes) ||
    payload.routes.length === 0
  ) {
    throw new Error("Routing backend returned no route alternatives.");
  }
  return payload as RouteResponse;
}


export async function fetchTruckRouteGeometry(
  trip: TripValues,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const departureLocal = `${trip.departureDate.format("YYYY-MM-DD")}T${trip.departureTime}:00`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/routes/geometry/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        origin: {
          latitude: trip.originLocation.latitude,
          longitude: trip.originLocation.longitude,
        },
        destination: {
          latitude: trip.destinationLocation.latitude,
          longitude: trip.destinationLocation.longitude,
        },
        departureLocal,
        cargoWeightLb: trip.loadWeight,
        checkpointMiles: trip.checkpointMiles,
      }),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error(
      "Could not reach the RoadZilla routing backend. Start the backend or check VITE_API_BASE_URL.",
    );
  }

  const payload = (await response.json().catch(() => null)) as
    | RouteResponse
    | { error?: string }
    | null;
  if (!response.ok) {
    const message =
      payload && "error" in payload && payload.error
        ? payload.error
        : `Route request failed (HTTP ${response.status}).`;
    throw new Error(message);
  }
  if (
    !payload ||
    !("routes" in payload) ||
    !Array.isArray(payload.routes) ||
    payload.routes.length === 0
  ) {
    throw new Error("Routing backend returned no route alternatives.");
  }
  return payload as RouteResponse;
}


/** Refresh checkpoint weather/risk for existing route geometry; never asks the
 * routing provider to calculate new road paths. */
export async function refreshSavedRouteWeather(
  trip: TripValues,
  savedRoutes: Array<{
    id: string;
    name: string;
    description: string;
    distance?: number;
    hours?: number;
    distanceMiles?: number;
    durationSeconds?: number;
    coordinates: [number, number][];
    notices: unknown[];
  }>,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const departureLocal = `${trip.departureDate.format("YYYY-MM-DD")}T${trip.departureTime}:00`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/weather/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        departureLocal,
        origin: { latitude: trip.originLocation.latitude, longitude: trip.originLocation.longitude },
        cargoWeightLb: trip.loadWeight,
        checkpointMiles: trip.checkpointMiles,
        routes: savedRoutes.map((route) => ({
          id: route.id,
          name: route.name,
          description: route.description,
          distanceMiles: route.distanceMiles ?? route.distance ?? 0,
          durationSeconds: route.durationSeconds ?? (route.hours ?? 0) * 3600,
          coordinates: route.coordinates,
          notices: route.notices,
        })),
      }),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new Error("Could not refresh weather for the saved routes. Check the RoadZilla backend.");
  }
  const payload = (await response.json().catch(() => null)) as
    | RouteResponse
    | { error?: string }
    | null;
  if (!response.ok) {
    const error = payload && "error" in payload && payload.error
      ? payload.error
      : `Weather refresh failed (HTTP ${response.status}).`;
    throw new Error(error);
  }
  if (!payload || !("routes" in payload) || !Array.isArray(payload.routes) || payload.routes.length !== 3) {
    throw new Error("Weather refresh returned an invalid saved-route response.");
  }
  return payload as RouteResponse;
}

export async function fetchTruckRoutesProgressively(
  trip: TripValues,
  onRoute: (route: RouteResponse["routes"][number]) => void,
  onWeather: (route: RouteResponse["routes"][number], weather: NonNullable<RouteResponse["weather"]>) => void,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const departureLocal = `${trip.departureDate.format("YYYY-MM-DD")}T${trip.departureTime}:00`;
  const response = await fetch(`${API_BASE}/api/routes/stream/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal,
    body: JSON.stringify({
      origin: { latitude: trip.originLocation.latitude, longitude: trip.originLocation.longitude },
      destination: { latitude: trip.destinationLocation.latitude, longitude: trip.destinationLocation.longitude },
      departureLocal,
      cargoWeightLb: trip.loadWeight,
      checkpointMiles: trip.checkpointMiles,
    }),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null) as { error?: string } | null;
    throw new Error(payload?.error ?? `Route request failed (HTTP ${response.status}).`);
  }
  if (!response.body) throw new Error("The server did not provide a progressive route stream.");

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: RouteResponse | null = null;
  const handleEvent = (raw: string) => {
    const line = raw.split("\n").find((part) => part.startsWith("data:"));
    if (!line) return;
    const event = JSON.parse(line.slice(5).trim()) as {
      type: "route" | "weather" | "complete" | "error";
      route?: RouteResponse["routes"][number];
      weather?: NonNullable<RouteResponse["weather"]>;
      result?: RouteResponse;
      error?: string;
    };
    if (event.type === "route" && event.route) onRoute(event.route);
    else if (event.type === "weather" && event.route && event.weather) onWeather(event.route, event.weather);
    else if (event.type === "complete" && event.result) result = event.result;
    else if (event.type === "error") throw new Error(event.error ?? "Progressive route calculation failed.");
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      let boundary = buffer.indexOf("\n\n");
      while (boundary >= 0) {
        handleEvent(buffer.slice(0, boundary));
        buffer = buffer.slice(boundary + 2);
        boundary = buffer.indexOf("\n\n");
      }
      if (done) break;
    }
  } finally {
    reader.releaseLock();
  }
  if (!result) throw new Error("The route stream ended before all three routes were completed.");
  return result;
}
