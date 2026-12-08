import { lazy, Suspense, useState } from "react";
import { EnvironmentOutlined, TruckOutlined } from "@ant-design/icons";
import { Alert, Button, ConfigProvider, Typography } from "antd";
import dayjs from "dayjs";
import type { TripValues } from "./routeTypes";
import type { SavedAnalysis } from "./tripHistory";
import { PlannerHome } from "./PlannerHome";
import { SavedAnalysesView } from "./SavedAnalysesView";
import { useSavedAnalyses } from "./useSavedAnalyses";
import { useTripPlanner } from "./useTripPlanner";
import "antd/dist/reset.css";

const RouteResults = lazy(() => import("./RouteResults"));
const { Title, Text } = Typography;


function App() {
  const [submittedTrip, setSubmittedTrip] = useState<TripValues | null>(null);
  const [savedAnalysis, setSavedAnalysis] = useState<SavedAnalysis | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const [activeAnalysisId, setActiveAnalysisId] = useState("");
  const history = useSavedAnalyses();
  const planner = useTripPlanner({ setSubmittedTrip, setSavedAnalysis, setActiveAnalysisId, setShowHistory });

  function openAnalysis(record: SavedAnalysis) {
    setSubmittedTrip({ ...record.trip, departureDate: dayjs(record.trip.departureDate) });
    setSavedAnalysis(record); setActiveAnalysisId(record.id); setShowHistory(false);
  }

  return (
    <ConfigProvider theme={{ token: {
      colorPrimary: "#245c9b", colorInfo: "#245c9b", colorSuccess: "#287a54",
      colorWarning: "#b87521", colorError: "#b54738", colorText: "#202b38",
      colorTextSecondary: "#697586", colorBorder: "#dce2e8", colorBgLayout: "#f3f5f7",
      borderRadius: 6, controlHeight: 42,
      fontFamily: 'Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    }, components: { Card: { headerBg: "#ffffff" }, Button: { fontWeight: 600 }, Form: { itemMarginBottom: 20 } } }}>
      <div className="app-shell">
        <header className="site-header"><div className="header-inner"><a className="brand" href="/" aria-label="RoadZilla home"><span className="brand-mark"><TruckOutlined /></span><span>RoadZilla</span></a></div></header>
        <main className="page-content">
          {showHistory ? (
            <section className="saved-history-page">
              <div className="results-heading"><Button type="text" icon={<EnvironmentOutlined />} onClick={() => setShowHistory(false)}>Back to planner</Button><Title level={1}>Recent analyses</Title><Text type="secondary">Saved only in this browser</Text></div>
              {history.error && <Alert type="error" showIcon title={history.error} />}
              {history.loading ? <Alert type="info" title="Loading saved analyses…" /> : <SavedAnalysesView records={history.records} onOpen={openAnalysis} onDelete={(id) => void history.remove(id)} />}
            </section>
          ) : submittedTrip ? (
            <Suspense fallback={<Alert type="info" title="Loading route map…" />}>
              <RouteResults key={activeAnalysisId} trip={submittedTrip} onBack={() => { setSubmittedTrip(null); if (savedAnalysis) setShowHistory(true); setSavedAnalysis(null); }} savedAnalysis={savedAnalysis} analysisId={activeAnalysisId} onAutoSave={history.persist} />
            </Suspense>
          ) : (
            <PlannerHome form={planner.form} geocoding={planner.geocoding} locationError={planner.locationError}
              savedCount={history.records.length} onSubmit={planner.handleSubmit} onValuesChange={() => setSubmittedTrip(null)}
              onLocationChange={planner.updateLocationSelection} onSwap={planner.swapLocations}
              onShowHistory={() => { setShowHistory(true); void history.refresh(); }} />
          )}
        </main>
        <footer className="site-footer"><div className="footer-inner"><span>RoadZilla</span><span>Route planning for professional drivers</span></div></footer>
      </div>
    </ConfigProvider>
  );
}

export default App;
