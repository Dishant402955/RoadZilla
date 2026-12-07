import dayjs from "dayjs";
import { Button, Card, Popconfirm, Space, Typography } from "antd";
import { DeleteOutlined, FolderOpenOutlined } from "@ant-design/icons";
import type { SavedAnalysis } from "./tripHistory";
const { Text, Title } = Typography;

export function SavedAnalysesView({ records, onOpen, onDelete }: {
  records: SavedAnalysis[]; onOpen: (record: SavedAnalysis) => void; onDelete: (id: string) => void;
}) {
  if (!records.length) return <Card className="saved-analysis-empty"><Title level={4}>No saved analyses yet</Title><Text type="secondary">Completed route analyses are saved automatically and kept here for later.</Text></Card>;
  return (
    <div className="saved-analysis-list">
      {records.map((record) => (
        <Card key={record.id} className="saved-analysis-card">
          <div className="saved-analysis-details">
            <Text strong>{record.trip.origin} → {record.trip.destination}</Text>
            <Text type="secondary">{dayjs(record.trip.departureDate).format("MMM D, YYYY")} · {record.trip.departureTime} · {record.trip.loadWeight.toLocaleString()} lb cargo</Text>
            <Text type="secondary">Saved {dayjs(record.savedAt).format("MMM D, YYYY h:mm A")} · {record.routes.length} route options</Text>
          </div>
          <Space wrap>
            <Button type="primary" icon={<FolderOpenOutlined />} onClick={() => onOpen(record)}>Open</Button>
            <Popconfirm title="Delete this saved analysis?" description="This only removes the copy stored in this browser." okText="Delete" okButtonProps={{ danger: true }} onConfirm={() => onDelete(record.id)}>
              <Button danger icon={<DeleteOutlined />}>Delete</Button>
            </Popconfirm>
          </Space>
        </Card>
      ))}
    </div>
  );
}
