export type RouteGeometry = {
  coordinates: [number, number][];
  cumulative: number[];
  total: number;
};
type ProjectedPoint = { x: number; y: number };

function milesBetween(a: [number, number], b: [number, number]) {
  const rad = Math.PI / 180;
  const lat1 = a[1] * rad, lat2 = b[1] * rad;
  const dLat = (b[1] - a[1]) * rad, dLon = (b[0] - a[0]) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
  return 3958.8 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(Math.max(0, 1 - h)));
}

export function calculateRouteGeometry(coordinates: [number, number][]): RouteGeometry {
  const cumulative = [0];
  for (let i = 1; i < coordinates.length; i++) cumulative.push(cumulative[i - 1] + milesBetween(coordinates[i - 1], coordinates[i]));
  return { coordinates, cumulative, total: cumulative[cumulative.length - 1] };
}

export function projectRoutePathBetween(
  geometry: RouteGeometry, routeDistance: number, fromMile: number, toMile: number,
  project: (coordinate: [number, number]) => ProjectedPoint,
): ProjectedPoint[] {
  const { coordinates, cumulative, total } = geometry;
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
    const target = Math.max(0, Math.min(total, mile / Math.max(routeDistance, 0.01) * total));
    const index = Math.max(1, lowerBound(target));
    if (index >= coordinates.length) return coordinates[coordinates.length - 1];
    const start = cumulative[index - 1], span = cumulative[index] - start;
    const ratio = span > 0 ? (target - start) / span : 0;
    return [
      coordinates[index - 1][0] + (coordinates[index][0] - coordinates[index - 1][0]) * ratio,
      coordinates[index - 1][1] + (coordinates[index][1] - coordinates[index - 1][1]) * ratio,
    ] as [number, number];
  };
  const from = Math.max(0, Math.min(total, fromMile / Math.max(routeDistance, 0.01) * total));
  const to = Math.max(from, Math.min(total, toMile / Math.max(routeDistance, 0.01) * total));
  const points: [number, number][] = [coordinateAtMile(fromMile)];
  const firstVertex = lowerBound(from), afterLastVertex = lowerBound(to);
  for (let i = Math.max(1, firstVertex); i < afterLastVertex && i < coordinates.length - 1; i++) {
    if (cumulative[i] > from && cumulative[i] < to) points.push(coordinates[i]);
  }
  points.push(coordinateAtMile(toMile));
  return points.map(project);
}
