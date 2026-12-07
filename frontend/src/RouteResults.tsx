import { useEffect, useRef, useState } from "react";
import type { SavedAnalysis } from "./tripHistory";
import type { GeocodedLocation } from "./geocoding";
import { fetchTruckRoutes, refreshSavedRouteWeather, type RoutedPath, type RouteRiskSummary, type WeatherCheckpoint } from "./routeApi";
import {
  Map as MapLibreMap,
  NavigationControl,
  LngLatBounds,
  setWorkerUrl,
} from "maplibre-gl";
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";

// Vite bundles MapLibre's worker as an explicit asset. Without this, MapLibre
// can derive an empty worker URL from the bundled module and fail at runtime.
setWorkerUrl(maplibreWorkerUrl);
import {
  ArrowLeftOutlined,
  ClockCircleOutlined,
  EnvironmentFilled,
  SafetyOutlined,
} from "@ant-design/icons";
import { Alert, Button, Card, Slider, Tag, Typography, message } from "antd";

const { Text, Title } = Typography;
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
type Risk = "Low" | "Moderate" | "High" | "Severe" | "No Travel";
type Checkpoint = WeatherCheckpoint;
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
const colors: Record<Risk, string> = {
  Low: "#39845b",
  Moderate: "#b78026",
  High: "#d56a2d",
  Severe: "#b83e3e",
  "No Travel": "#7f1d1d",
};
const routeColors: Record<string, string> = {
  route1: "#245c9b",
  route2: "#7c63b6",
  route3: "#2b8a78",
  route4: "#c06b25",
  route5: "#ad435c",
};

