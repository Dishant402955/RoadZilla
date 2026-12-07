import Dexie, { type Table } from "dexie";
import type { GeocodedLocation } from "./geocoding";
import type { Route } from "./RouteResults";

export type SavedAnalysis = {
  id: string;
  savedAt: number;
  trip: {
    origin: string;
    destination: string;
    departureDate: string;
    departureTime: string;
    loadWeight: number;
    checkpointMiles: number;
    originLocation: GeocodedLocation;
    destinationLocation: GeocodedLocation;
  };
  routes: Route[];
  selectedRouteId: string;
  recommendedRouteId: string | null;
  forecastHour: number;
  forecastStartTime: number;
};

class RoadZillaDatabase extends Dexie {
  savedAnalyses!: Table<SavedAnalysis, string>;

  constructor() {
    super("RoadZillaLocal");
    this.version(1).stores({ savedAnalyses: "id, savedAt" });
  }
}

const database = new RoadZillaDatabase();

export async function listSavedAnalyses(): Promise<SavedAnalysis[]> {
  return database.savedAnalyses.orderBy("savedAt").reverse().toArray();
}

export async function saveAnalysis(record: SavedAnalysis): Promise<void> {
  await database.savedAnalyses.put(record);
}

export async function deleteAnalysis(id: string): Promise<void> {
  await database.savedAnalyses.delete(id);
}
