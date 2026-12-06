import { useEffect, useMemo, useRef, useState } from "react";
import type { GeocodedLocation } from "./geocoding";
import {
  Map as MapLibreMap,
  NavigationControl,
  LngLatBounds,
} from "maplibre-gl";
import {
  ArrowLeftOutlined,
  ClockCircleOutlined,
  EnvironmentFilled,
  SafetyOutlined,
} from "@ant-design/icons";
import { Button, Card, Tag, Typography } from "antd";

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
type Risk = "Low" | "Moderate" | "High" | "Severe";
type Checkpoint = {
  id: number;
  mile: number;
  coordinate: [number, number];
  risk: Risk;
  wind: number;
  rain: number;
};
type Route = {
  id: string;
  name: string;
  description: string;
  distance: number;
  hours: number;
  severeMiles: number;
  highMiles: number;
  checkpoints: Checkpoint[];
  coordinates: [number, number][];
};
const colors: Record<Risk, string> = {
  Low: "#39845b",
  Moderate: "#b78026",
  High: "#d56a2d",
  Severe: "#b83e3e",
};
const routeColors: Record<string, string> = {
  route1: "#245c9b",
  route2: "#7c63b6",
  route3: "#2b8a78",
};
function line(
  a: [number, number],
  b: [number, number],
  bend: number,
): [number, number][] {
  const dx = b[0] - a[0],
    dy = b[1] - a[1],
    len = Math.hypot(dx, dy) || 1;
  return [0, 0.25, 0.5, 0.75, 1].map((t) => [
    a[0] + dx * t - (dy / len) * Math.sin(Math.PI * t) * bend,
    a[1] + dy * t + (dx / len) * Math.sin(Math.PI * t) * bend,
  ]);
}
function lengthMiles(points: [number, number][]): number {
  let total = 0;
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1],
      b = points[i],
      r = Math.PI / 180,
      lat1 = a[1] * r,
      lat2 = b[1] * r,
      dlat = (b[1] - a[1]) * r,
      dlon = (b[0] - a[0]) * r,
      h =
        Math.sin(dlat / 2) ** 2 +
        Math.cos(lat1) * Math.cos(lat2) * Math.sin(dlon / 2) ** 2;
    total += 3958.8 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
  }
  return total;
}
function at(points: [number, number][], t: number): [number, number] {
  const p =
      points[Math.min(points.length - 1, Math.floor(t * (points.length - 1)))],
    q =
      points[
        Math.min(points.length - 1, Math.floor(t * (points.length - 1)) + 1)
      ],
    f = (t * (points.length - 1)) % 1;
  return [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f];
}
function createRoutes(trip: TripValues): Route[] {
  const a: [number, number] = [
      trip.originLocation.longitude,
      trip.originLocation.latitude,
    ],
    b: [number, number] = [
      trip.destinationLocation.longitude,
      trip.destinationLocation.latitude,
    ],
    bends = [1.7, -2.8, 4],
    labels = ["Balanced route", "Lower-risk route", "Faster route"],
    details = [
      "Recommended balance of risk and time",
      "More distance with fewer high-risk checkpoints",
      "Shorter travel time with more weather exposure",
    ];
  return bends.map((bend, i) => {
    const coordinates = line(a, b, bend),
      distance = Math.max(
        45,
        Math.round(lengthMiles(coordinates) * [1.04, 1.18, 0.97][i]),
      ),
      count = Math.max(2, Math.ceil(distance / trip.checkpointMiles)),
      checkpoints = Array.from({ length: count + 1 }, (_, j) => {
        const mile = Math.round((distance * j) / count),
          risk =
            i === 2 && j % 3 === 0
              ? "Severe"
              : i === 2
                ? "High"
                : i === 0 && j % 4 === 1
                  ? "High"
                  : i === 1 && j % 5 === 2
                    ? "High"
                    : j % 4 === 0
                      ? "Low"
                      : "Moderate";
        return {
          id: j + 1,
          mile,
          coordinate: at(coordinates, j / count),
          risk: risk as Risk,
          wind:
            risk === "Severe"
              ? 48
              : risk === "High"
                ? 37
                : risk === "Moderate"
                  ? 28
                  : 14,
          rain:
            risk === "Severe"
              ? 0.62
              : risk === "High"
                ? 0.32
                : risk === "Moderate"
                  ? 0.16
                  : 0.04,
        };
      });
    return {
      id: "route" + (i + 1),
      name: labels[i],
      description: details[i],
      distance,
      hours: distance / [54, 49, 61][i],
      severeMiles: i === 2 ? 12 : 0,
      highMiles: [18, 5, 24][i],
      checkpoints,
      coordinates,
    };
  });
}
function duration(hours: number): string {
  const mins = Math.round(hours * 60),
    h = Math.floor(mins / 60),
    m = mins % 60;
  return m ? h + "h " + m + "m" : h + "h";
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

    const hidePopup = () => {
      popup.hidden = true;
      popup.innerHTML = "";
      popup.dataset.pinned = "";
    };
    const showPopup = (cp: Checkpoint, point: { x: number; y: number }) => {
      popup.innerHTML = `<div class="checkpoint-popup-top"><span class="checkpoint-popup-risk" style="background:${colors[cp.risk]}"></span><strong>${cp.risk} risk</strong><span class="checkpoint-popup-mile">Mile ${cp.mile}</span><button type="button" aria-label="Close checkpoint details">×</button></div><div class="checkpoint-popup-weather"><span>Wind <b>${cp.wind} mph</b></span><span>Rain <b>${cp.rain.toFixed(2)} in/hr</b></span></div><div class="checkpoint-popup-note">Sample weather · illustrative checkpoint</div>`;
      popup.hidden = false;
      const left = Math.max(
        12,
        Math.min(point.x + 14, map.getContainer().clientWidth - 270),
      );
      const top = Math.max(
        12,
        Math.min(point.y - 70, map.getContainer().clientHeight - 112),
      );
      popup.style.left = `${left}px`;
      popup.style.top = `${top}px`;
      popup.querySelector("button")?.addEventListener("click", hidePopup);
    };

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
      svg.appendChild(defs);

      currentRoutes.forEach((route) => {
        const active = route.id === currentSelected;
        const projected = route.coordinates.map((coordinate) =>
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
        path.setAttribute("stroke", routeColors[route.id]);
        path.setAttribute("stroke-width", active ? "6" : "3.5");
        path.setAttribute("stroke-linecap", "round");
        path.setAttribute("stroke-linejoin", "round");
        path.setAttribute("opacity", active ? "1" : "0.58");
        path.setAttribute("marker-mid", `url(#route-arrow-${route.id})`);
        svg.appendChild(path);

        route.checkpoints.forEach((cp) => {
          const point = map.project(cp.coordinate);
          const circle = document.createElementNS(svg.namespaceURI, "circle");
          circle.setAttribute("cx", String(point.x));
          circle.setAttribute("cy", String(point.y));
          circle.setAttribute("r", active ? "8" : "5.5");
          circle.setAttribute("fill", colors[cp.risk]);
          circle.setAttribute("stroke", "#ffffff");
          circle.setAttribute("stroke-width", active ? "2.5" : "1.5");
          circle.setAttribute("opacity", active ? "1" : "0.8");
          circle.setAttribute("class", "route-checkpoint-dot");
          circle.setAttribute("pointer-events", "auto");
          circle.setAttribute("role", "button");
          circle.setAttribute(
            "aria-label",
            `${route.name}, checkpoint ${cp.id}, mile ${cp.mile}, ${cp.risk} risk`,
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
            showPopup(checkpoint, point);
          });
          circle.addEventListener("mouseenter", () => {
            const checkpoint = resolveCheckpoint();
            if (checkpoint && popup.dataset.pinned !== "true")
              showPopup(checkpoint, point);
          });
          circle.addEventListener("mouseleave", () => {
            if (popup.dataset.pinned !== "true") hidePopup();
          });
          svg.appendChild(circle);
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
      aria-label="Illustrative map of route alternatives"
    />
  );
}

export default function RouteResults({
  trip,
  onBack,
}: {
  trip: TripValues;
  onBack: () => void;
}) {
  const routes = useMemo(() => createRoutes(trip), [trip]),
    [selected, setSelected] = useState("route1"),
    active = routes.find((r) => r.id === selected)!;
  return (
    <>
      <div className="results-heading">
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>
          Edit trip
        </Button>
        <Title level={1}>Route options</Title>
      </div>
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
            <Title level={4}>3 route alternatives</Title>
            <Text type="secondary">Select a route to highlight it</Text>
          </div>
          {routes.map((r, i) => (
            <Card
              key={r.id}
              className={
                "route-option " +
                (selected === r.id ? "route-option-selected" : "")
              }
              onClick={() => {
                setSelected(r.id);
              }}
            >
              <div className="route-option-top">
                <span
                  className="route-color-dot"
                  style={{ background: routeColors[r.id] }}
                />
                <div className="route-option-name">
                  <Text strong>{r.name}</Text>
                  <Text type="secondary">{r.description}</Text>
                </div>
                {i === 0 && <Tag color="blue">Recommended</Tag>}
              </div>
              <div className="route-metrics">
                <div>
                  <Text type="secondary">
                    <EnvironmentFilled /> Distance
                  </Text>
                  <Text strong>{r.distance.toLocaleString()} mi</Text>
                </div>
                <div>
                  <Text type="secondary">
                    <ClockCircleOutlined /> Drive time
                  </Text>
                  <Text strong>{duration(r.hours)}</Text>
                </div>
                <div>
                  <Text type="secondary">
                    <SafetyOutlined /> Risk
                  </Text>
                  <Text
                    strong
                    style={{
                      color:
                        colors[
                          r.severeMiles
                            ? "Severe"
                            : r.highMiles
                              ? "High"
                              : "Moderate"
                        ],
                    }}
                  >
                    {r.severeMiles
                      ? "Severe"
                      : r.highMiles
                        ? "High"
                        : "Moderate"}
                  </Text>
                </div>
              </div>
              <div className="route-risk-summary">
                <span>{r.severeMiles} severe mi</span>
                <span>{r.highMiles} high-risk mi</span>
                <span>{r.checkpoints.length} checkpoints</span>
              </div>
            </Card>
          ))}
        </section>
        <section className="map-panel">
          <div className="map-panel-header">
            <div>
              <Text strong>Route overview</Text>
              <Text type="secondary">
                S = start · F = finish · arrows show direction · click
                checkpoints
              </Text>
            </div>
            <Tag color="blue">{active.name}</Tag>
          </div>
          <MapView
            routes={routes}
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
                {active.distance.toLocaleString()} mi · {duration(active.hours)}
              </Text>
            </div>
            <div>
              <Text type="secondary">Checkpoints</Text>
              <Text strong>{active.checkpoints.length}</Text>
            </div>
          </div>
          <div className="map-legend">
            {(["Low", "Moderate", "High", "Severe"] as Risk[]).map((r) => (
              <span key={r}>
                <i style={{ background: colors[r] }} />
                {r}
              </span>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}