function normalizeRoutes(paths: RoutedPath[]): Route[] {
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
function duration(hours: number): string {
  const mins = Math.round(hours * 60),
    h = Math.floor(mins / 60),
    m = mins % 60;
  return m ? h + "h " + m + "m" : h + "h";
}

function adjustedRisk(weatherRisk: Risk, wind: number | null | undefined, cargoLb: number): Risk {
  const levels: Risk[] = ["Low", "Moderate", "High", "Severe", "No Travel"];
  let adjusted: Risk = weatherRisk;
  if (wind != null) {
    if (wind >= 55) adjusted = "No Travel";
    else if (wind >= 45 && cargoLb > 30000) adjusted = "No Travel";
    else if (wind >= 35 && wind < 45 && cargoLb > 40000) adjusted = "Severe";
  }
  return levels[Math.max(levels.indexOf(weatherRisk), levels.indexOf(adjusted))];
}

function routesAtForecastHour(routes: Route[], hour: number, cargoLb: number): Route[] {
  return routes.map((route) => ({
    ...route,
    checkpoints: route.checkpoints.map((checkpoint) => {
      const forecast = checkpoint.hourlyForecast?.[hour];
      const arrivalForecast = checkpoint.arrivalForecast ?? {
        weatherAvailable: checkpoint.weatherAvailable,
        weatherSource: checkpoint.weatherSource,
        weatherDescription: checkpoint.weatherDescription,
        windMph: checkpoint.windMph,
        windGustMph: checkpoint.windGustMph,
        rainInPerHour: checkpoint.rainInPerHour,
        snowInPerHour: checkpoint.snowInPerHour,
        temperatureF: checkpoint.temperatureF,
        precipitationProbability: checkpoint.precipitationProbability,
        weatherCode: checkpoint.weatherCode,
        weatherRisk: checkpoint.weatherRisk,
        risk: checkpoint.risk,
        cargoRiskAdjustment: checkpoint.cargoRiskAdjustment,
        weatherError: checkpoint.weatherError,
        arrivalTime: checkpoint.arrivalTime,
      };
      if (!forecast?.weatherAvailable || !forecast.risk) {
        return {
          ...checkpoint,
          arrivalForecast,
          forecastTime: forecast?.time,
          forecastOffsetHours: hour,
          weatherAvailable: false,
          weatherSource: "Open-Meteo hourly forecast",
          weatherDescription: "Forecast unavailable",
          windMph: null,
          windGustMph: null,
          rainInPerHour: null,
          snowInPerHour: null,
          temperatureF: null,
          precipitationProbability: null,
          weatherCode: null,
          risk: null,
          weatherRisk: null,
          cargoRiskAdjustment: 0,
          weatherError: "Forecast unavailable for this hour.",
        };
      }
      const weatherRisk = forecast.risk as Risk;
      const wind = forecast.windGustMph ?? forecast.windMph;
      const risk = adjustedRisk(weatherRisk, wind, cargoLb);
      return {
        ...checkpoint,
        arrivalForecast,
        forecastTime: forecast.time,
        forecastOffsetHours: hour,
        weatherAvailable: true,
        weatherSource: "Open-Meteo hourly forecast",
        weatherDescription: forecast.weatherDescription ?? "Forecast",
        windMph: forecast.windMph ?? null,
        windGustMph: forecast.windGustMph ?? null,
        rainInPerHour: forecast.rainInPerHour ?? null,
        snowInPerHour: forecast.snowInPerHour ?? null,
        temperatureF: forecast.temperatureF ?? null,
        precipitationProbability: forecast.precipitationProbability ?? null,
        weatherCode: forecast.weatherCode ?? null,
        weatherRisk,
        risk,
        cargoRiskAdjustment: ["Low", "Moderate", "High", "Severe", "No Travel"].indexOf(risk) - ["Low", "Moderate", "High", "Severe", "No Travel"].indexOf(weatherRisk),
        weatherError: null,
      };
    }),
  }));
}

function MapView({
  routes,
  selected,
  origin,
  destination,
  originLocation,
  destinationLocation,
}: {
  routes: Route[];
  selected: string;
  origin: string;
  destination: string;
  originLocation: GeocodedLocation;
  destinationLocation: GeocodedLocation;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const overlayRef = useRef<SVGSVGElement | null>(null);
  const routeRef = useRef(routes);
  const selectedRef = useRef(selected);
  const tripRef = useRef({
    origin,
    destination,
    originLocation,
    destinationLocation,
  });
  useEffect(() => {
    routeRef.current = routes;
    selectedRef.current = selected;
    tripRef.current = {
      origin,
      destination,
      originLocation,
      destinationLocation,
    };
  }, [
    routes,
    selected,
    origin,
    destination,
    originLocation,
    destinationLocation,
  ]);

  useEffect(() => {
    if (!ref.current || mapRef.current) return;
    const map = new MapLibreMap({
      container: ref.current,
      style: "https://tiles.openfreemap.org/styles/liberty",
      center: routeRef.current[0]?.coordinates[0] ?? [-104, 39],
      zoom: 3,
    });
    mapRef.current = map;
    map.addControl(new NavigationControl({ showCompass: false }), "top-right");

    // Draw routes and checkpoint markers in a dedicated SVG overlay. This keeps
    // them visible independently of the basemap's WebGL layer/style ordering.
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "route-map-overlay");
    svg.setAttribute("aria-label", "Routes and weather checkpoints");
    ref.current.appendChild(svg);
    overlayRef.current = svg;
    const popup = document.createElement("div");
    popup.className = "checkpoint-map-popup";
    popup.hidden = true;
    ref.current.appendChild(popup);

    const geometryCache = new Map<string, { coordinates: [number, number][]; cumulative: number[]; total: number }>();
    let popupHideTimer: ReturnType<typeof setTimeout> | undefined;
    const cancelPopupHide = () => {
      if (popupHideTimer) clearTimeout(popupHideTimer);
      popupHideTimer = undefined;
    };
    const schedulePopupHide = () => {
      cancelPopupHide();
      popupHideTimer = setTimeout(() => {
        if (popup.dataset.pinned !== "true") hidePopup();
      }, 180);
    };
    const hidePopup = () => {
      cancelPopupHide();
      popup.hidden = true;
      popup.innerHTML = "";
      popup.dataset.pinned = "";
      activePopupKey = null;
    };
    let activePopupKey: { routeId: string; checkpointId: number; mile: number } | null = null;
    const formatUsTime = (value: string, timezone?: string) => {
      const zone = timezone || "America/New_York";
      try {
        return new Intl.DateTimeFormat("en-US", { timeZone: zone, year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(new Date(value));
      } catch {
        return new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(new Date(value));
      }
    };
    const escapeHtml = (value: unknown) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
    const showPopup = (cp: Checkpoint, point: { x: number; y: number }, routeId?: string) => {
      cancelPopupHide();
      if (routeId) activePopupKey = { routeId, checkpointId: cp.id, mile: cp.mile };
      const isEtaHour = (cp.forecastOffsetHours ?? 0) === 0;
      const weather = isEtaHour ? (cp.arrivalForecast ?? cp) : cp;
      const riskLabel = weather.risk ? `${weather.risk} ${isEtaHour ? "arrival" : "selected-hour"} risk` : `${isEtaHour ? "Arrival" : "Selected-hour"} weather unavailable`;
      const arrivalLabel = formatUsTime(cp.arrivalTime, cp.timezone);
      const selectedTime = cp.forecastTime ? formatUsTime(cp.forecastTime, cp.timezone) : "selected forecast hour unavailable";
      const timeLabel = isEtaHour ? `ETA · ${arrivalLabel}` : `+${cp.forecastOffsetHours}h · ${selectedTime}`;
      const cargoAdjustment = weather.cargoRiskAdjustment
        ? `<span>Cargo adjustment <b>+${weather.cargoRiskAdjustment} risk level${weather.cargoRiskAdjustment === 1 ? "" : "s"}</b></span>`
        : "";
      const weatherRiskLabel = weather.weatherRisk && weather.weatherRisk !== weather.risk
        ? `<span>Weather-only risk <b>${escapeHtml(weather.weatherRisk)}</b></span>`
        : "";
      const weatherDetails = weather.weatherAvailable
        ? `<div class="checkpoint-popup-weather"><span>${escapeHtml(weather.weatherDescription)}</span>${weatherRiskLabel}${cargoAdjustment}<span>Temp <b>${weather.temperatureF == null ? "—" : Math.round(weather.temperatureF) + "°F"}</b></span><span>Wind/gust <b>${weather.windMph == null ? "—" : weather.windMph.toFixed(1)} / ${weather.windGustMph == null ? "—" : weather.windGustMph.toFixed(1)} mph</b></span><span>Rain <b>${weather.rainInPerHour == null ? "—" : weather.rainInPerHour.toFixed(2) + " in/hr"}</b></span><span>Snow <b>${weather.snowInPerHour == null ? "—" : weather.snowInPerHour.toFixed(2) + " in/hr"}</b></span><span>Precip. chance <b>${weather.precipitationProbability == null ? "—" : Math.round(weather.precipitationProbability) + "%"}</b></span></div>`
        : `<div class="checkpoint-popup-note">${escapeHtml(weather.weatherError ?? "Forecast unavailable for the selected hour.")}</div>`;
      const rawLocationName = cp.locationName ?? `Near ${cp.coordinate[1].toFixed(3)}, ${cp.coordinate[0].toFixed(3)}`;
      const locationName = escapeHtml(rawLocationName);
      popup.innerHTML = `<div class="checkpoint-popup-top"><span class="checkpoint-popup-risk" style="background:${weather.risk ? colors[weather.risk] : "#888888"}"></span><strong>${escapeHtml(riskLabel)}</strong><span class="checkpoint-popup-mile">Mile ${cp.mile}</span><button type="button" aria-label="Close checkpoint details">×</button></div><div class="checkpoint-popup-location">${locationName}</div><div class="checkpoint-popup-note">${escapeHtml(timeLabel)}<br>${escapeHtml(weather.weatherSource ?? "No weather source")}</div><section class="checkpoint-popup-arrival"><strong>${isEtaHour ? "Weather at estimated arrival" : `Weather at +${cp.forecastOffsetHours}h`}</strong>${weatherDetails}</section>`;
      popup.hidden = false;
      const mapWidth = map.getContainer().clientWidth;
      const mapHeight = map.getContainer().clientHeight;
      const gap = 16;
      const margin = 12;
      const fullWidth = Math.min(520, mapWidth - margin * 2);
      const fullHeight = mapHeight - margin * 2;
      const sides = [
        { side: "right", room: mapWidth - point.x - gap - margin, axis: "x" },
        { side: "left", room: point.x - gap - margin, axis: "x" },
        { side: "above", room: point.y - gap - margin, axis: "y" },
        { side: "below", room: mapHeight - point.y - gap - margin, axis: "y" },
      ];
      const horizontal = sides.filter((side) => side.axis === "x" && side.room >= 160);
      const vertical = sides.filter((side) => side.axis === "y" && side.room > 0);
      const fittingHorizontal = horizontal.find((side) => side.room >= Math.min(280, fullWidth));
      const fittingVertical = vertical.find((side) => side.room >= Math.min(170, fullHeight));
      const chosen = fittingHorizontal ?? fittingVertical ??
        (horizontal.length ? horizontal.reduce((best, side) => side.room > best.room ? side : best) :
          vertical.reduce((best, side) => side.room > best.room ? side : best));
      // Narrow/short edge spaces constrain the popup itself, not its position,
      // so it remains scrollable and never has to sit on top of the marker.
      popup.style.width = chosen.axis === "x" ? `${Math.min(fullWidth, chosen.room)}px` : `${fullWidth}px`;
      popup.style.maxHeight = chosen.axis === "y" ? `${Math.max(100, Math.min(fullHeight, chosen.room))}px` : `${fullHeight}px`;
      const popupWidth = popup.offsetWidth;
      const popupHeight = popup.offsetHeight;
      let left: number;
      let top: number;
      if (chosen.side === "right") {
        left = point.x + gap;
        top = Math.max(margin, Math.min(point.y - popupHeight / 2, mapHeight - popupHeight - margin));
      } else if (chosen.side === "left") {
        left = point.x - gap - popupWidth;
        top = Math.max(margin, Math.min(point.y - popupHeight / 2, mapHeight - popupHeight - margin));
      } else if (chosen.side === "above") {
        left = Math.max(margin, Math.min(point.x - popupWidth / 2, mapWidth - popupWidth - margin));
        top = point.y - gap - popupHeight;
      } else {
        left = Math.max(margin, Math.min(point.x - popupWidth / 2, mapWidth - popupWidth - margin));
        top = point.y + gap;
      }
      popup.style.left = `${left}px`;
      popup.style.top = `${top}px`;
      popup.querySelector("button")?.addEventListener("click", () => { activePopupKey = null; hidePopup(); });
    };
    popup.addEventListener("mouseenter", cancelPopupHide);
    popup.addEventListener("mouseleave", () => {
      if (popup.dataset.pinned !== "true") schedulePopupHide();
    });

    const draw = () => {
      const currentRoutes = routeRef.current;
      const currentSelected = selectedRef.current;
      const width = map.getContainer().clientWidth;
      const height = map.getContainer().clientHeight;
      svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
      svg.setAttribute("width", String(width));
      svg.setAttribute("height", String(height));
      svg.replaceChildren();

      // Arrowheads show travel direction, while endpoint pins make the trip
      // readable at a glance even when checkpoints are sparse.
      const defs = document.createElementNS(svg.namespaceURI, "defs");
      Object.entries(routeColors).forEach(([routeId, color]) => {
        const marker = document.createElementNS(svg.namespaceURI, "marker");
        marker.setAttribute("id", `route-arrow-${routeId}`);
        marker.setAttribute("markerWidth", "9");
        marker.setAttribute("markerHeight", "9");
        marker.setAttribute("refX", "7");
        marker.setAttribute("refY", "4.5");
        marker.setAttribute("orient", "auto");
        marker.setAttribute("markerUnits", "userSpaceOnUse");
        const arrow = document.createElementNS(svg.namespaceURI, "path");
        arrow.setAttribute("d", "M0,0 L9,4.5 L0,9 Z");
        arrow.setAttribute("fill", color);
        marker.appendChild(arrow);
        defs.appendChild(marker);
      });
      // Heatmap definitions are kept in the same SVG as the routes so the
      // weather layer follows map pan/zoom exactly and remains below markers.
      const heatBlur = document.createElementNS(svg.namespaceURI, "filter");
      heatBlur.setAttribute("id", "weather-heat-blur");
      heatBlur.setAttribute("x", "-40%");
      heatBlur.setAttribute("y", "-40%");
      heatBlur.setAttribute("width", "180%");
      heatBlur.setAttribute("height", "180%");
      const blur = document.createElementNS(svg.namespaceURI, "feGaussianBlur");
      blur.setAttribute("stdDeviation", "8");
      heatBlur.appendChild(blur);
      defs.appendChild(heatBlur);
      svg.appendChild(defs);

      const heatLayer = document.createElementNS(svg.namespaceURI, "g");
      heatLayer.setAttribute("class", "weather-heatmap-layer");
      heatLayer.setAttribute("aria-label", "Interpolated checkpoint weather risk heatmap");
      const unknownHeatColor = "#8995a3";
      const heatColor = (checkpoint: Checkpoint | undefined) =>
        checkpoint?.weatherAvailable && checkpoint.risk ? colors[checkpoint.risk] : unknownHeatColor;
      const addHeatSegment = (
        route: Route,
        segmentIndex: number,
        points: { x: number; y: number }[],
        fromCheckpoint: Checkpoint | undefined,
        toCheckpoint: Checkpoint | undefined,
        opacity: number,
      ) => {
        if (points.length < 2) return;
        const pathData = points.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
        const gradient = document.createElementNS(svg.namespaceURI, "linearGradient");
        const gradientId = `weather-gradient-${route.id}-${segmentIndex}`.replace(/[^a-zA-Z0-9_-]/g, "-");
        gradient.setAttribute("id", gradientId);
        gradient.setAttribute("gradientUnits", "userSpaceOnUse");
        gradient.setAttribute("x1", String(points[0].x));
        gradient.setAttribute("y1", String(points[0].y));
        gradient.setAttribute("x2", String(points[points.length - 1].x));
        gradient.setAttribute("y2", String(points[points.length - 1].y));
        [["0%", heatColor(fromCheckpoint)], ["100%", heatColor(toCheckpoint)]].forEach(([offset, color]) => {
          const stop = document.createElementNS(svg.namespaceURI, "stop");
          stop.setAttribute("offset", offset);
          stop.setAttribute("stop-color", color);
          gradient.appendChild(stop);
        });
        defs.appendChild(gradient);

        const glow = document.createElementNS(svg.namespaceURI, "path");
        glow.setAttribute("d", pathData);
        glow.setAttribute("fill", "none");
        glow.setAttribute("stroke", `url(#${gradientId})`);
        glow.setAttribute("stroke-width", "38");
        glow.setAttribute("stroke-linecap", "round");
        glow.setAttribute("stroke-linejoin", "round");
        glow.setAttribute("opacity", String(opacity));
        glow.setAttribute("filter", "url(#weather-heat-blur)");
        glow.setAttribute("pointer-events", "none");
        heatLayer.appendChild(glow);

        const core = document.createElementNS(svg.namespaceURI, "path");
        core.setAttribute("d", pathData);
        core.setAttribute("fill", "none");
        core.setAttribute("stroke", `url(#${gradientId})`);
        core.setAttribute("stroke-width", "23");
        core.setAttribute("stroke-linecap", "round");
        core.setAttribute("stroke-linejoin", "round");
        core.setAttribute("opacity", String(opacity * 0.62));
        core.setAttribute("pointer-events", "none");
        heatLayer.appendChild(core);
      };

      // Draw the selected route's heat corridor last so it remains legible
      // where alternative routes overlap.
      const heatRoutes = [...currentRoutes].sort(
        (a, b) => Number(a.id === currentSelected) - Number(b.id === currentSelected),
      );
      heatRoutes.forEach((route) => {
        const routeCheckpoints = [...route.checkpoints].sort((a, b) => a.mile - b.mile);
        if (route.coordinates.length < 2 || routeCheckpoints.length === 0) return;
        // Checkpoint mile positions are projected proportionally onto the actual
        // road geometry, then each interval is drawn using the road vertices.
        // This creates a continuous corridor without connecting checkpoints by
        // straight-line chords across bends or cities.
        let geometry = geometryCache.get(route.id);
        if (!geometry || geometry.coordinates !== route.coordinates) {
          const cumulative = [0];
          const milesBetween = (a: [number, number], b: [number, number]) => {
            const rad = Math.PI / 180;
            const lat1 = a[1] * rad, lat2 = b[1] * rad;
            const dLat = (b[1] - a[1]) * rad, dLon = (b[0] - a[0]) * rad;
            const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
            return 3958.8 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(Math.max(0, 1 - h)));
          };
          for (let i = 1; i < route.coordinates.length; i++) {
            cumulative.push(cumulative[i - 1] + milesBetween(route.coordinates[i - 1], route.coordinates[i]));
          }
          geometry = { coordinates: route.coordinates, cumulative, total: cumulative[cumulative.length - 1] };
          geometryCache.set(route.id, geometry);
        }
        const cumulative = geometry.cumulative;
        const geometryMiles = geometry.total;
        if (!geometryMiles) return;
        const checkpoints = [
          { ...routeCheckpoints[0], mile: 0 },
          ...routeCheckpoints,
          { ...routeCheckpoints[routeCheckpoints.length - 1], mile: route.distance },
        ];
        const lowerBound = (target: number) => {
          let low = 0, high = cumulative.length;
          while (low < high) {
            const mid = (low + high) >>> 1;
            if (cumulative[mid] < target) low = mid + 1;
            else high = mid;
          }
          return low;
        };
        const coordinateAtMile = (mile: number) => {
          const target = Math.max(0, Math.min(geometryMiles, (mile / Math.max(route.distance, 0.01)) * geometryMiles));
          const index = Math.max(1, lowerBound(target));
          if (index >= route.coordinates.length) return route.coordinates[route.coordinates.length - 1];
          const start = cumulative[index - 1], span = cumulative[index] - start;
          const ratio = span > 0 ? (target - start) / span : 0;
          return [
            route.coordinates[index - 1][0] + (route.coordinates[index][0] - route.coordinates[index - 1][0]) * ratio,
            route.coordinates[index - 1][1] + (route.coordinates[index][1] - route.coordinates[index - 1][1]) * ratio,
          ] as [number, number];
        };
        const pathPointsBetween = (fromMile: number, toMile: number) => {
          const from = Math.max(0, Math.min(geometryMiles, fromMile / Math.max(route.distance, 0.01) * geometryMiles));
          const to = Math.max(from, Math.min(geometryMiles, toMile / Math.max(route.distance, 0.01) * geometryMiles));
          const points: [number, number][] = [coordinateAtMile(fromMile)];
          const firstVertex = lowerBound(from);
          const afterLastVertex = lowerBound(to);
          for (let i = Math.max(1, firstVertex); i < afterLastVertex && i < route.coordinates.length - 1; i++) {
            if (cumulative[i] > from && cumulative[i] < to) points.push(route.coordinates[i]);
          }
          points.push(coordinateAtMile(toMile));
          return points.map((coordinate) => map.project(coordinate));
        };
        for (let i = 0; i < checkpoints.length - 1; i++) {
          const from = checkpoints[i], to = checkpoints[i + 1];
          if (to.mile <= from.mile) continue;
          const points = pathPointsBetween(from.mile, to.mile);
          const opacity = route.id === currentSelected ? 0.34 : 0.15;
          addHeatSegment(route, i, points, from, to, opacity);
        }
      });
      svg.appendChild(heatLayer);

      currentRoutes.forEach((route) => {
        const active = route.id === currentSelected;
        const step = Math.max(1, Math.ceil(route.coordinates.length / 1200));
        const displayCoordinates = route.coordinates.filter(
          (_, index) => index % step === 0,
        );
        if (
          displayCoordinates[displayCoordinates.length - 1] !==
          route.coordinates[route.coordinates.length - 1]
        ) {
          displayCoordinates.push(route.coordinates[route.coordinates.length - 1]);
        }
        const projected = displayCoordinates.map((coordinate) =>
          map.project(coordinate),
        );
        const d = projected
          .map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`)
          .join(" ");
        const casing = document.createElementNS(svg.namespaceURI, "path");
        casing.setAttribute("d", d);
        casing.setAttribute("fill", "none");
        casing.setAttribute("stroke", "#ffffff");
        casing.setAttribute("stroke-width", active ? "10" : "7");
        casing.setAttribute("stroke-linecap", "round");
        casing.setAttribute("stroke-linejoin", "round");
        casing.setAttribute("opacity", active ? "1" : "0.7");
        svg.appendChild(casing);

        const path = document.createElementNS(svg.namespaceURI, "path");
        path.setAttribute("d", d);
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", routeColors[route.id] ?? "#245c9b");
        path.setAttribute("stroke-width", active ? "6" : "3.5");
        path.setAttribute("stroke-linecap", "round");
        path.setAttribute("stroke-linejoin", "round");
        path.setAttribute("opacity", active ? "1" : "0.58");
        path.setAttribute("marker-end", `url(#route-arrow-${route.id})`);
        svg.appendChild(path);

        route.checkpoints.forEach((cp) => {
          const point = map.project(cp.coordinate);
          const circle = document.createElementNS(svg.namespaceURI, "circle");
          circle.setAttribute("cx", String(point.x));
          circle.setAttribute("cy", String(point.y));
          circle.setAttribute("r", active ? "8" : "5.5");
          const checkpointRiskColor = cp.risk ? colors[cp.risk] : "#888888";
          circle.setAttribute("fill", active ? (routeColors[route.id] ?? "#245c9b") : checkpointRiskColor);
          circle.setAttribute("stroke", active ? "#ffffff" : "#e5e7eb");
          circle.setAttribute("stroke-width", active ? "3" : "1.5");
          circle.setAttribute("opacity", active ? "1" : "0.68");
          circle.setAttribute("class", "route-checkpoint-dot");
          circle.setAttribute("pointer-events", "auto");
          circle.setAttribute("role", "button");
          circle.setAttribute(
            "aria-label",
            `${route.name}, checkpoint ${cp.id}, mile ${cp.mile}, ${cp.risk ?? "weather unavailable"}`,
          );
          const resolveCheckpoint = () =>
            routeRef.current
              .find((item) => item.id === route.id)
              ?.checkpoints.find(
                (item) => item.id === cp.id && item.mile === cp.mile,
              );
          circle.addEventListener("click", (event) => {
            event.stopPropagation();
            const checkpoint = resolveCheckpoint();
            if (!checkpoint) return;
            popup.dataset.pinned = "true";
            showPopup(checkpoint, point, route.id);
          });
          circle.addEventListener("mouseenter", () => {
            const checkpoint = resolveCheckpoint();
            if (checkpoint && popup.dataset.pinned !== "true")
              showPopup(checkpoint, point, route.id);
          });
          circle.addEventListener("mouseleave", () => {
            if (popup.dataset.pinned !== "true") schedulePopupHide();
          });
          svg.appendChild(circle);
          if (active) {
            // Keep the weather severity visible inside the route-coloured halo.
            const riskCore = document.createElementNS(svg.namespaceURI, "circle");
            riskCore.setAttribute("cx", String(point.x));
            riskCore.setAttribute("cy", String(point.y));
            riskCore.setAttribute("r", "3.2");
            riskCore.setAttribute("fill", checkpointRiskColor);
            riskCore.setAttribute("stroke", "#ffffff");
            riskCore.setAttribute("stroke-width", "0.8");
            riskCore.setAttribute("pointer-events", "none");
            svg.appendChild(riskCore);
          }
        });
      });

      const selectedRoute = currentRoutes.find(
        (route) => route.id === currentSelected,
      );
      if (selectedRoute?.coordinates.length) {
        const addEndpoint = (
          coordinate: [number, number],
          label: string,
          kind: "start" | "finish",
        ) => {
          const point = map.project(coordinate);
          const group = document.createElementNS(svg.namespaceURI, "g");
          group.setAttribute("class", `route-endpoint route-endpoint-${kind}`);
          group.setAttribute("transform", `translate(${point.x},${point.y})`);
          const pin = document.createElementNS(svg.namespaceURI, "circle");
          pin.setAttribute("r", "13");
          pin.setAttribute("class", "route-endpoint-pin");
          group.appendChild(pin);
          const letter = document.createElementNS(svg.namespaceURI, "text");
          letter.setAttribute("text-anchor", "middle");
          letter.setAttribute("dy", "4.5");
          letter.setAttribute("class", "route-endpoint-letter");
          letter.textContent = kind === "start" ? "S" : "F";
          group.appendChild(letter);
          const labelWidth = Math.max(74, Math.min(190, label.length * 7 + 24));
          const labelBg = document.createElementNS(svg.namespaceURI, "rect");
          labelBg.setAttribute(
            "x",
            kind === "start" ? "18" : String(-labelWidth - 18),
          );
          labelBg.setAttribute("y", "-14");
          labelBg.setAttribute("width", String(labelWidth));
          labelBg.setAttribute("height", "28");
          labelBg.setAttribute("rx", "7");
          labelBg.setAttribute("class", "route-endpoint-label-bg");
          group.appendChild(labelBg);
          const text = document.createElementNS(svg.namespaceURI, "text");
          text.setAttribute(
            "x",
            kind === "start" ? "30" : String(-labelWidth - 6),
          );
          text.setAttribute("y", "4");
          text.setAttribute("class", "route-endpoint-label");
          text.textContent = label;
          group.appendChild(text);
          svg.appendChild(group);
        };
        addEndpoint(
          selectedRoute.coordinates[0],
          tripRef.current.originLocation.name,
          "start",
        );
        addEndpoint(
          selectedRoute.coordinates[selectedRoute.coordinates.length - 1],
          tripRef.current.destinationLocation.name,
          "finish",
        );
      }
      if (!popup.hidden && activePopupKey) {
        const currentRoute = currentRoutes.find((item) => item.id === activePopupKey?.routeId);
        const currentCheckpoint = currentRoute?.checkpoints.find((item) => item.id === activePopupKey?.checkpointId && item.mile === activePopupKey?.mile);
        if (currentRoute && currentCheckpoint) showPopup(currentCheckpoint, map.project(currentCheckpoint.coordinate), currentRoute.id);
      }
    };

    const fitSelectedRoute = () => {
      const route = routeRef.current.find(
        (item) => item.id === selectedRef.current,
      );
      if (!route?.coordinates.length) return;
      const bounds = route.coordinates.reduce(
        (b, point) => b.extend(point),
        new LngLatBounds(route.coordinates[0], route.coordinates[0]),
      );
      map.fitBounds(bounds, { padding: 75, maxZoom: 8, duration: 450 });
    };

    map.on("load", () => {
      fitSelectedRoute();
      draw();
    });
    map.on("render", draw);
    map.on("resize", draw);
    return () => {
      cancelPopupHide();
      map.remove();
      svg.remove();
      popup.remove();
      mapRef.current = null;
      overlayRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const route = routes.find((item) => item.id === selected);
    if (route?.coordinates.length) {
      const bounds = route.coordinates.reduce(
        (b, point) => b.extend(point),
        new LngLatBounds(route.coordinates[0], route.coordinates[0]),
      );
      map.fitBounds(bounds, { padding: 75, maxZoom: 8, duration: 450 });
    }
    // Trigger a render after selection/data changes so the SVG overlay refreshes.
    map.triggerRepaint();
  }, [routes, selected]);

  return (
    <div
      className="route-map"
      ref={ref}
      aria-label="Geoapify truck route geometry and Open-Meteo weather checkpoints"
    />
  );
}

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
    const routeRequest = savedAnalysis
      ? refreshSavedRouteWeather(trip, savedAnalysis.routes, controller.signal)
      : fetchTruckRoutes(trip, controller.signal);
    routeRequest
      .then((response) => {
        const normalized = normalizeRoutes(response.routes);
        if (response.weather?.originTimezone) setOriginTimezone(response.weather.originTimezone);
        if (response.weather?.forecastStartTime) {
          const parsedForecastStart = new Date(response.weather.forecastStartTime).getTime();
          if (Number.isFinite(parsedForecastStart)) setForecastStartTime(parsedForecastStart);
        }
        setRoutes(normalized);
        setSelected(savedAnalysis?.selectedRouteId ?? response.routeAnalysis?.recommendedRouteId ?? normalized[0]?.id ?? "route1");
        setRecommendedRouteId(response.routeAnalysis?.recommendedRouteId ?? savedAnalysis?.recommendedRouteId ?? null);
        if (savedAnalysis && response.weather?.status !== "available") {
          message.warning("Saved routes loaded, but some fresh weather is unavailable. Unknown checkpoints are not treated as safe.");
        }
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Route calculation failed.");
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [trip, retryKey, savedAnalysis]);

  useEffect(() => {
    if (loading || error || routes.length === 0 || !analysisId) return;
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
  }, [loading, error, routes, selected, recommendedRouteId, forecastHour, forecastStartTime, trip, analysisId, onAutoSave]);

  if (loading) {
    return (
      <section className="route-loading">
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
          Edit trip
        </Button>
        <Title level={1}>Calculating truck routes…</Title>
        <Text type="secondary">
          {savedAnalysis ? "Keeping your saved road routes and refreshing checkpoint weather from Open-Meteo." : "Requesting truck-aware road geometry from Geoapify and hourly checkpoint weather from Open-Meteo."}
        </Text>
      </section>
    );
  }

  if (error) {
    return (
      <section className="route-loading">
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
          Edit trip
        </Button>
        <Title level={1}>Couldn’t calculate routes</Title>
        <Alert type="error" showIcon title={error} />
        <div className="route-error-actions">
          <Button onClick={() => { setError(null); setLoading(true); setRetryKey((key) => key + 1); }}>Retry</Button>
          <Button type="primary" onClick={onBack}>Edit trip</Button>
        </div>
      </section>
    );
  }

  const active = routes.find((route) => route.id === selected) ?? routes[0];
  if (!active) return null;
  const forecastRoutes = routesAtForecastHour(routes, forecastHour, trip.loadWeight);
  const forecastDate = new Date(forecastStartTime + forecastHour * 60 * 60 * 1000);
  const forecastDateLabel = new Intl.DateTimeFormat("en-US", { timeZone: originTimezone, year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(forecastDate);

  return (
    <>
      <div className="results-heading">
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
          {savedAnalysis ? "Recent analyses" : "Edit trip"}
        </Button>
        <Title level={1}>Route options</Title>
      </div>
      {active.notices.length > 0 && (
        <Alert
          className="route-provider-notices"
          type={active.notices.some((notice) =>
            typeof notice === "object" && notice !== null &&
            "severity" in notice && notice.severity === "critical"
          ) ? "error" : "warning"}
          showIcon
          title={active.notices.length + " Geoapify notice(s) for the selected route"}
          description={(
            <ul>
              {active.notices.map((notice, index) => {
                const detail = typeof notice === "object" && notice !== null
                  ? notice as { title?: unknown; code?: unknown; severity?: unknown }
                  : {};
                const title = detail.title ?? detail.code ?? "Provider notice";
                return (
                  <li key={index}>
                    {String(title)}
                    {detail.severity ? " (" + String(detail.severity) + ")" : ""}
                  </li>
                );
              })}
            </ul>
          )}
        />
      )}
      <section className="trip-summary" aria-label="Trip summary">
        <div className="trip-summary-route">
          <span className="trip-summary-label">FROM</span>
          <Text strong>{trip.originLocation.name}</Text>
          <span className="trip-summary-arrow">→</span>
          <span className="trip-summary-label">TO</span>
          <Text strong>{trip.destinationLocation.name}</Text>
        </div>
        <div className="trip-summary-details">
          <div>
            <span>Cargo weight</span>
            <strong>{trip.loadWeight.toLocaleString()} lb</strong>
          </div>
          <div>
            <span>Checkpoint interval</span>
            <strong>Every {trip.checkpointMiles} mi</strong>
          </div>
          <div>
            <span>Departure</span>
            <strong>
              {trip.departureDate.format("MMM D, YYYY")} · {trip.departureTime}
            </strong>
          </div>
        </div>
      </section>
      <div className="results-layout">
        <section className="route-list">
          <div className="route-list-header">
            <Title level={4}>
              {routes.length} route {routes.length === 1 ? "option" : "options"}
            </Title>
            <Text type="secondary">Select a route to highlight it</Text>
          </div>
          {routes.map((route) => (
            <Card
              key={route.id}
              className={
                "route-option " +
                (selected === route.id ? "route-option-selected" : "")
              }
              onClick={() => setSelected(route.id)}
            >
              <div className="route-option-top">
                <span
                  className="route-color-dot"
                  style={{ background: routeColors[route.id] ?? "#245c9b" }}
                />
                <div className="route-option-name">
                  <div className="route-option-title-line">
                    <Text strong>{route.name}</Text>
                    {route.id === recommendedRouteId && <Tag color="green">Recommended</Tag>}
                    {route.riskRank != null && <Tag>Risk rank #{route.riskRank}</Tag>}
                  </div>
                  <Text type="secondary">{route.description}</Text>
                </div>
              </div>
              <div className="route-metrics">
                <div>
                  <Text type="secondary">
                    <EnvironmentFilled /> Distance
                  </Text>
                  <Text strong>{Math.round(route.distance).toLocaleString()} mi</Text>
                </div>
                <div>
                  <Text type="secondary">
                    <ClockCircleOutlined /> Drive time
                  </Text>
                  <Text strong>{duration(route.hours)}</Text>
                </div>
                <div>
                  <Text type="secondary">
                    <SafetyOutlined /> Routing
                  </Text>
                  <Text strong>Truck profile</Text>
                </div>
              </div>
              <div className="route-risk-summary">
                <span>{route.checkpoints.filter((cp) => cp.weatherAvailable).length}/{route.checkpoints.length} forecasts</span>
                <span>{route.riskSummary ? `${route.riskSummary.severeRiskMiles.toLocaleString()} mi Severe+` : "Risk summary unavailable"}</span>
                <span>{route.riskSummary ? `${route.riskSummary.highRiskMiles.toLocaleString()} mi High` : ""}</span>
                <span>{route.riskSummary ? `${route.riskSummary.noTravelMiles.toLocaleString()} mi No Travel` : ""}</span>
                <span>{route.riskSummary ? `Avg risk ${route.riskSummary.averageRiskScore ?? "—"}/4` : ""}</span>
                <span>{route.riskSummary ? `${route.riskSummary.unknownRiskMiles.toLocaleString()} mi unknown` : ""}</span>
              </div>
            </Card>
          ))}
        </section>
        <section className="map-panel">
          <div className="map-panel-header">
            <div>
              <Text strong>Route overview</Text>
              <Text type="secondary">
                S = start · F = finish · arrows show direction · click checkpoints
              </Text>
            </div>
            <div className="map-route-tags">
              {active.id === recommendedRouteId && <Tag color="green">Recommended</Tag>}
              <Tag color="blue">{active.name}</Tag>
            </div>
          </div>
          <div className="forecast-timeline" aria-label="Weather forecast timeline">
            <div className="forecast-timeline-heading">
              <Text strong>Weather forecast</Text>
              <Text type="secondary">{forecastHour === 0 ? "0h · Current baseline" : `+${forecastHour}h`} · {forecastDateLabel}</Text>
            </div>
            <Slider
              min={0}
              max={48}
              step={1}
              value={forecastHour}
              onChange={(value) => setForecastHour(Number(value))}
              marks={{ 0: "0h", 12: "+12h", 24: "+24h", 36: "+36h", 48: "+48h" }}
              aria-label="Select forecast hour"
            />
            <Text type="secondary" className="forecast-timeline-note">0h is the current forecast baseline; move forward up to 48 hours. Checkpoint popups keep their ETA forecast.</Text>
          </div>
          <MapView
            routes={forecastRoutes}
            selected={selected}
            origin={trip.origin}
            destination={trip.destination}
            originLocation={trip.originLocation}
            destinationLocation={trip.destinationLocation}
          />
          <div className="map-summary">
            <div>
              <Text type="secondary">Selected route</Text>
              <Text strong>
                {Math.round(active.distance).toLocaleString()} mi · {duration(active.hours)}
              </Text>
            </div>
            <div>
              <Text type="secondary">Checkpoints</Text>
              <Text strong>{active.checkpoints.length}</Text>
            </div>
            <div>
              <Text type="secondary">High+ / Severe+ miles</Text>
              <Text strong>{active.riskSummary ? `${active.riskSummary.highOrWorseRiskMiles} / ${active.riskSummary.severeRiskMiles} mi` : "Unavailable"}</Text>
            </div>
            <div>
              <Text type="secondary">No Travel miles</Text>
              <Text strong>{active.riskSummary ? `${active.riskSummary.noTravelMiles} mi` : "Unavailable"}</Text>
            </div>
          </div>
          <div className="map-legend">
            <span className="map-legend-note">Checkpoint risk</span>
            {(["Low", "Moderate", "High", "Severe", "No Travel"] as Risk[]).map((risk) => (
              <span key={risk}>
                <i style={{ background: colors[risk] }} />
                {risk}
              </span>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
