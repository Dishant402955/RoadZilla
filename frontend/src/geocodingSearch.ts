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

export function normalize(value: string): string {
  return value
    .toLocaleLowerCase()
    .replace(/[.,]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export async function searchLocations(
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


