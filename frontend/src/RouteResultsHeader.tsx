import { Button, Typography } from "antd";
import { ArrowLeftOutlined } from "@ant-design/icons";
import { RouteNotices } from "./RouteNotices";
const { Title } = Typography;

export function RouteResultsHeader({ saved, onBack, notices }: {
  saved: boolean; onBack: () => void; notices: unknown[];
}) {
  return (
    <>
      <div className="results-heading">
        <Button type="text" icon={<ArrowLeftOutlined />} onClick={onBack}>{saved ? "Recent analyses" : "Edit trip"}</Button>
        <Title level={1}>Route options</Title>
      </div>
      <RouteNotices notices={notices} />
    </>
  );
}
