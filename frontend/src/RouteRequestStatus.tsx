import { Alert, Button, Typography } from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";
const { Title, Text } = Typography;

export function RouteRequestStatus({ loading, error, saved, onBack, onRetry }: {
  loading: boolean; error: string | null; saved: boolean; onBack: () => void; onRetry: () => void;
}) {
  return (
    <section className="route-loading">
      <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>Edit trip</Button>
      <Title level={1}>{loading ? "Calculating truck routes…" : "Couldn’t calculate routes"}</Title>
      {loading ? <Text type="secondary">{saved ? "Keeping your saved road routes and refreshing checkpoint weather from Open-Meteo." : "Requesting distinct truck-aware road corridors from Geoapify. Checkpoint weather starts as soon as route geometry is ready."}</Text> : <Alert type="error" showIcon title={error} />}
      {!loading && <div className="route-error-actions"><Button onClick={onRetry}>Retry</Button><Button type="primary" onClick={onBack}>Edit trip</Button></div>}
    </section>
  );
}
