import type { TripValues } from "./RouteResults";

export type RouteRiskSummary = {
  severeRiskMiles: number;
  highRiskMiles: number;
  highOrWorseRiskMiles: number;
  moderateRiskMiles: number;
  lowRiskMiles: number;
  noTravelMiles: number;
  unknownRiskMiles: number;
  averageRiskScore: number | null;
  weatherCoverageComplete: boolean;
  cargoWeightLb: number;
  riskBasis: string;
};

export type RouteAnalysis = {
  recommendedRouteId: string | null;
  rankingStatus: "no_routes" | "available_weather" | "partial_weather" | string;
  cargoWeightLb: number;
  rankingOrder: string[];
  rankingCriteria?: string[];
  cargoAdjustmentPolicy?: string;
};

export type RoutedPath = {
  id: string;
  name: string;
  description: string;
  distanceMiles: number;
  durationSeconds: number;
  coordinates: [number, number][];
  notices: unknown[];
  checkpoints: WeatherCheckpoint[];
  riskSummary?: RouteRiskSummary;
  riskRank?: number;
};

export type WeatherCheckpoint = {
  id: number;
  mile: number;
  coordinate: [number, number];
  arrivalTime: string;
  weatherAvailable: boolean;
  weatherSource: string | null;
  weatherDescription: string;
  windMph: number | null;
  windGustMph: number | null;
  rainInPerHour: number | null;
  snowInPerHour: number | null;
  temperatureF: number | null;
  precipitationProbability: number | null;
  weatherCode: number | null;
  risk: "Low" | "Moderate" | "High" | "Severe" | "No Travel" | null;
  weatherRisk?: "Low" | "Moderate" | "High" | "Severe" | "No Travel" | null;
  cargoRiskAdjustment?: number;
  weatherError: string | null;
  forecastTime?: string;
  arrivalForecast?: {
    weatherAvailable: boolean;
    weatherSource?: string | null;
    weatherDescription?: string;
    windMph?: number | null;
    windGustMph?: number | null;
    rainInPerHour?: number | null;
    snowInPerHour?: number | null;
    temperatureF?: number | null;
    precipitationProbability?: number | null;
    weatherCode?: number | null;
    weatherRisk?: WeatherCheckpoint["risk"];
    risk?: WeatherCheckpoint["risk"];
    cargoRiskAdjustment?: number;
    weatherError?: string | null;
    arrivalTime?: string;
  };
  currentWeather?: {
    weatherAvailable: boolean;
    time?: string | null;
    weatherDescription?: string;
    temperatureF?: number | null;
    windMph?: number | null;
    windGustMph?: number | null;
    rainInPerHour?: number | null;
    snowInPerHour?: number | null;
    weatherCode?: number | null;
    risk?: WeatherCheckpoint["risk"];
  };
  hourlyForecast?: Array<{
    offsetHours: number;
    time: string;
    weatherAvailable: boolean;
    weatherDescription?: string;
    windMph?: number | null;
    windGustMph?: number | null;
    rainInPerHour?: number | null;
    snowInPerHour?: number | null;
    temperatureF?: number | null;
    precipitationProbability?: number | null;
    weatherCode?: number | null;
    risk: WeatherCheckpoint["risk"];
  }>;
};

export type RouteResponse = {
  provider: string;
  vehicleProfile: {
    description: string;
    vehicleType: string;
    grossWeightKg: number;
    currentWeightKg: number;
    heightM: number;
  };
  routes: RoutedPath[];
  routeAnalysis?: RouteAnalysis;
  weather?: {
    forecastStartTime?: string;
    status?: string;
  };
  warnings: string[];
};

const DEFAULT_API_BASE = import.meta.env.DEV ? "http://127.0.0.1:8001" : "";
const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? DEFAULT_API_BASE).replace(/\/$/, "");

export async function fetchTruckRoutes(
  trip: TripValues,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const departure = new Date(
    `${trip.departureDate.format("YYYY-MM-DD")}T${trip.departureTime}:00`,
  );
  if (Number.isNaN(departure.getTime())) {
    throw new Error("Departure date or time is invalid.");
  }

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
        departureTime: departure.toISOString(),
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
    distance: number;
    hours: number;
    coordinates: [number, number][];
    notices: unknown[];
  }>,
  signal?: AbortSignal,
): Promise<RouteResponse> {
  const departure = new Date(
    `${trip.departureDate.format("YYYY-MM-DD")}T${trip.departureTime}:00`,
  );
  if (Number.isNaN(departure.getTime())) throw new Error("Departure date or time is invalid.");

  let response: Response;
  try {
    response = await fetch(`${API_BASE}/api/weather/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal,
      body: JSON.stringify({
        departureTime: departure.toISOString(),
        cargoWeightLb: trip.loadWeight,
        checkpointMiles: trip.checkpointMiles,
        routes: savedRoutes.map((route) => ({
          id: route.id,
          name: route.name,
          description: route.description,
          distanceMiles: route.distance,
          durationSeconds: route.hours * 3600,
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
