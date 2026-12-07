import type { Map as MapLibreMap } from "maplibre-gl";
import type { Route } from "./routeTypes";

export function drawRouteEndpoints(svg: SVGSVGElement, map: MapLibreMap, route: Route | undefined, origin: string, destination: string) {
  if (!route?.coordinates.length) return;
  const addEndpoint = (coordinate: [number, number], label: string, kind: "start" | "finish") => {
    const point = map.project(coordinate);
    const group = document.createElementNS(svg.namespaceURI, "g");
    group.setAttribute("class", `route-endpoint route-endpoint-${kind}`);
    group.setAttribute("transform", `translate(${point.x},${point.y})`);
    const pin = document.createElementNS(svg.namespaceURI, "circle");
    pin.setAttribute("r", "13"); pin.setAttribute("class", "route-endpoint-pin"); group.appendChild(pin);
    const letter = document.createElementNS(svg.namespaceURI, "text");
    letter.setAttribute("text-anchor", "middle"); letter.setAttribute("dy", "4.5");
    letter.setAttribute("class", "route-endpoint-letter"); letter.textContent = kind === "start" ? "S" : "F"; group.appendChild(letter);
    const labelWidth = Math.max(74, Math.min(190, label.length * 7 + 24));
    const labelBg = document.createElementNS(svg.namespaceURI, "rect");
    labelBg.setAttribute("x", kind === "start" ? "18" : String(-labelWidth - 18));
    labelBg.setAttribute("y", "-14"); labelBg.setAttribute("width", String(labelWidth));
    labelBg.setAttribute("height", "28"); labelBg.setAttribute("rx", "7");
    labelBg.setAttribute("class", "route-endpoint-label-bg"); group.appendChild(labelBg);
    const text = document.createElementNS(svg.namespaceURI, "text");
    text.setAttribute("x", kind === "start" ? "30" : String(-labelWidth - 6));
    text.setAttribute("y", "4"); text.setAttribute("class", "route-endpoint-label");
    text.textContent = label; group.appendChild(text); svg.appendChild(group);
  };
  addEndpoint(route.coordinates[0], origin, "start");
  addEndpoint(route.coordinates[route.coordinates.length - 1], destination, "finish");
}
