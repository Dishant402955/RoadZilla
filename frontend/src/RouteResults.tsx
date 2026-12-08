import { useEffect, useState } from "react";
import type { SavedAnalysis } from "./tripHistory";
import { fetchTruckRoutesProgressively, refreshSavedRouteWeather } from "./routeApi";
import { message } from "antd";
import type { TripValues, Route } from "./routeTypes";
import { normalizeRoutes } from "./routeUtils";
import { routesAtForecastHour } from "./forecastUtils";
import { TripSummary } from "./TripSummary";
import { RouteList } from "./RouteList";
import { MapPanel } from "./MapPanel";
import { RouteResultsHeader } from "./RouteResultsHeader";
import { RouteRequestStatus } from "./RouteRequestStatus";
import { WeatherLoadingOverlay } from "./WeatherProgressBanner";


export default function RouteResults({
  trip,
  onBack,
  savedAnalysis,
  analysisId,
  onAutoSave,
}: {
  trip: TripValues;
  onBack: () => void;
  savedAnalysis?: SavedAnalysis | null;
  analysisId: string;
  onAutoSave: (id: string, record: Omit<SavedAnalysis, "id" | "savedAt">) => Promise<void>;
}) {
  const [routes, setRoutes] = useState<Route[]>([]);
  const [selected, setSelected] = useState("route1");
  const [loading, setLoading] = useState(true);
  const [weatherLoading, setWeatherLoading] = useState(true);
  const [routeCalculationComplete, setRouteCalculationComplete] = useState(false);
  const [routeCount, setRouteCount] = useState(0);
  const [weatherCount, setWeatherCount] = useState(0);
  const [weatherError, setWeatherError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  const [recommendedRouteId, setRecommendedRouteId] = useState<string | null>(null);
  const [forecastHour, setForecastHour] = useState(() => savedAnalysis?.forecastHour ?? 0);
  const [originTimezone, setOriginTimezone] = useState("America/New_York");
  const [forecastStartTime, setForecastStartTime] = useState(() => {
    const start = new Date();
    start.setMinutes(0, 0, 0);
    return start.getTime();
  });

  useEffect(() => {
    const controller = new AbortController();

    async function loadRoutesAndWeather() {
      try {
        if (savedAnalysis) {
          const savedRoutes = savedAnalysis.routes;
          setRoutes(savedRoutes);
          setRouteCount(savedRoutes.length);
          setSelected(savedAnalysis.selectedRouteId ?? savedRoutes[0]?.id ?? "route1");
          setRecommendedRouteId(savedAnalysis.recommendedRouteId ?? null);
          setLoading(false);
          setRouteCalculationComplete(true);
          try {
            const response = await refreshSavedRouteWeather(trip, savedRoutes, controller.signal);
            const normalized = normalizeRoutes(response.routes);
            if (response.weather?.originTimezone) setOriginTimezone(response.weather.originTimezone);
            if (response.weather?.forecastStartTime) {
              const parsedForecastStart = new Date(response.weather.forecastStartTime).getTime();
              if (Number.isFinite(parsedForecastStart)) setForecastStartTime(parsedForecastStart);
            }
            setRoutes(normalized);
            setWeatherCount(normalized.length);
            setSelected((current) => normalized.some((route) => route.id === current) ? current : (response.routeAnalysis?.recommendedRouteId ?? normalized[0]?.id ?? "route1"));
            setRecommendedRouteId(response.routeAnalysis?.recommendedRouteId ?? savedAnalysis.recommendedRouteId ?? null);
            if (response.weather?.status !== "available") {
              message.warning("Saved routes loaded, but some fresh weather is unavailable. Unknown checkpoints are not treated as safe.");
            }
          } catch (reason) {
            if (!controller.signal.aborted) setWeatherError(reason instanceof Error ? reason.message : "Weather calculation failed.");
          } finally {
            if (!controller.signal.aborted) setWeatherLoading(false);
          }
          return;
        }

        const result = await fetchTruckRoutesProgressively(
          trip,
          (route) => {
            const normalizedRoute = normalizeRoutes([route])[0];
            if (!normalizedRoute) return;
            setRoutes((current) => [...current.filter((item) => item.id !== normalizedRoute.id), normalizedRoute]
              .sort((a, b) => Number(a.id.replace("route", "")) - Number(b.id.replace("route", ""))));
            setRouteCount((count) => Math.max(count, Number(route.id.replace("route", "")) || count + 1));
            setLoading(false);
            setSelected((current) => current || normalizedRoute.id);
          },
          (route, weather) => {
            const normalizedRoute = normalizeRoutes([route])[0];
            if (!normalizedRoute) return;
            setRoutes((current) => current.map((item) => item.id === normalizedRoute.id ? normalizedRoute : item));
            setWeatherCount((count) => count + 1);
            if (weather.originTimezone) setOriginTimezone(weather.originTimezone);
            if (weather.forecastStartTime) {
              const parsedForecastStart = new Date(weather.forecastStartTime).getTime();
              if (Number.isFinite(parsedForecastStart)) setForecastStartTime(parsedForecastStart);
            }
          },
          controller.signal,
        );
        const normalized = normalizeRoutes(result.routes);
        setRoutes(normalized);
        setRouteCount(normalized.length);
        setWeatherCount(normalized.filter((route) => Boolean(route.checkpoints?.length)).length);
        setLoading(false);
        setRouteCalculationComplete(true);
        setRecommendedRouteId(result.routeAnalysis?.recommendedRouteId ?? null);
        setSelected(result.routeAnalysis?.recommendedRouteId ?? normalized[0]?.id ?? "route1");
        setWeatherLoading(false);
      } catch (reason) {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Route calculation failed.");
          setLoading(false);
          setWeatherLoading(false);
        }
      }
    }

    void loadRoutesAndWeather();
    return () => controller.abort();
  }, [trip, retryKey, savedAnalysis]);

  useEffect(() => {
    if (loading || !routeCalculationComplete || error || routes.length === 0 || !analysisId) return;
    const record: Omit<SavedAnalysis, "id" | "savedAt"> = {
      trip: {
        origin: trip.origin,
        destination: trip.destination,
        departureDate: trip.departureDate.format("YYYY-MM-DD"),
        departureTime: trip.departureTime,
        loadWeight: trip.loadWeight,
        checkpointMiles: trip.checkpointMiles,
        originLocation: trip.originLocation,
        destinationLocation: trip.destinationLocation,
      },
      routes,
      selectedRouteId: selected,
      recommendedRouteId,
      forecastHour,
      forecastStartTime,
    };
    void onAutoSave(analysisId, record).catch(() => {
      message.error("Could not automatically save this analysis. Browser storage may be unavailable.");
    });
  }, [loading, routeCalculationComplete, error, routes, selected, recommendedRouteId, forecastHour, forecastStartTime, trip, analysisId, onAutoSave]);

  if ((loading && routes.length === 0) || (error && routes.length === 0)) {
    return <RouteRequestStatus loading={loading} error={error} saved={Boolean(savedAnalysis)} onBack={onBack}
      onRetry={() => { setError(null); setWeatherError(null); setWeatherLoading(true); setRoutes([]); setLoading(true); setRouteCalculationComplete(false); setRouteCount(0); setWeatherCount(0); setRetryKey((key) => key + 1); }} />;
  }

  const active = routes.find((route) => route.id === selected) ?? routes[0];
  if (!active) return null;
  const forecastRoutes = routesAtForecastHour(routes, forecastHour, trip.loadWeight);
  const forecastDate = new Date(forecastStartTime + forecastHour * 60 * 60 * 1000);
  const forecastDateLabel = new Intl.DateTimeFormat("en-US", { timeZone: originTimezone, year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(forecastDate);

  return (
    <>
      <RouteResultsHeader saved={Boolean(savedAnalysis)} onBack={onBack} notices={active.notices} />
      <TripSummary trip={trip} />
      {error && <div className="weather-progress-error" role="alert">Route calculation stopped: {error} <button type="button" onClick={() => { setError(null); setWeatherError(null); setWeatherLoading(true); setRoutes([]); setLoading(true); setRouteCalculationComplete(false); setRouteCount(0); setWeatherCount(0); setRetryKey((key) => key + 1); }}>Retry</button></div>}
      {weatherError && <div className="weather-progress-error" role="status">Routes are available, but weather could not be calculated: {weatherError} <button type="button" onClick={() => { setWeatherError(null); setWeatherLoading(true); setRoutes([]); setLoading(true); setRetryKey((key) => key + 1); }}>Retry calculation</button></div>}
      <div className={`route-results-stage${weatherLoading ? " is-calculating" : ""}`}>
        <div className="results-layout">
          <RouteList routes={routes} selected={selected} recommendedRouteId={recommendedRouteId} onSelect={setSelected} />
          <MapPanel active={active} forecastRoutes={forecastRoutes} trip={trip} selected={selected}
            recommendedRouteId={recommendedRouteId} weatherLoading={weatherLoading} forecastHour={forecastHour} forecastDateLabel={forecastDateLabel}
            onForecastChange={setForecastHour} />
        </div>
        {weatherLoading && <WeatherLoadingOverlay routeCount={routeCount} weatherCount={weatherCount} routesLoading={!routeCalculationComplete} />}
      </div>
    </>
  );
}
