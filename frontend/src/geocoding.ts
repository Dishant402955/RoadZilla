import { searchLocations, normalize } from "./geocodingSearch";

const SUGGESTION_COUNT = 6;

export type GeocodedLocation = {
  query: string;
  name: string;
  latitude: number;
  longitude: number;
  country?: string;
  admin1?: string;
};

export async function suggestLocations(
  input: string,
  signal?: AbortSignal,
): Promise<GeocodedLocation[]> {
  const query = input.trim();
  if (query.length < 2) return [];
  const results = await searchLocations(query, signal);
  return results.slice(0, SUGGESTION_COUNT).map((result) => ({
    query,
    name: [result.name, result.admin1, result.country]
      .filter(Boolean)
      .join(", "),
    latitude: result.latitude,
    longitude: result.longitude,
    country: result.country,
    admin1: result.admin1,
  }));
}

export async function geocodeLocation(
  input: string,
  signal?: AbortSignal,
): Promise<GeocodedLocation> {
  const query = input.trim();
  if (!query) throw new Error("Enter a city or address to continue.");

  let results = await searchLocations(query, signal);
  // Open-Meteo's `name` search can reject fully qualified locality strings
  // (for example, "Airoli, Navi Mumbai, India"). Retry the locality alone,
  // then use the remaining query terms to choose the matching region/country.
  if (!results.length && query.includes(",")) {
    const locality = query.split(",")[0].trim();
    if (locality.length >= 2) results = await searchLocations(locality, signal);
  }
  if (!results.length) {
    throw new Error(
      `Couldn't find “${query}”. Try a more specific city, town, or postal code.`,
    );
  }

  const normalizedQuery = normalize(query);
  const exact = results.find(
    (result) => normalize(result.name) === normalizedQuery,
  );
  const queryParts = query
    .split(/[;,]/)
    .map(normalize)
    .filter(Boolean);
  const ranked = results
    .map((result) => {
      const fields = [
        result.name,
        result.admin1 ?? "",
        result.admin2 ?? "",
        result.country ?? "",
      ];
      const normalizedFields = fields.map(normalize);
      let score =
        normalize(result.name) === normalize(queryParts[0] ?? "") ? 100 : 0;
      for (const part of queryParts.slice(1)) {
        if (normalizedFields.some((field) => field === part)) score += 30;
        else if (normalizedFields.some((field) => field.includes(part)))
          score += 15;
      }
      return { result, score };
    })
    .sort((a, b) => b.score - a.score);

  if (!exact && queryParts.length > 1) {
    const topScore = ranked[0].score;
    const tiedRegions = new Set(
      ranked
        .filter(({ score }) => score === topScore)
        .map(({ result }) => result.admin1)
        .filter(Boolean),
    );
    if (tiedRegions.size > 1) {
      throw new Error(
        `Found multiple places named “${queryParts[0]}”. Add the state or region (for example, “${queryParts[0]}, Maharashtra, India”).`,
      );
    }
  }

  const result = exact ?? ranked[0].result;
  return {
    query,
    name: [result.name, result.admin1, result.country]
      .filter(Boolean)
      .join(", "),
    latitude: result.latitude,
    longitude: result.longitude,
    country: result.country,
    admin1: result.admin1,
  };
}
