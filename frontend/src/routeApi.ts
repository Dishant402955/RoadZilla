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
