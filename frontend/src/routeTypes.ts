import type { GeocodedLocation } from "./geocoding";
import type { RouteRiskSummary, WeatherCheckpoint } from "./routeApiTypes";

export type TripValues = {
  origin: string;
  destination: string;
  loadWeight: number;
  checkpointMiles: number;
  departureDate: { format: (format: string) => string };
  departureTime: string;
  originLocation: GeocodedLocation;
  destinationLocation: GeocodedLocation;
};

export type Risk = "Low" | "Moderate" | "High" | "Severe" | "No Travel";
export type Checkpoint = WeatherCheckpoint;
export type Route = {
  id: string;
  name: string;
  description: string;
  distance: number;
  hours: number;
  checkpoints: Checkpoint[];
  coordinates: [number, number][];
  notices: unknown[];
  riskSummary?: RouteRiskSummary;
  riskRank?: number;
};
