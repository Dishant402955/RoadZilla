import type { Route, Risk } from "./routeTypes";

function adjustedRisk(weatherRisk: Risk, wind: number | null | undefined, cargoLb: number): Risk {
  const levels: Risk[] = ["Low", "Moderate", "High", "Severe", "No Travel"];
  let adjusted: Risk = weatherRisk;
  if (wind != null) {
    if (wind >= 55) adjusted = "No Travel";
    else if (wind >= 45 && cargoLb > 30000) adjusted = "No Travel";
    else if (wind >= 35 && wind < 45 && cargoLb > 40000) adjusted = "Severe";
  }
  return levels[Math.max(levels.indexOf(weatherRisk), levels.indexOf(adjusted))];
}

export function routesAtForecastHour(routes: Route[], hour: number, cargoLb: number): Route[] {
  return routes.map((route) => ({
    ...route,
    checkpoints: route.checkpoints.map((checkpoint) => {
      const forecast = checkpoint.hourlyForecast?.[hour];
      const arrivalForecast = checkpoint.arrivalForecast ?? {
        weatherAvailable: checkpoint.weatherAvailable,
        weatherSource: checkpoint.weatherSource,
        weatherDescription: checkpoint.weatherDescription,
        windMph: checkpoint.windMph,
        windGustMph: checkpoint.windGustMph,
        rainInPerHour: checkpoint.rainInPerHour,
        snowInPerHour: checkpoint.snowInPerHour,
        temperatureF: checkpoint.temperatureF,
        precipitationProbability: checkpoint.precipitationProbability,
        weatherCode: checkpoint.weatherCode,
        weatherRisk: checkpoint.weatherRisk,
        risk: checkpoint.risk,
        cargoRiskAdjustment: checkpoint.cargoRiskAdjustment,
        weatherError: checkpoint.weatherError,
        arrivalTime: checkpoint.arrivalTime,
      };
      if (!forecast?.weatherAvailable || !forecast.risk) {
        return {
          ...checkpoint,
          arrivalForecast,
          forecastTime: forecast?.time,
          forecastOffsetHours: hour,
          weatherAvailable: false,
          weatherSource: "Open-Meteo hourly forecast",
          weatherDescription: "Forecast unavailable",
          windMph: null,
          windGustMph: null,
          rainInPerHour: null,
          snowInPerHour: null,
          temperatureF: null,
          precipitationProbability: null,
          weatherCode: null,
          risk: null,
          weatherRisk: null,
          cargoRiskAdjustment: 0,
          weatherError: "Forecast unavailable for this hour.",
        };
      }
      const weatherRisk = forecast.risk as Risk;
      const wind = forecast.windGustMph ?? forecast.windMph;
      const risk = adjustedRisk(weatherRisk, wind, cargoLb);
      return {
        ...checkpoint,
        arrivalForecast,
        forecastTime: forecast.time,
        forecastOffsetHours: hour,
        weatherAvailable: true,
        weatherSource: "Open-Meteo hourly forecast",
        weatherDescription: forecast.weatherDescription ?? "Forecast",
        windMph: forecast.windMph ?? null,
        windGustMph: forecast.windGustMph ?? null,
        rainInPerHour: forecast.rainInPerHour ?? null,
        snowInPerHour: forecast.snowInPerHour ?? null,
        temperatureF: forecast.temperatureF ?? null,
        precipitationProbability: forecast.precipitationProbability ?? null,
        weatherCode: forecast.weatherCode ?? null,
        weatherRisk,
        risk,
        cargoRiskAdjustment: ["Low", "Moderate", "High", "Severe", "No Travel"].indexOf(risk) - ["Low", "Moderate", "High", "Severe", "No Travel"].indexOf(weatherRisk),
        weatherError: null,
      };
    }),
  }));
}
