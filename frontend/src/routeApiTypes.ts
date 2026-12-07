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
  checkpoints?: WeatherCheckpoint[];
  riskSummary?: RouteRiskSummary;
  riskRank?: number;
};

export type WeatherCheckpoint = {
  id: number;
  locationName?: string | null;
  timezone?: string;
  forecastOffsetHours?: number;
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
    originTimezone?: string;
    status?: string;
  };
  warnings: string[];
};
