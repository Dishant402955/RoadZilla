import type { Map as MapLibreMap } from "maplibre-gl";
import type { Checkpoint } from "./routeTypes";
import { colors } from "./routeUtils";

type PopupKey = { routeId: string; checkpointId: number; mile: number };

export function createCheckpointPopup(map: MapLibreMap, popup: HTMLDivElement) {
    let popupHideTimer: ReturnType<typeof setTimeout> | undefined;
    const cancelPopupHide = () => {
      if (popupHideTimer) clearTimeout(popupHideTimer);
      popupHideTimer = undefined;
    };
    const schedulePopupHide = () => {
      cancelPopupHide();
      popupHideTimer = setTimeout(() => {
        if (popup.dataset.pinned !== "true") hidePopup();
      }, 180);
    };
    const hidePopup = () => {
      cancelPopupHide();
      popup.hidden = true;
      popup.innerHTML = "";
      popup.dataset.pinned = "";
      activePopupKey = null;
    };
    let activePopupKey: PopupKey | null = null;
    const formatUsTime = (value: string, timezone?: string) => {
      const zone = timezone || "America/New_York";
      try {
        return new Intl.DateTimeFormat("en-US", { timeZone: zone, year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(new Date(value));
      } catch {
        return new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", year: "numeric", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(new Date(value));
      }
    };
    const escapeHtml = (value: unknown) => String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
    const showPopup = (cp: Checkpoint, point: { x: number; y: number }, routeId?: string) => {
      cancelPopupHide();
      if (routeId) activePopupKey = { routeId, checkpointId: cp.id, mile: cp.mile };
      const isEtaHour = (cp.forecastOffsetHours ?? 0) === 0;
      const weather = isEtaHour ? (cp.arrivalForecast ?? cp) : cp;
      const riskLabel = weather.risk ? `${weather.risk} ${isEtaHour ? "arrival" : "selected-hour"} risk` : `${isEtaHour ? "Arrival" : "Selected-hour"} weather unavailable`;
      const arrivalLabel = formatUsTime(cp.arrivalTime, cp.timezone);
      const selectedTime = cp.forecastTime ? formatUsTime(cp.forecastTime, cp.timezone) : "selected forecast hour unavailable";
      const timeLabel = isEtaHour ? `ETA · ${arrivalLabel}` : `+${cp.forecastOffsetHours}h · ${selectedTime}`;
      const cargoAdjustment = weather.cargoRiskAdjustment
        ? `<span>Cargo adjustment <b>+${weather.cargoRiskAdjustment} risk level${weather.cargoRiskAdjustment === 1 ? "" : "s"}</b></span>`
        : "";
      const weatherRiskLabel = weather.weatherRisk && weather.weatherRisk !== weather.risk
        ? `<span>Weather-only risk <b>${escapeHtml(weather.weatherRisk)}</b></span>`
        : "";
      const weatherDetails = weather.weatherAvailable
        ? `<div class="checkpoint-popup-weather"><span>${escapeHtml(weather.weatherDescription)}</span>${weatherRiskLabel}${cargoAdjustment}<span>Temp <b>${weather.temperatureF == null ? "—" : Math.round(weather.temperatureF) + "°F"}</b></span><span>Wind/gust <b>${weather.windMph == null ? "—" : weather.windMph.toFixed(1)} / ${weather.windGustMph == null ? "—" : weather.windGustMph.toFixed(1)} mph</b></span><span>Rain <b>${weather.rainInPerHour == null ? "—" : weather.rainInPerHour.toFixed(2) + " in/hr"}</b></span><span>Snow <b>${weather.snowInPerHour == null ? "—" : weather.snowInPerHour.toFixed(2) + " in/hr"}</b></span><span>Precip. chance <b>${weather.precipitationProbability == null ? "—" : Math.round(weather.precipitationProbability) + "%"}</b></span></div>`
        : `<div class="checkpoint-popup-note">${escapeHtml(weather.weatherError ?? "Forecast unavailable for the selected hour.")}</div>`;
      const rawLocationName = cp.locationName ?? `Near ${cp.coordinate[1].toFixed(3)}, ${cp.coordinate[0].toFixed(3)}`;
      const locationName = escapeHtml(rawLocationName);
      popup.innerHTML = `<div class="checkpoint-popup-top"><span class="checkpoint-popup-risk" style="background:${weather.risk ? colors[weather.risk] : "#888888"}"></span><strong>${escapeHtml(riskLabel)}</strong><span class="checkpoint-popup-mile">Mile ${cp.mile}</span><button type="button" aria-label="Close checkpoint details">×</button></div><div class="checkpoint-popup-location">${locationName}</div><div class="checkpoint-popup-note">${escapeHtml(timeLabel)}<br>${escapeHtml(weather.weatherSource ?? "No weather source")}</div><section class="checkpoint-popup-arrival"><strong>${isEtaHour ? "Weather at estimated arrival" : `Weather at +${cp.forecastOffsetHours}h`}</strong>${weatherDetails}</section>`;
      popup.hidden = false;
      const mapWidth = map.getContainer().clientWidth;
      const mapHeight = map.getContainer().clientHeight;
      const gap = 16;
      const margin = 12;
      const fullWidth = Math.min(520, mapWidth - margin * 2);
      const fullHeight = mapHeight - margin * 2;
      const sides = [
        { side: "right", room: mapWidth - point.x - gap - margin, axis: "x" },
        { side: "left", room: point.x - gap - margin, axis: "x" },
        { side: "above", room: point.y - gap - margin, axis: "y" },
        { side: "below", room: mapHeight - point.y - gap - margin, axis: "y" },
      ];
      const horizontal = sides.filter((side) => side.axis === "x" && side.room >= 160);
      const vertical = sides.filter((side) => side.axis === "y" && side.room > 0);
      const fittingHorizontal = horizontal.find((side) => side.room >= Math.min(280, fullWidth));
      const fittingVertical = vertical.find((side) => side.room >= Math.min(170, fullHeight));
      const chosen = fittingHorizontal ?? fittingVertical ??
        (horizontal.length ? horizontal.reduce((best, side) => side.room > best.room ? side : best) :
          vertical.reduce((best, side) => side.room > best.room ? side : best));
      // Narrow/short edge spaces constrain the popup itself, not its position,
      // so it remains scrollable and never has to sit on top of the marker.
      popup.style.width = chosen.axis === "x" ? `${Math.min(fullWidth, chosen.room)}px` : `${fullWidth}px`;
      popup.style.maxHeight = chosen.axis === "y" ? `${Math.max(100, Math.min(fullHeight, chosen.room))}px` : `${fullHeight}px`;
      const popupWidth = popup.offsetWidth;
      const popupHeight = popup.offsetHeight;
      let left: number;
      let top: number;
      if (chosen.side === "right") {
        left = point.x + gap;
        top = Math.max(margin, Math.min(point.y - popupHeight / 2, mapHeight - popupHeight - margin));
      } else if (chosen.side === "left") {
        left = point.x - gap - popupWidth;
        top = Math.max(margin, Math.min(point.y - popupHeight / 2, mapHeight - popupHeight - margin));
      } else if (chosen.side === "above") {
        left = Math.max(margin, Math.min(point.x - popupWidth / 2, mapWidth - popupWidth - margin));
        top = point.y - gap - popupHeight;
      } else {
        left = Math.max(margin, Math.min(point.x - popupWidth / 2, mapWidth - popupWidth - margin));
        top = point.y + gap;
      }
      popup.style.left = `${left}px`;
      popup.style.top = `${top}px`;
      popup.querySelector("button")?.addEventListener("click", () => { activePopupKey = null; hidePopup(); });
    };
    popup.addEventListener("mouseenter", cancelPopupHide);
    popup.addEventListener("mouseleave", () => {
      if (popup.dataset.pinned !== "true") schedulePopupHide();
    });

  return {
    cancelPopupHide, schedulePopupHide, hidePopup, showPopup,
    getActivePopupKey: () => activePopupKey,
    clearActivePopupKey: () => { activePopupKey = null; },
  };
}
