export function WeatherLoadingOverlay() {
  return (
    <div className="weather-loading-overlay" role="status" aria-live="polite" aria-label="Calculating route weather">
      <div className="weather-loading-panel">
        <span className="weather-loading-spinner" aria-hidden="true" />
        <h2>Calculating route weather</h2>
        <p>Routes are ready. Checking checkpoint forecasts, arrival-time weather and cargo-aware risk.</p>
        <span className="weather-loading-footnote">This may take a little while for longer routes.</span>
      </div>
    </div>
  );
}
