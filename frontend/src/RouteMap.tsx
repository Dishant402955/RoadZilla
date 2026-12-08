import { useEffect, useRef } from "react";
import {
  Map as MapLibreMap,
  NavigationControl,
  LngLatBounds,
  setWorkerUrl,
} from "maplibre-gl";
import maplibreWorkerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import type { Route, Checkpoint } from "./routeTypes";
import type { GeocodedLocation } from "./geocoding";
import { colors, routeColors } from "./routeUtils";
import { calculateRouteGeometry, projectRoutePathBetween, type RouteGeometry } from "./routeGeometry";
import { drawRouteEndpoints } from "./routeEndpoints";
import { createCheckpointPopup } from "./checkpointPopup";

// Vite bundles MapLibre's worker as an explicit asset. Without this, MapLibre
// can derive an empty worker URL from the bundled module and fail at runtime.
setWorkerUrl(maplibreWorkerUrl);

// At the ETA forecast (offset 0), the popup displays arrivalForecast rather
// than the generic checkpoint forecast. Keep map colors on that same value.
function checkpointRiskForDisplay(checkpoint: Checkpoint): Checkpoint {
  if ((checkpoint.forecastOffsetHours ?? 0) !== 0 || !checkpoint.arrivalForecast) {
    return checkpoint;
  }
  return {
    ...checkpoint,
    risk: checkpoint.arrivalForecast.risk ?? null,
    weatherAvailable: checkpoint.arrivalForecast.weatherAvailable,
  };
}

function RouteMap({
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

    const geometryCache = new Map<string, RouteGeometry>();
    const popupController = createCheckpointPopup(map, popup);
    const { cancelPopupHide, schedulePopupHide, showPopup } = popupController;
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
        const routeCheckpoints = route.checkpoints
          .map(checkpointRiskForDisplay)
          .sort((a, b) => a.mile - b.mile);
        if (route.coordinates.length < 2 || routeCheckpoints.length === 0) return;
        // Checkpoint mile positions are projected proportionally onto the actual
        // road geometry, then each interval is drawn using the road vertices.
        // This creates a continuous corridor without connecting checkpoints by
        // straight-line chords across bends or cities.
        let geometry = geometryCache.get(route.id);
        if (!geometry || geometry.coordinates !== route.coordinates) {
          geometry = calculateRouteGeometry(route.coordinates);
          geometryCache.set(route.id, geometry);
        }
        if (!geometry.total) return;
        const checkpoints = [
          { ...routeCheckpoints[0], mile: 0 },
          ...routeCheckpoints,
          { ...routeCheckpoints[routeCheckpoints.length - 1], mile: route.distance },
        ];
        const pathPointsBetween = (fromMile: number, toMile: number) =>
          projectRoutePathBetween(geometry!, route.distance, fromMile, toMile, (coordinate) => map.project(coordinate));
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
          const displayedCheckpoint = checkpointRiskForDisplay(cp);
          const checkpointRiskColor = displayedCheckpoint.risk ? colors[displayedCheckpoint.risk] : "#888888";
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

      const selectedRoute = currentRoutes.find((route) => route.id === currentSelected);
      drawRouteEndpoints(svg, map, selectedRoute, tripRef.current.originLocation.name, tripRef.current.destinationLocation.name);
      const activePopupKey = popupController.getActivePopupKey();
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

export default RouteMap;
