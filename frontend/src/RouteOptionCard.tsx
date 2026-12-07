import { ClockCircleOutlined, EnvironmentFilled, SafetyOutlined } from "@ant-design/icons";
import { Card, Tag, Typography } from "antd";
import type { Route } from "./routeTypes";
import { duration, routeColors } from "./routeUtils";
const { Text } = Typography;

export function RouteOptionCard({ route, selected, recommended, onSelect }: {
  route: Route; selected: boolean; recommended: boolean; onSelect: () => void;
}) {
  return (
    <Card className={"route-option " + (selected ? "route-option-selected" : "")} onClick={onSelect}>
      <div className="route-option-top">
        <span className="route-color-dot" style={{ background: routeColors[route.id] ?? "#245c9b" }} />
        <div className="route-option-name">
          <div className="route-option-title-line">
            <Text strong>{route.name}</Text>
            {recommended && <Tag color="green">Recommended</Tag>}
            {route.riskRank != null && <Tag>Risk rank #{route.riskRank}</Tag>}
          </div>
          <Text type="secondary">{route.description}</Text>
        </div>
      </div>
      <div className="route-metrics">
        <div><Text type="secondary"><EnvironmentFilled /> Distance</Text><Text strong>{Math.round(route.distance).toLocaleString()} mi</Text></div>
        <div><Text type="secondary"><ClockCircleOutlined /> Drive time</Text><Text strong>{duration(route.hours)}</Text></div>
        <div><Text type="secondary"><SafetyOutlined /> Routing</Text><Text strong>Truck profile</Text></div>
      </div>
      <div className="route-risk-summary">
        <span>{route.checkpoints.length ? `${route.checkpoints.filter((cp) => cp.weatherAvailable).length}/${route.checkpoints.length} forecasts` : "Weather calculating…"}</span>
        <span>{route.riskSummary ? `${route.riskSummary.severeRiskMiles.toLocaleString()} mi Severe+` : "Risk pending"}</span>
        <span>{route.riskSummary ? `${route.riskSummary.highRiskMiles.toLocaleString()} mi High` : ""}</span>
        <span>{route.riskSummary ? `${route.riskSummary.noTravelMiles.toLocaleString()} mi No Travel` : ""}</span>
        <span>{route.riskSummary ? `Avg risk ${route.riskSummary.averageRiskScore ?? "—"}/4` : ""}</span>
        <span>{route.riskSummary ? `${route.riskSummary.unknownRiskMiles.toLocaleString()} mi unknown` : ""}</span>
      </div>
    </Card>
  );
}
