export type GeocodedLocation = {
  query: string;
  name: string;
  latitude: number;
  longitude: number;
  country?: string;
  admin1?: string;
};

type OpenMeteoResult = {
  name: string;
  latitude: number;
  longitude: number;
  country?: string;
  admin1?: string;
  admin2?: string;
};

type OpenMeteoResponse = {
  results?: OpenMeteoResult[];
};

const GEOCODING_ENDPOINT = "https://geocoding-api.open-meteo.com/v1/search";
const REQUEST_TIMEOUT_MS = 10_000;
const SUGGESTION_COUNT = 6;

function normalize(value: string): string {
  return value
    .toLocaleLowerCase()
    .replace(/[.,]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

async function search(
  query: string,
  signal?: AbortSignal,
): Promise<OpenMeteoResult[]> {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS);
  const requestSignal = signal
    ? AbortSignal.any([signal, timeout])
    : timeout;
  let response: Response;
  try {
    response = await fetch(
      `${GEOCODING_ENDPOINT}?name=${encodeURIComponent(query)}&count=10&language=en&format=json`,
      { signal: requestSignal },
    );
  } catch (error) {
    if (requestSignal.aborted && !signal?.aborted)
      throw new Error("Location search timed out. Check your connection and try again.");
    if (signal?.aborted) throw error;
    throw new Error("Could not reach the location search service. Try again.");
  }
  if (!response.ok)
    throw new Error(`Location search failed (HTTP ${response.status}). Try again.`);
  let data: OpenMeteoResponse;
  try {
    data = (await response.json()) as OpenMeteoResponse;
  } catch {
    throw new Error("The location search returned an unreadable response.");
  }
  return (data.results ?? []).filter(
    (result) =>
      Number.isFinite(result.latitude) &&
      Number.isFinite(result.longitude) &&
      result.name,
  );
}


export async function suggestLocations(
  input: string,
  signal?: AbortSignal,
): Promise<GeocodedLocation[]> {
  const query = input.trim();
  if (query.length < 2) return [];
  const results = await search(query, signal);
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

  let results = await search(query, signal);
  // Open-Meteo's `name` search can reject fully qualified locality strings
  // (for example, "Airoli, Navi Mumbai, India"). Retry the locality alone,
  // then use the remaining query terms to choose the matching region/country.
  if (!results.length && query.includes(",")) {
    const locality = query.split(",")[0].trim();
    if (locality.length >= 2) results = await search(locality, signal);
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
