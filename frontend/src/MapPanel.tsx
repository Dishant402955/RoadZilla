import { Tag, Typography } from "antd";
import type { Route, Risk, TripValues } from "./routeTypes";
import { colors, duration } from "./routeUtils";
import RouteMap from "./RouteMap";
import { ForecastTimeline } from "./ForecastTimeline";
const { Text } = Typography;

export function MapPanel({ active, forecastRoutes, trip, selected, recommendedRouteId, weatherLoading, forecastHour, forecastDateLabel, onForecastChange }: {
  active: Route; forecastRoutes: Route[]; trip: TripValues; selected: string; recommendedRouteId: string | null; weatherLoading: boolean;
  forecastHour: number; forecastDateLabel: string; onForecastChange: (hour: number) => void;
}) {
  return (
    <section className="map-panel">
      <div className="map-panel-header">
        <div><Text strong>Route overview</Text><Text type="secondary">S = start · F = finish · arrows show direction · click checkpoints</Text></div>
        <div className="map-route-tags">{active.id === recommendedRouteId && <Tag color="green">Recommended</Tag>}<Tag color="blue">{active.name}</Tag></div>
      </div>
      {!weatherLoading && <ForecastTimeline hour={forecastHour} dateLabel={forecastDateLabel} onChange={onForecastChange} />}
      {weatherLoading && <Text type="secondary">Weather timeline will appear as soon as checkpoint forecasts finish.</Text>}
      <RouteMap routes={forecastRoutes} selected={selected} origin={trip.origin} destination={trip.destination} originLocation={trip.originLocation} destinationLocation={trip.destinationLocation} />
      <div className="map-summary">
        <div><Text type="secondary">Selected route</Text><Text strong>{Math.round(active.distance).toLocaleString()} mi · {duration(active.hours)}</Text></div>
        <div><Text type="secondary">Checkpoints</Text><Text strong>{active.checkpoints.length || (weatherLoading ? "Loading…" : "Unavailable")}</Text></div>
        <div><Text type="secondary">High+ / Severe+ miles</Text><Text strong>{active.riskSummary ? `${active.riskSummary.highOrWorseRiskMiles} / ${active.riskSummary.severeRiskMiles} mi` : "Unavailable"}</Text></div>
        <div><Text type="secondary">No Travel miles</Text><Text strong>{active.riskSummary ? `${active.riskSummary.noTravelMiles} mi` : "Unavailable"}</Text></div>
      </div>
      <div className="map-legend">
        <span className="map-legend-note">Checkpoint risk</span>
        {(["Low", "Moderate", "High", "Severe", "No Travel"] as Risk[]).map((risk) => <span key={risk}><i style={{ background: colors[risk] }} />{risk}</span>)}
      </div>
    </section>
  );
}
