import type { Route, Risk } from "./routeTypes";
import type { RoutedPath } from "./routeApiTypes";

export const colors: Record<Risk, string> = {
  Low: "#39845b",
  Moderate: "#b78026",
  High: "#d56a2d",
  Severe: "#b83e3e",
  "No Travel": "#7f1d1d",
};
export const routeColors: Record<string, string> = {
  route1: "#245c9b",
  route2: "#7c63b6",
  route3: "#2b8a78",
  route4: "#c06b25",
  route5: "#ad435c",
};

export function normalizeRoutes(paths: RoutedPath[]): Route[] {
  return paths.map((path, index) => {
    const coordinates = path.coordinates.map(
      ([longitude, latitude]) => [longitude, latitude] as [number, number],
    );
    return {
      id: path.id || "route" + (index + 1),
      name: path.name || "Route " + (index + 1),
      description: path.description || "Truck route calculated by Geoapify",
      distance: path.distanceMiles,
      hours: path.durationSeconds / 3600,
      coordinates,
      notices: path.notices ?? [],
      checkpoints: path.checkpoints ?? [],
      riskSummary: path.riskSummary,
      riskRank: path.riskRank,
    };
  });
}
export function duration(hours: number): string {
  const mins = Math.round(hours * 60),
    h = Math.floor(mins / 60),
    m = mins % 60;
  return m ? h + "h " + m + "m" : h + "h";
}

