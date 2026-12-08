import { Alert, Button, Typography } from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";
const { Title, Text } = Typography;

export function RouteRequestStatus({ loading, error, saved, onBack, onRetry }: {
  loading: boolean; error: string | null; saved: boolean; onBack: () => void; onRetry: () => void;
}) {
  return (
    <section className={`route-loading${loading ? " is-loading" : ""}`}>
      <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>Edit trip</Button>
      {loading && <span className="route-loading-spinner" aria-hidden="true" />}
      <Title level={1}>{loading ? "Finding truck routes" : "Couldn’t calculate routes"}</Title>
      {loading ? <Text type="secondary">{saved ? "Your saved routes are ready. Refreshing checkpoint weather and arrival risk." : "Comparing truck-friendly road options. Checkpoint weather will load as each route is found."}</Text> : <Alert type="error" showIcon title={error} />}
      {!loading && <div className="route-error-actions"><Button onClick={onRetry}>Retry</Button><Button type="primary" onClick={onBack}>Edit trip</Button></div>}
    </section>
  );
}
