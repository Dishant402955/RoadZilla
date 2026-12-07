import { Alert } from "antd";

export function RouteNotices({ notices }: { notices: unknown[] }) {
  if (!notices.length) return null;
  const critical = notices.some((notice) => typeof notice === "object" && notice !== null && "severity" in notice && notice.severity === "critical");
  return (
    <Alert className="route-provider-notices" type={critical ? "error" : "warning"} showIcon title={`${notices.length} Geoapify notice(s) for the selected route`}
      description={<ul>{notices.map((notice, index) => {
        const detail = typeof notice === "object" && notice !== null ? notice as { title?: unknown; code?: unknown; severity?: unknown } : {};
        const title = detail.title ?? detail.code ?? "Provider notice";
        return <li key={index}>{String(title)}{detail.severity ? ` (${String(detail.severity)})` : ""}</li>;
      })}</ul>} />
  );
}
