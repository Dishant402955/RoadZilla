import { Typography } from "antd";
import type { Route } from "./routeTypes";
import { RouteOptionCard } from "./RouteOptionCard";
const { Text, Title } = Typography;

export function RouteList({ routes, selected, recommendedRouteId, onSelect }: {
  routes: Route[]; selected: string; recommendedRouteId: string | null; onSelect: (id: string) => void;
}) {
  return (
    <section className="route-list">
      <div className="route-list-header">
        <Title level={4}>{routes.length} route {routes.length === 1 ? "option" : "options"}</Title>
        <Text type="secondary">Select a route to highlight it</Text>
      </div>
      {routes.map((route) => <RouteOptionCard key={route.id} route={route} selected={selected === route.id} recommended={route.id === recommendedRouteId} onSelect={() => onSelect(route.id)} />)}
    </section>
  );
}
