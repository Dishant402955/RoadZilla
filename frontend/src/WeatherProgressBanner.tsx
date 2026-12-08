export function WeatherLoadingOverlay({ routeCount, weatherCount, routesLoading }: {
  routeCount: number;
  weatherCount: number;
  routesLoading: boolean;
}) {
  const routeProgress = Math.min(1, routeCount / 3);
  const weatherProgress = Math.min(1, weatherCount / Math.max(routeCount, 3));
  const progress = Math.round(routesLoading ? routeProgress * 45 : 45 + weatherProgress * 55);
  const heading = routesLoading ? "Finding truck routes" : "Checking route weather";
  const detail = routesLoading
    ? `${routeCount} of 3 route options found. Comparing distinct road corridors for your trip.`
    : `${weatherCount} of ${Math.max(routeCount, 1)} routes checked. Loading checkpoint forecasts and arrival risk.`;
  return (
    <div className="route-calculation-overlay" role="status" aria-live="polite" aria-label={heading}>
      <section className="route-calculation-card">
        <span className="route-calculation-spinner" aria-hidden="true" />
        <div className="route-calculation-copy">
          <h2>{heading}</h2>
          <p>{detail}</p>
          <div className="route-calculation-progress" aria-label={`${progress}% complete`}>
            <span style={{ width: `${progress}%` }} />
          </div>
          <div className="route-calculation-footnote">You can see the routes taking shape behind this panel.</div>
        </div>
      </section>
    </div>
  );
}
