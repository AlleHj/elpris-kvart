// Version: 2026-12-07 - Dynamisk korthöjd (rows: "auto") i Home Assistant Sections-vy, jämnhöga KPI-kort och brush-zoom
/**
 * Inbyggt Lovelace Custom Card (<elpris-kvart-card>) och visuell kortredigerare
 * (<elpris-kvart-card-editor>) för Home Assistant-integrationen Elpris Kvart.
 *
 * Funktioner:
 * - 96-kvartsgraf (00:00–23:45) med gradientstaplar, medelprislinje och lysande "Nu"-markör
 * - Gårdagens (föregående dygns) elpriser som mjuk grå jämförelsekurva i samma graf
 * - Valfri tidsperiod ("Period": Från–Till + snabbval 3d, 7d, 14d, 30d) i full kvartsupplösning
 * - Interaktiv Markera & Zooma (dra musen/fingret över grafen för brush-zoom, +/- knappar,
 *   panorering, dubbelklick för återställning samt klickbar minimap-översikt under grafen)
 * - Adaptiv detaljnivå: silkeslen tonad ytkurva vid långa perioder (> 140 punkter) som
 *   automatiskt övergår till individuella 15-minutersstaplar när du zoomar in
 * - Vyer för Idag, Imorgon, 48h (Idag + Imorgon), 7 dagar (dygnsstaplar) samt Period
 * - KPI-rutor för Lägsta, Medelpris och Högsta med exakta klockslag/datum för aktivt utsnitt
 * - Snabbväxling: öre/kWh ↔ SEK/kWh, Inkl./Exkl. 25 % moms samt Spotpris/+ Påslag
 * - Billigaste sammanhängande timfönster: Av, 2h, 3h, 4h, 5h och 6h
 * - Visuell kortredigerare för samtliga standardlägen (default_*) och knappsynlighet (show_*)
 */

const CARD_TAG = "elpris-kvart-card";
const EDITOR_TAG = "elpris-kvart-card-editor";
const WS_CONFIG_INFO = "elpris_kvart/config_info";
const WS_GET_DAY_PRICES = "elpris_kvart/get_day_prices";
const WS_GET_PERIOD_SUMMARY = "elpris_kvart/get_period_summary";
const WS_GET_RANGE_PRICES = "elpris_kvart/get_range_prices";

const WINDOW_OPTIONS = [0, 2, 3, 4, 5, 6];
const PERIOD_PRESET_DAYS = [3, 7, 14, 30];
const AREA_TO_BAR_THRESHOLD = 140;
const MIN_ZOOM_POINTS = 6;

/** Standardkonfiguration för kortet */
const DEFAULT_CONFIG = {
  type: `custom:${CARD_TAG}`,
  title: "",
  price_area: "",
  default_unit: "ore",
  default_include_vat: true,
  default_include_surcharge: false,
  default_show_yesterday: true,
  default_view_mode: "day",
  default_period_days: 7,
  default_cheapest_window: 0,
  show_header_live: true,
  show_history_controls: true,
  show_view_selector: true,
  show_zoom_controls: true,
  show_unit_toggle: true,
  show_vat_toggle: true,
  show_surcharge_toggle: true,
  show_yesterday_toggle: true,
  show_stats_cards: true,
  show_cheapest_window: true,
};

/**
 * Flyttar ett ISO-datum (YYYY-MM-DD) ett angivet antal dygn framåt eller bakåt.
 * @param {string} isoDate - Datum på formatet YYYY-MM-DD.
 * @param {number} deltaDays - Antal dagar att addera/subtrahera.
 * @returns {string} Nytt ISO-datum (YYYY-MM-DD).
 */
function shiftIsoDate(isoDate, deltaDays) {
  const parts = String(isoDate || "").split("-").map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    return new Date().toISOString().slice(0, 10);
  }
  const dt = new Date(Date.UTC(parts[0], parts[1] - 1, parts[2] + deltaDays));
  return dt.toISOString().slice(0, 10);
}

/**
 * Formaterar lokalt dagens datum som YYYY-MM-DD.
 * @returns {string} Dagens lokala datum.
 */
function getLocalTodayIso() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/**
 * Tolkar klockslag HH:MM i lokal tid utifrån en ISO-tidsstämpel.
 * @param {string} isoStr - Tidsstämpel från API/WebSocket.
 * @returns {string} Klockslag på formatet HH:MM.
 */
function formatHhMm(isoStr) {
  if (!isoStr) return "--:--";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return "--:--";
  return `${String(dt.getHours()).padStart(2, "0")}:${String(dt.getMinutes()).padStart(2, "0")}`;
}

/**
 * Formaterar kort datum + tid (MM-DD HH:MM) för flerdagarsvyer.
 * @param {string} isoStr - ISO-tidsstämpel.
 * @param {boolean} includeDate - Om datumdel (MM-DD) ska inkluderas.
 * @returns {string} Formaterad tidssträng.
 */
function formatStamp(isoStr, includeDate = false) {
  if (!isoStr) return "--:--";
  const dt = new Date(isoStr);
  if (Number.isNaN(dt.getTime())) return "--:--";
  const hhmm = `${String(dt.getHours()).padStart(2, "0")}:${String(dt.getMinutes()).padStart(2, "0")}`;
  if (!includeDate) return hhmm;
  const mm = String(dt.getMonth() + 1).padStart(2, "0");
  const dd = String(dt.getDate()).padStart(2, "0");
  return `${mm}-${dd} ${hhmm}`;
}

/**
 * Beräknar kvartsindex (0..95) för en lokal tidpunkt.
 * @param {Date} dt - Datumobjekt.
 * @returns {number} Kvartsindex 0..95.
 */
function quarterIndexFromDate(dt) {
  return dt.getHours() * 4 + Math.floor(dt.getMinutes() / 15);
}

/**
 * Escapar HTML-tecken för säker rendering i mallsträngar.
 * @param {unknown} str - Värde som ska escapas.
 * @returns {string} Escapad textsträng.
 */
function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/**
 * Begränsar ett heltal till intervallet [minVal, maxVal].
 * @param {number} v - Värde.
 * @param {number} minVal - Lägsta tillåtna värde.
 * @param {number} maxVal - Högsta tillåtna värde.
 * @returns {number} Begränsat värde.
 */
function clampInt(v, minVal, maxVal) {
  return Math.max(minVal, Math.min(maxVal, Math.round(v)));
}

/**
 * Huvudkomponent för dashboard-kortet Elpris Kvart.
 */
class ElprisKvartCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._config = { ...DEFAULT_CONFIG };
    this._configSignature = "";

    const today = getLocalTodayIso();
    this._state = {
      selectedDate: today,
      rangeStart: shiftIsoDate(today, -6),
      rangeEnd: today,
      periodPreset: 7,
      viewMode: "day", // "day" | "tomorrow" | "48h" | "7d" | "period"
      unit: "ore", // "ore" | "sek"
      includeVat: true,
      includeSurcharge: false,
      showYesterday: true,
      windowHours: 0,
      zoomStart: null, // heltal (global index i fullSeries) eller null
      zoomEnd: null,
    };

    this._dayPayload = null;
    this._summaryPayload = null;
    this._rangePayload = null;
    this._loading = false;
    this._error = null;
    this._lastFetchKey = "";
    this._lastApiStamp = "";
    this._requestSeq = 0;
    this._quarterTimer = null;
    this._activePlotMeta = null;
    this._dragState = null;
  }

  /**
   * Returnerar kortets visuella konfigurationsredigerare för Lovelace UI.
   * @returns {HTMLElement} Instans av elpris-kvart-card-editor.
   */
  static getConfigElement() {
    return document.createElement(EDITOR_TAG);
  }

  /**
   * Returnerar en förvald stub-konfiguration när kortet läggs till från kortväljaren.
   * @returns {object} Standardkonfiguration.
   */
  static getStubConfig() {
    return {
      title: "",
      price_area: "",
      default_unit: "ore",
      default_include_vat: true,
      default_include_surcharge: false,
      default_show_yesterday: true,
      default_view_mode: "day",
      default_period_days: 7,
      default_cheapest_window: 3,
    };
  }

  getCardSize() {
    return 7;
  }

  /**
   * Anger rutnätsinställningar för Home Assistants moderna Sections-vy (type: grid).
   * Viktigt: rows måste vara "auto" (inte ett låst heltal) så att kortet anpassar sin
   * höjd dynamiskt efter innehållet och aldrig överlappar efterföljande kort i sektionen.
   * @returns {object} Grid-alternativ för Sections-layouten.
   */
  getGridOptions() {
    return {
      columns: 12,
      min_columns: 6,
      rows: "auto",
    };
  }

  /**
   * Tar emot och normaliserar kortkonfigurationen från Lovelace.
   * @param {object} config - Användarens kortkonfiguration.
   */
  setConfig(config) {
    if (!config || typeof config !== "object") {
      throw new Error("Ogiltig konfiguration för Elpris Kvart-kortet.");
    }
    const merged = { ...DEFAULT_CONFIG, ...config };
    merged.default_unit = merged.default_unit === "sek" ? "sek" : "ore";
    merged.default_view_mode = ["day", "48h", "7d", "period"].includes(merged.default_view_mode)
      ? merged.default_view_mode
      : "day";
    const parsedPeriod = Number(merged.default_period_days);
    merged.default_period_days = PERIOD_PRESET_DAYS.includes(parsedPeriod) ? parsedPeriod : 7;
    const parsedWin = Number(merged.default_cheapest_window);
    merged.default_cheapest_window = WINDOW_OPTIONS.includes(parsedWin) ? parsedWin : 0;

    const defaultsSig = JSON.stringify({
      u: merged.default_unit,
      v: Boolean(merged.default_include_vat),
      s: Boolean(merged.default_include_surcharge),
      y: Boolean(merged.default_show_yesterday),
      m: merged.default_view_mode,
      p: merged.default_period_days,
      w: merged.default_cheapest_window,
      a: merged.price_area,
    });

    this._config = merged;
    if (defaultsSig !== this._configSignature) {
      this._configSignature = defaultsSig;
      const today = getLocalTodayIso();
      this._state.unit = merged.default_unit;
      this._state.includeVat = Boolean(merged.default_include_vat);
      this._state.includeSurcharge = Boolean(merged.default_include_surcharge);
      this._state.showYesterday = Boolean(merged.default_show_yesterday);
      this._state.viewMode = merged.default_view_mode;
      this._state.periodPreset = merged.default_period_days;
      this._state.rangeEnd = today;
      this._state.rangeStart = shiftIsoDate(today, -(merged.default_period_days - 1));
      this._state.windowHours = merged.default_cheapest_window;
      this._state.selectedDate = today;
      this._resetZoom(false);
      this._lastFetchKey = "";
    }

    if (this._hass) {
      this._triggerDataFetchIfNeeded(true);
    } else {
      this._render();
    }
  }

  /**
   * Tar emot Home Assistant-objektet och triggar datahämtning endast när det behövs.
   * @param {object} hass - Home Assistants tillståndsobjekt.
   */
  set hass(hass) {
    this._hass = hass;
    if (!hass) return;

    let latestStamp = "";
    if (hass.states) {
      for (const entityId of Object.keys(hass.states)) {
        if (entityId.startsWith("sensor.elpris_kvart_")) {
          const st = hass.states[entityId];
          const stamp = st?.attributes?.last_api_data_update || "";
          if (stamp > latestStamp) latestStamp = stamp;
        }
      }
    }

    const apiUpdated = latestStamp !== "" && latestStamp !== this._lastApiStamp;
    if (apiUpdated) {
      this._lastApiStamp = latestStamp;
    }
    this._triggerDataFetchIfNeeded(apiUpdated);
  }

  connectedCallback() {
    this._scheduleQuarterTick();
    if (this._hass) {
      this._triggerDataFetchIfNeeded(true);
    } else {
      this._render();
    }
  }

  disconnectedCallback() {
    if (this._quarterTimer) {
      clearTimeout(this._quarterTimer);
      this._quarterTimer = null;
    }
  }

  /**
   * Nollställer aktivt zoomutsnitt.
   * @param {boolean} rerender - Om kortet ska ritas om direkt.
   */
  _resetZoom(rerender = true) {
    this._state.zoomStart = null;
    this._state.zoomEnd = null;
    if (rerender) this._render();
  }

  /**
   * Schemalägger automatisk omritning vid varje kvartsskifte (00, 15, 30, 45).
   */
  _scheduleQuarterTick() {
    if (this._quarterTimer) {
      clearTimeout(this._quarterTimer);
    }
    const now = new Date();
    const nextQuarterMin = (Math.floor(now.getMinutes() / 15) + 1) * 15;
    const nextTick = new Date(now.getTime());
    nextTick.setMinutes(nextQuarterMin, 1, 0);
    const delayMs = Math.max(5000, nextTick.getTime() - now.getTime());

    this._quarterTimer = setTimeout(() => {
      const todayIso = getLocalTodayIso();
      if (
        this._state.viewMode === "day" &&
        this._dayPayload?.today_date &&
        this._state.selectedDate === this._dayPayload.today_date &&
        todayIso !== this._state.selectedDate
      ) {
        this._state.selectedDate = todayIso;
        this._triggerDataFetchIfNeeded(true);
      } else {
        this._render();
      }
      this._scheduleQuarterTick();
    }, delayMs);
  }

  /**
   * Avgör måldatum beroende på aktiv vy.
   * @returns {string} ISO-datum.
   */
  _effectiveTargetDate() {
    const todayIso = this._dayPayload?.today_date || getLocalTodayIso();
    if (this._state.viewMode === "tomorrow") {
      return shiftIsoDate(todayIso, 1);
    }
    if (this._state.viewMode === "48h") {
      return todayIso;
    }
    return this._state.selectedDate || todayIso;
  }

  /**
   * Hämtar prisdata via Home Assistants WebSocket-API när vy, datum, period eller område ändras.
   * @param {boolean} force - Tvinga hämtning även vid oförändrad nyckel.
   */
  async _triggerDataFetchIfNeeded(force = false) {
    if (!this._hass) return;

    const targetDate = this._effectiveTargetDate();
    const area = (this._config.price_area || "").trim().toUpperCase();
    const fetchKey =
      this._state.viewMode === "period"
        ? `period|${this._state.rangeStart}|${this._state.rangeEnd}|${area}`
        : `${this._state.viewMode}|${targetDate}|${area}`;

    if (
      !force &&
      fetchKey === this._lastFetchKey &&
      (this._dayPayload || this._summaryPayload || this._rangePayload)
    ) {
      return;
    }

    this._lastFetchKey = fetchKey;
    const reqId = ++this._requestSeq;
    this._loading = true;
    this._error = null;
    this._resetZoom(false);
    this._render();

    try {
      if (this._state.viewMode === "period") {
        const rangeMsg = {
          type: WS_GET_RANGE_PRICES,
          start_date: this._state.rangeStart,
          end_date: this._state.rangeEnd,
        };
        if (area) rangeMsg.price_area = area;
        const rangeRes = await this._hass.callWS(rangeMsg);
        if (reqId !== this._requestSeq) return;
        this._rangePayload = rangeRes;
        this._state.rangeStart = rangeRes.start_date;
        this._state.rangeEnd = rangeRes.end_date;

        if (!this._dayPayload || this._dayPayload.price_area !== rangeRes.price_area) {
          const dayMsg = {
            type: WS_GET_DAY_PRICES,
            include_previous_day: true,
            include_next_day: false,
          };
          if (area) dayMsg.price_area = area;
          const dayRes = await this._hass.callWS(dayMsg);
          if (reqId !== this._requestSeq) return;
          this._dayPayload = dayRes;
        }
      } else if (this._state.viewMode === "7d") {
        const msg = {
          type: WS_GET_PERIOD_SUMMARY,
          end_date: targetDate,
          days: 7,
        };
        if (area) msg.price_area = area;
        const summaryRes = await this._hass.callWS(msg);
        if (reqId !== this._requestSeq) return;
        this._summaryPayload = summaryRes;

        if (!this._dayPayload || this._dayPayload.price_area !== summaryRes.price_area) {
          const dayMsg = {
            type: WS_GET_DAY_PRICES,
            include_previous_day: true,
            include_next_day: false,
          };
          if (area) dayMsg.price_area = area;
          const dayRes = await this._hass.callWS(dayMsg);
          if (reqId !== this._requestSeq) return;
          this._dayPayload = dayRes;
        }
      } else {
        const msg = {
          type: WS_GET_DAY_PRICES,
          date: targetDate,
          include_previous_day: true,
          include_next_day: this._state.viewMode === "48h",
        };
        if (area) msg.price_area = area;
        const dayRes = await this._hass.callWS(msg);
        if (reqId !== this._requestSeq) return;
        this._dayPayload = dayRes;
      }
      this._loading = false;
      this._error = null;
    } catch (err) {
      if (reqId !== this._requestSeq) return;
      this._loading = false;
      this._error = err?.message || "Kunde inte hämta prisdata från Elpris Kvart.";
    }
    this._render();
  }

  /**
   * Omvandlar ett rått spotpris i SEK/kWh (exkl. moms & påslag) till valt visningsvärde.
   */
  _convertPrice(rawSek) {
    if (rawSek === null || rawSek === undefined || Number.isNaN(Number(rawSek))) {
      return null;
    }
    const surchargeOre = Number(
      this._dayPayload?.surcharge_ore ??
        this._rangePayload?.surcharge_ore ??
        this._summaryPayload?.surcharge_ore ??
        0
    );
    const vatMult = Number(
      this._dayPayload?.vat_multiplier ??
        this._rangePayload?.vat_multiplier ??
        this._summaryPayload?.vat_multiplier ??
        1.25
    );

    const surchargeSek = this._state.includeSurcharge ? surchargeOre / 100.0 : 0.0;
    const withVatSek = (Number(rawSek) + surchargeSek) * (this._state.includeVat ? vatMult : 1.0);

    if (this._state.unit === "ore") {
      return Math.round(withVatSek * 100.0 * 100) / 100;
    }
    return Math.round(withVatSek * 10000) / 10000;
  }

  _formatValue(val, compact = false) {
    if (val === null || val === undefined || Number.isNaN(val)) {
      return "--";
    }
    if (this._state.unit === "ore") {
      const decimals = compact ? 1 : 2;
      return val.toFixed(decimals).replace(".", ",");
    }
    const decimals = compact ? 2 : 3;
    return val.toFixed(decimals).replace(".", ",");
  }

  _unitLabel(shortForm = false) {
    if (this._state.unit === "ore") {
      return shortForm ? "öre" : "öre/kWh";
    }
    return shortForm ? "SEK" : "SEK/kWh";
  }

  /**
   * Hittar det billigaste sammanhängande fönstret om N timmar (N * 4 kvartar) i given serie.
   */
  _findCheapestWindow(points, hours, startFromIdx = 0, multiDay = false) {
    if (!hours || hours <= 0 || !Array.isArray(points)) return null;
    const windowLen = hours * 4;
    const safeStart = Math.max(0, startFromIdx);
    if (points.length - safeStart < windowLen) return null;

    let bestStart = -1;
    let bestAvg = Infinity;

    for (let i = safeStart; i <= points.length - windowLen; i++) {
      let sum = 0;
      let valid = true;
      for (let j = 0; j < windowLen; j++) {
        const v = points[i + j]?.value;
        if (v === null || v === undefined || Number.isNaN(v)) {
          valid = false;
          break;
        }
        sum += v;
      }
      if (!valid) continue;
      const avg = sum / windowLen;
      if (avg < bestAvg) {
        bestAvg = avg;
        bestStart = i;
      }
    }

    if (bestStart < 0) return null;
    const endIdx = bestStart + windowLen - 1;
    const startPt = points[bestStart];
    const endPt = points[endIdx];
    const startLabel = formatStamp(startPt.time_start, multiDay);
    const endLabel = endPt.time_end ? formatHhMm(endPt.time_end) : "--:--";

    return {
      startIdx: bestStart,
      endIdx,
      avgValue: bestAvg,
      startLabel,
      endLabel,
    };
  }

  /**
   * Returnerar gradient-URL för staplar utifrån relativ prisnivå.
   */
  _barFill(val, minVal, maxVal) {
    if (maxVal <= minVal) return "url(#ekLowGrad)";
    const ratio = (val - minVal) / (maxVal - minVal);
    if (ratio <= 0.33) return "url(#ekLowGrad)";
    if (ratio <= 0.68) return "url(#ekMidGrad)";
    return "url(#ekHighGrad)";
  }

  /**
   * Zoomar in eller ut med en faktor centrerat runt nuvarande utsnitt.
   * @param {number} factor - < 1 för att zooma in (t.ex. 0.5), > 1 för att zooma ut (t.ex. 2.0).
   * @param {number} totalLen - Totalt antal punkter i fullSeries.
   */
  _zoomByFactor(factor, totalLen) {
    if (totalLen <= MIN_ZOOM_POINTS) return;
    const curStart = this._state.zoomStart ?? 0;
    const curEnd = this._state.zoomEnd ?? totalLen - 1;
    const curSpan = curEnd - curStart + 1;
    const newSpan = clampInt(curSpan * factor, MIN_ZOOM_POINTS, totalLen);

    if (newSpan >= totalLen) {
      this._resetZoom(true);
      return;
    }

    const center = (curStart + curEnd) / 2;
    let nextStart = Math.round(center - newSpan / 2);
    nextStart = clampInt(nextStart, 0, totalLen - newSpan);
    this._state.zoomStart = nextStart;
    this._state.zoomEnd = nextStart + newSpan - 1;
    this._render();
  }

  /**
   * Panorerar det inzoomade utsnittet vänster eller höger längs serien.
   * @param {number} direction - -1 för bakåt, +1 för framåt.
   * @param {number} totalLen - Totalt antal punkter i fullSeries.
   */
  _panZoomWindow(direction, totalLen) {
    if (this._state.zoomStart === null || this._state.zoomEnd === null) return;
    const span = this._state.zoomEnd - this._state.zoomStart + 1;
    if (span >= totalLen) return;
    const step = Math.max(4, Math.round(span * 0.35)) * direction;
    const nextStart = clampInt(this._state.zoomStart + step, 0, totalLen - span);
    this._state.zoomStart = nextStart;
    this._state.zoomEnd = nextStart + span - 1;
    this._render();
  }

  /**
   * Renderar hela kortet i Shadow DOM.
   */
  _render() {
    if (!this.shadowRoot) return;

    const cfg = this._config;
    const payload = this._dayPayload;
    const area =
      payload?.price_area ||
      this._rangePayload?.price_area ||
      this._summaryPayload?.price_area ||
      cfg.price_area ||
      "SE";
    const surchargeOre = Number(
      payload?.surcharge_ore ??
        this._rangePayload?.surcharge_ore ??
        this._summaryPayload?.surcharge_ore ??
        0
    );
    const todayIso = payload?.today_date || getLocalTodayIso();
    const tomorrowIso = shiftIsoDate(todayIso, 1);
    const yesterdayIso = shiftIsoDate(todayIso, -1);
    const tomorrowAvailable = Boolean(payload?.tomorrow_available);

    const cardTitle = cfg.title && cfg.title.trim() ? cfg.title.trim() : `Elpris Kvart · ${area}`;

    // Bestäm lägesbadge
    let modeBadge = "Idag";
    if (this._state.viewMode === "period") {
      const dCount = this._rangePayload?.days_count || "";
      modeBadge = dCount ? `Period · ${dCount} dygn` : "Valfri period";
    } else if (this._state.viewMode === "7d") {
      modeBadge = "7 dagar";
    } else if (this._state.viewMode === "48h") {
      modeBadge = "48h (Idag + Imorgon)";
    } else if (this._state.viewMode === "tomorrow" || this._state.selectedDate === tomorrowIso) {
      modeBadge = "Imorgon";
    } else if (this._state.selectedDate === todayIso) {
      modeBadge = "Idag";
    } else if (this._state.selectedDate === yesterdayIso) {
      modeBadge = "Igår";
    } else {
      modeBadge = this._state.selectedDate;
    }

    // Bygg fullständig serie beroende på vy
    const dayPointsRaw = payload?.day?.points || [];
    const prevPointsRaw = payload?.previous_day?.points || [];
    const nextPointsRaw = payload?.next_day?.points || [];
    const rangePointsRaw = this._rangePayload?.points || [];

    const convertedDay = dayPointsRaw.map((p) => ({
      ...p,
      dayTag: payload?.day?.date || todayIso,
      value: this._convertPrice(p.sek_per_kwh),
    }));
    const convertedPrev = prevPointsRaw.map((p) => ({
      ...p,
      value: this._convertPrice(p.sek_per_kwh),
    }));
    const convertedNext = nextPointsRaw.map((p) => ({
      ...p,
      dayTag: payload?.next_day?.date || tomorrowIso,
      value: this._convertPrice(p.sek_per_kwh),
    }));
    const convertedRange = rangePointsRaw.map((p) => ({
      ...p,
      dayTag: p.date || "",
      value: this._convertPrice(p.sek_per_kwh),
    }));

    let fullSeries = convertedDay;
    if (this._state.viewMode === "48h") {
      fullSeries = [...convertedDay, ...convertedNext];
    } else if (this._state.viewMode === "period") {
      fullSeries = convertedRange;
    }

    const isMultiDayTimeline = this._state.viewMode === "48h" || this._state.viewMode === "period";

    // Tillämpa aktiv zoom (zoomStart..zoomEnd)
    let zStart = 0;
    let zEnd = Math.max(0, fullSeries.length - 1);
    let isZoomed = false;
    if (
      this._state.viewMode !== "7d" &&
      fullSeries.length > 0 &&
      this._state.zoomStart !== null &&
      this._state.zoomEnd !== null
    ) {
      zStart = clampInt(this._state.zoomStart, 0, fullSeries.length - 1);
      zEnd = clampInt(this._state.zoomEnd, zStart, fullSeries.length - 1);
      isZoomed = zStart > 0 || zEnd < fullSeries.length - 1;
    }

    const visibleSeries =
      fullSeries.length > 0 ? fullSeries.slice(zStart, zEnd + 1) : [];
    const visiblePrev =
      !isMultiDayTimeline && convertedPrev.length > 0
        ? convertedPrev.slice(zStart, Math.min(convertedPrev.length, zEnd + 1))
        : [];

    // Statistik för synligt utsnitt (eller 7d)
    let stats = { min: null, minTime: "--:--", avg: null, max: null, maxTime: "--:--", diffPrevAvg: null };
    if (this._state.viewMode === "7d" && this._summaryPayload?.days_summary?.length) {
      const validDays = this._summaryPayload.days_summary.filter((d) => d.count > 0);
      if (validDays.length > 0) {
        let minObj = validDays[0];
        let maxObj = validDays[0];
        let sumAvg = 0;
        for (const d of validDays) {
          if (d.min_sek < minObj.min_sek) minObj = d;
          if (d.max_sek > maxObj.max_sek) maxObj = d;
          sumAvg += d.avg_sek;
        }
        stats.min = this._convertPrice(minObj.min_sek);
        stats.minTime = minObj.date.slice(5);
        stats.max = this._convertPrice(maxObj.max_sek);
        stats.maxTime = maxObj.date.slice(5);
        stats.avg = this._convertPrice(sumAvg / validDays.length);
      }
    } else if (visibleSeries.length > 0) {
      let minPt = visibleSeries[0];
      let maxPt = visibleSeries[0];
      let sum = 0;
      for (const pt of visibleSeries) {
        if (pt.value < minPt.value) minPt = pt;
        if (pt.value > maxPt.value) maxPt = pt;
        sum += pt.value;
      }
      stats.min = minPt.value;
      stats.minTime = formatStamp(minPt.time_start, isMultiDayTimeline);
      stats.max = maxPt.value;
      stats.maxTime = formatStamp(maxPt.time_start, isMultiDayTimeline);
      stats.avg = sum / visibleSeries.length;

      if (visiblePrev.length > 0 && !isMultiDayTimeline) {
        const prevAvg = visiblePrev.reduce((acc, p) => acc + p.value, 0) / visiblePrev.length;
        stats.diffPrevAvg = stats.avg - prevAvg;
      }
    }

    // Live-pris i toppen
    const now = new Date();
    const currentQ = quarterIndexFromDate(now);
    const isViewingToday =
      (this._state.viewMode === "day" &&
        (payload?.day?.date === todayIso || this._state.selectedDate === todayIso)) ||
      this._state.viewMode === "48h";

    let liveVal = null;
    let nextDeltaText = "";
    let vsAvgText = "";

    // Hitta index för "Nu" i fullSeries (fungerar även om idag ingår i en Period!)
    let globalNowIdx = -1;
    if (fullSeries.length > 0) {
      globalNowIdx = fullSeries.findIndex((pt) => {
        const st = new Date(pt.time_start);
        const ptIso = `${st.getFullYear()}-${String(st.getMonth() + 1).padStart(2, "0")}-${String(st.getDate()).padStart(2, "0")}`;
        return (
          ptIso === todayIso &&
          st.getHours() === now.getHours() &&
          Math.floor(st.getMinutes() / 15) === Math.floor(now.getMinutes() / 15)
        );
      });
      if (globalNowIdx < 0 && isViewingToday && convertedDay.length > 0) {
        globalNowIdx = Math.min(currentQ, convertedDay.length - 1);
      }
    }

    if (globalNowIdx >= 0 && fullSeries[globalNowIdx]) {
      const nowMatch = fullSeries[globalNowIdx];
      liveVal = nowMatch.value;
      const nextPt = fullSeries[globalNowIdx + 1];
      const nowStart = formatHhMm(nowMatch.time_start);
      const nowEnd = nowMatch.time_end ? formatHhMm(nowMatch.time_end) : "";

      if (nextPt) {
        const delta = nextPt.value - liveVal;
        const arrow = delta < -0.0001 ? "↓" : delta > 0.0001 ? "↑" : "→";
        const sign = delta > 0 ? "+" : "";
        nextDeltaText = `Nu (${nowStart}–${nowEnd}) · Nästa kvart ${formatHhMm(nextPt.time_start)}: ${this._formatValue(nextPt.value, true)} ${this._unitLabel(true)} (${sign}${this._formatValue(delta, true)} ${arrow})`;
      } else {
        nextDeltaText = `Nu (${nowStart}–${nowEnd})`;
      }

      if (stats.avg && stats.avg !== 0) {
        const pct = Math.round(((liveVal - stats.avg) / Math.abs(stats.avg)) * 100);
        vsAvgText = `${pct >= 0 ? "+" : ""}${pct} % mot ${isZoomed ? "utsnittets" : "periodens"} snitt`;
      }
    } else if (stats.avg !== null) {
      liveVal = stats.avg;
      vsAvgText = isZoomed ? "Medel i inzoomat utsnitt" : `Medelpris (${modeBadge})`;
      nextDeltaText =
        this._state.viewMode === "7d"
          ? "Klicka på en dag i grafen för att öppna alla 96 kvartar"
          : `Visar ${visibleSeries.length} kvartspunkter (${this._state.includeVat ? "inkl. 25 % moms" : "exkl. moms"})`;
    }

    // Billigaste sammanhängande timfönster i det synliga utsnittet
    const localNowInVisible = globalNowIdx >= zStart && globalNowIdx <= zEnd ? globalNowIdx - zStart : -1;
    const rawWinStart =
      this._state.viewMode === "48h" && !isZoomed && localNowInVisible >= 0 ? localNowInVisible : 0;
    const effectiveWinStart =
      visibleSeries.length - rawWinStart >= this._state.windowHours * 4 ? rawWinStart : 0;
    const cheapestWin =
      this._state.viewMode !== "7d" && this._state.windowHours > 0
        ? this._findCheapestWindow(visibleSeries, this._state.windowHours, effectiveWinStart, isMultiDayTimeline)
        : null;

    const surchargeBtnLabel =
      surchargeOre > 0
        ? `+ Påslag (${String(surchargeOre).replace(".", ",")} öre)`
        : "+ Påslag";

    const hasAnyToolbar =
      cfg.show_history_controls ||
      cfg.show_view_selector ||
      cfg.show_unit_toggle ||
      cfg.show_vat_toggle ||
      cfg.show_surcharge_toggle ||
      cfg.show_yesterday_toggle;

    // Information om aktiv zoom
    let zoomSpanLabel = "";
    if (isZoomed && visibleSeries.length > 0) {
      const firstPt = visibleSeries[0];
      const lastPt = visibleSeries[visibleSeries.length - 1];
      const startStr = formatStamp(firstPt.time_start, isMultiDayTimeline);
      const endStr = lastPt.time_end
        ? formatStamp(lastPt.time_end, isMultiDayTimeline)
        : formatStamp(lastPt.time_start, isMultiDayTimeline);
      zoomSpanLabel = `${startStr} – ${endStr} (${visibleSeries.length} kvartar)`;
    }

    const chartMarkup =
      this._state.viewMode === "7d"
        ? this._build7DaySvg()
        : this._buildTimelineAndMinimapSvg({
            fullSeries,
            visibleSeries,
            visiblePrev,
            zStart,
            zEnd,
            isZoomed,
            isMultiDayTimeline,
            stats,
            cheapestWin,
            localNowInVisible,
            showMinimap: cfg.show_zoom_controls !== false && (isMultiDayTimeline || isZoomed) && fullSeries.length > MIN_ZOOM_POINTS,
          });

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          width: 100%;
          height: auto;
          box-sizing: border-box;
        }
        ha-card {
          display: block;
          width: 100%;
          height: auto;
          position: relative;
          overflow: hidden;
          padding: 16px;
          border-radius: var(--ha-card-border-radius, 18px);
          background: var(--ha-card-background, var(--card-background-color, #fff));
          color: var(--primary-text-color, #1f2937);
          box-sizing: border-box;
        }
        ha-card::before {
          content: "";
          position: absolute;
          top: 0;
          left: 0;
          right: 0;
          height: 3px;
          background: linear-gradient(90deg, var(--success-color, #2e7d32), var(--primary-color, #03a9f4), var(--warning-color, #ed6c02));
          opacity: 0.85;
        }
        .ek-stack {
          container-type: inline-size;
          display: flex;
          flex-direction: column;
          gap: 12px;
        }
        .ek-header {
          display: flex;
          flex-wrap: wrap;
          align-items: flex-start;
          justify-content: space-between;
          gap: 10px;
        }
        .ek-title-row {
          display: flex;
          align-items: center;
          flex-wrap: wrap;
          gap: 8px;
        }
        .ek-icon {
          width: 30px;
          height: 30px;
          border-radius: 9px;
          display: inline-flex;
          align-items: center;
          justify-content: center;
          background: rgba(3, 169, 244, 0.14);
          color: var(--primary-color, #03a9f4);
          font-size: 16px;
        }
        .ek-title {
          margin: 0;
          font-size: 1.12rem;
          font-weight: 700;
          letter-spacing: -0.01em;
          line-height: 1.25;
        }
        .ek-badge {
          font-size: 0.74rem;
          font-weight: 600;
          padding: 3px 10px;
          border-radius: 999px;
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.14));
          color: var(--primary-text-color);
        }
        .ek-badge-zoom {
          background: rgba(3, 169, 244, 0.16);
          color: var(--primary-color, #03a9f4);
        }
        .ek-subtext {
          margin: 4px 0 0 0;
          font-size: 0.78rem;
          color: var(--secondary-text-color, #6b7280);
        }
        .ek-live-box {
          text-align: right;
        }
        .ek-live-val {
          font-size: 1.75rem;
          font-weight: 800;
          letter-spacing: -0.02em;
          line-height: 1.05;
          font-variant-numeric: tabular-nums;
        }
        .ek-live-unit {
          font-size: 0.78rem;
          font-weight: 600;
          color: var(--secondary-text-color, #6b7280);
          margin-left: 3px;
        }
        .ek-live-vs {
          font-size: 0.75rem;
          font-weight: 500;
          color: var(--secondary-text-color, #6b7280);
          margin-top: 3px;
        }
        .ek-toolbar {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          padding-top: 10px;
          border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.18));
        }
        .ek-period-bar {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          padding: 8px 10px;
          border-radius: 12px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.22));
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.07));
          font-size: 0.76rem;
        }
        .ek-period-inputs {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 6px;
        }
        .ek-group {
          display: inline-flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 3px;
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.1));
          padding: 3px;
          border-radius: 10px;
        }
        .ek-toggles {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 6px;
        }
        button.ek-btn {
          appearance: none;
          border: 1px solid transparent;
          background: transparent;
          color: var(--secondary-text-color, #6b7280);
          font-family: inherit;
          font-size: 0.75rem;
          font-weight: 600;
          padding: 5px 9px;
          border-radius: 8px;
          cursor: pointer;
          transition: all 0.15s ease;
          white-space: nowrap;
        }
        button.ek-btn:hover {
          color: var(--primary-text-color);
          background: rgba(127, 127, 127, 0.13);
        }
        button.ek-btn.active {
          background: var(--primary-color, #03a9f4);
          color: var(--text-primary-color, #ffffff);
          box-shadow: 0 1px 4px rgba(0, 0, 0, 0.14);
        }
        button.ek-chip {
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.26));
          background: var(--card-background-color, transparent);
        }
        button.ek-chip.active {
          border-color: var(--primary-color, #03a9f4);
          background: var(--primary-color, #03a9f4);
          color: var(--text-primary-color, #ffffff);
        }
        button.ek-zoom-reset {
          background: rgba(3, 169, 244, 0.15);
          color: var(--primary-color, #03a9f4);
          border: 1px solid rgba(3, 169, 244, 0.35);
        }
        button.ek-zoom-reset:hover {
          background: var(--primary-color, #03a9f4);
          color: var(--text-primary-color, #ffffff);
        }
        input.ek-date {
          border: 1px solid transparent;
          border-radius: 6px;
          background: transparent;
          color: var(--primary-text-color);
          font-family: inherit;
          font-size: 0.76rem;
          font-weight: 600;
          padding: 3px 5px;
          cursor: pointer;
          outline: none;
        }
        .ek-period-inputs input.ek-date {
          background: var(--card-background-color, rgba(255, 255, 255, 0.6));
          border-color: var(--divider-color, rgba(127, 127, 127, 0.28));
          padding: 4px 7px;
        }
        .ek-stats {
          display: grid;
          grid-template-columns: repeat(3, minmax(0, 1fr));
          gap: 9px;
        }
        .ek-stat-card {
          position: relative;
          overflow: hidden;
          display: flex;
          flex-direction: column;
          justify-content: space-between;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.18));
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.05));
          border-radius: 13px;
          padding: 9px 11px 9px 13px;
          min-width: 0;
        }
        .ek-stat-card::after {
          content: "";
          position: absolute;
          top: 0;
          left: 0;
          bottom: 0;
          width: 3px;
          border-radius: 3px 0 0 3px;
        }
        .ek-stat-low::after { background: var(--success-color, #2e7d32); }
        .ek-stat-avg::after { background: var(--primary-color, #03a9f4); }
        .ek-stat-high::after { background: var(--error-color, #d32f2f); }
        .ek-stat-label {
          font-size: 0.73rem;
          font-weight: 500;
          color: var(--secondary-text-color, #6b7280);
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .ek-stat-val-row {
          margin-top: 3px;
          display: flex;
          align-items: baseline;
          gap: 4px;
          font-variant-numeric: tabular-nums;
        }
        .ek-stat-val {
          font-size: 1.18rem;
          font-weight: 750;
          line-height: 1.15;
        }
        .ek-stat-unit {
          font-size: 0.72rem;
          color: var(--secondary-text-color, #6b7280);
        }
        .ek-stat-sub {
          margin-top: 2px;
          font-size: 0.71rem;
          color: var(--secondary-text-color, #6b7280);
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .ek-chart-bar {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          padding: 6px 10px;
          border-radius: 10px;
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.08));
          font-size: 0.75rem;
          color: var(--secondary-text-color, #6b7280);
        }
        .ek-readout-left {
          flex: 1 1 240px;
          min-width: 0;
        }
        .ek-zoom-tools {
          display: inline-flex;
          align-items: center;
          gap: 3px;
        }
        .ek-legend {
          display: inline-flex;
          flex-wrap: wrap;
          align-items: center;
          gap: 10px;
          font-size: 0.73rem;
        }
        .ek-legend-item {
          display: inline-flex;
          align-items: center;
          gap: 5px;
        }
        .ek-chart-wrap {
          position: relative;
          width: 100%;
          user-select: none;
          touch-action: pan-y;
          display: flex;
          flex-direction: column;
          gap: 6px;
        }
        svg.ek-svg {
          width: 100%;
          height: auto;
          display: block;
          overflow: visible;
        }
        svg.ek-minimap {
          width: 100%;
          height: auto;
          display: block;
          border-radius: 8px;
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.07));
          cursor: pointer;
        }
        .ek-day-bar-hit {
          cursor: pointer;
        }
        .ek-day-bar-hit:hover rect.ek-7d-bg {
          fill-opacity: 0.16;
        }
        .ek-footer {
          display: flex;
          flex-wrap: wrap;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          padding-top: 10px;
          border-top: 1px solid var(--divider-color, rgba(127, 127, 127, 0.18));
          font-size: 0.76rem;
        }
        .ek-empty {
          min-height: 190px;
          display: flex;
          align-items: center;
          justify-content: center;
          padding: 24px 12px;
          text-align: center;
          border-radius: 12px;
          background: var(--secondary-background-color, rgba(127, 127, 127, 0.06));
          color: var(--secondary-text-color, #6b7280);
          font-size: 0.85rem;
        }
        @container (max-width: 440px) {
          .ek-live-val {
            font-size: 1.45rem;
          }
          .ek-stat-val {
            font-size: 1.02rem;
          }
          .ek-stat-card {
            padding: 8px 9px 8px 11px;
          }
        }
        @media (max-width: 520px) {
          ha-card {
            padding: 13px;
          }
          .ek-live-val {
            font-size: 1.4rem;
          }
          .ek-stat-val {
            font-size: 1.02rem;
          }
        }
      </style>

      <ha-card>
        <div class="ek-stack">
          <!-- Sidhuvud -->
          <div class="ek-header">
            <div>
              <div class="ek-title-row">
                <span class="ek-icon">⚡</span>
                <h2 class="ek-title">${escapeHtml(cardTitle)}</h2>
                <span class="ek-badge">${escapeHtml(modeBadge)}</span>
                ${
                  isZoomed
                    ? `<span class="ek-badge ek-badge-zoom" title="Inzoomat tidsutsnitt">🔍 ${escapeHtml(zoomSpanLabel)}</span>`
                    : ""
                }
              </div>
              ${
                cfg.show_header_live && nextDeltaText
                  ? `<p class="ek-subtext">${escapeHtml(nextDeltaText)}</p>`
                  : ""
              }
            </div>

            ${
              cfg.show_header_live
                ? `
              <div class="ek-live-box">
                <div>
                  <span class="ek-live-val">${this._formatValue(liveVal)}</span>
                  <span class="ek-live-unit">${escapeHtml(this._unitLabel(false))}</span>
                </div>
                ${vsAvgText ? `<div class="ek-live-vs">${escapeHtml(vsAvgText)}</div>` : ""}
              </div>
            `
                : ""
            }
          </div>

          <!-- Verktygsrad: Historik, Vyer & Visningsval -->
          ${
            hasAnyToolbar
              ? `
            <div class="ek-toolbar">
              <div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">
                ${
                  cfg.show_history_controls && this._state.viewMode !== "period"
                    ? `
                  <div class="ek-group">
                    <button type="button" class="ek-btn" data-action="prev-day" title="Föregående dygn">◀</button>
                    <input type="date" class="ek-date" id="ekDateInput" value="${escapeHtml(this._effectiveTargetDate())}" max="${escapeHtml(tomorrowIso)}" />
                    <button type="button" class="ek-btn" data-action="next-day" title="Nästa dygn">▶</button>
                  </div>
                `
                    : ""
                }
                ${
                  cfg.show_view_selector
                    ? `
                  <div class="ek-group">
                    <button type="button" class="ek-btn ${this._state.viewMode === "day" && this._state.selectedDate === todayIso ? "active" : ""}" data-action="view-today">Idag</button>
                    <button type="button" class="ek-btn ${this._state.viewMode === "tomorrow" ? "active" : ""}" data-action="view-tomorrow" title="${tomorrowAvailable ? "Visa morgondagens priser" : "Morgondagens priser släpps ca kl. 14:00"}">Imorgon${tomorrowAvailable ? "" : " · 14:00"}</button>
                    <button type="button" class="ek-btn ${this._state.viewMode === "48h" ? "active" : ""}" data-action="view-48h">48h</button>
                    <button type="button" class="ek-btn ${this._state.viewMode === "7d" ? "active" : ""}" data-action="view-7d">7 dagar</button>
                    <button type="button" class="ek-btn ${this._state.viewMode === "period" ? "active" : ""}" data-action="view-period">Period</button>
                  </div>
                `
                    : ""
                }
              </div>

              <div class="ek-toggles">
                ${
                  cfg.show_unit_toggle
                    ? `<button type="button" class="ek-btn ek-chip" data-action="toggle-unit" title="Växla mellan öre/kWh och SEK/kWh">${this._state.unit === "ore" ? "öre/kWh" : "SEK/kWh"}</button>`
                    : ""
                }
                ${
                  cfg.show_vat_toggle
                    ? `<button type="button" class="ek-btn ek-chip ${this._state.includeVat ? "active" : ""}" data-action="toggle-vat">${this._state.includeVat ? "Inkl. moms (25 %)" : "Exkl. moms"}</button>`
                    : ""
                }
                ${
                  cfg.show_surcharge_toggle
                    ? `<button type="button" class="ek-btn ek-chip ${this._state.includeSurcharge ? "active" : ""}" data-action="toggle-surcharge">${escapeHtml(surchargeBtnLabel)}</button>`
                    : ""
                }
                ${
                  cfg.show_yesterday_toggle && !isMultiDayTimeline && this._state.viewMode !== "7d"
                    ? `<button type="button" class="ek-btn ek-chip ${this._state.showYesterday ? "active" : ""}" data-action="toggle-yesterday">Gårdagen (grå)</button>`
                    : ""
                }
              </div>
            </div>
          `
              : ""
          }

          <!-- Valfri Period-väljare (Från – Till + Snabbval 3d / 7d / 14d / 30d) -->
          ${
            this._state.viewMode === "period"
              ? `
            <div class="ek-period-bar">
              <div class="ek-period-inputs">
                <span style="font-weight:600;">📅 Välj tidsperiod:</span>
                <label style="display:inline-flex;align-items:center;gap:4px;">
                  <span style="color:var(--secondary-text-color);">Från</span>
                  <input type="date" class="ek-date" id="ekRangeStart" value="${escapeHtml(this._state.rangeStart)}" max="${escapeHtml(tomorrowIso)}" />
                </label>
                <label style="display:inline-flex;align-items:center;gap:4px;">
                  <span style="color:var(--secondary-text-color);">Till</span>
                  <input type="date" class="ek-date" id="ekRangeEnd" value="${escapeHtml(this._state.rangeEnd)}" max="${escapeHtml(tomorrowIso)}" />
                </label>
              </div>
              <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <span style="color:var(--secondary-text-color);">Snabbval:</span>
                <div class="ek-group">
                  ${PERIOD_PRESET_DAYS.map(
                    (d) => `
                    <button type="button" class="ek-btn ${this._state.periodPreset === d ? "active" : ""}" data-period-days="${d}">${d}d</button>
                  `
                  ).join("")}
                </div>
              </div>
            </div>
          `
              : ""
          }

          <!-- KPI-kort: Lägsta, Medel, Högsta (jämnhög staplad layout även i smala sektioner) -->
          ${
            cfg.show_stats_cards
              ? `
            <div class="ek-stats">
              <div class="ek-stat-card ek-stat-low">
                <div class="ek-stat-label">${this._state.viewMode === "7d" ? "Lägst (7d)" : isZoomed ? "Lägst (utsnitt)" : "Lägsta kvart"}</div>
                <div class="ek-stat-val-row">
                  <span class="ek-stat-val" style="color: var(--success-color, #2e7d32);">${this._formatValue(stats.min)}</span>
                  <span class="ek-stat-unit">${escapeHtml(this._unitLabel(true))}</span>
                </div>
                <div class="ek-stat-sub">${isMultiDayTimeline || this._state.viewMode === "7d" ? escapeHtml(stats.minTime) : `kl. ${escapeHtml(stats.minTime)}`}</div>
              </div>

              <div class="ek-stat-card ek-stat-avg">
                <div class="ek-stat-label">${isZoomed ? "Medel (utsnitt)" : "Medelpris"}</div>
                <div class="ek-stat-val-row">
                  <span class="ek-stat-val">${this._formatValue(stats.avg)}</span>
                  <span class="ek-stat-unit">${escapeHtml(this._unitLabel(true))}</span>
                </div>
                <div class="ek-stat-sub">${
                  stats.diffPrevAvg !== null
                    ? `${stats.diffPrevAvg >= 0 ? "+" : ""}${this._formatValue(stats.diffPrevAvg, true)} mot föreg.`
                    : "Dygnssnitt"
                }</div>
              </div>

              <div class="ek-stat-card ek-stat-high">
                <div class="ek-stat-label">${this._state.viewMode === "7d" ? "Högst (7d)" : isZoomed ? "Högst (utsnitt)" : "Högsta kvart"}</div>
                <div class="ek-stat-val-row">
                  <span class="ek-stat-val" style="color: var(--error-color, #d32f2f);">${this._formatValue(stats.max)}</span>
                  <span class="ek-stat-unit">${escapeHtml(this._unitLabel(true))}</span>
                </div>
                <div class="ek-stat-sub">${isMultiDayTimeline || this._state.viewMode === "7d" ? escapeHtml(stats.maxTime) : `kl. ${escapeHtml(stats.maxTime)}`}</div>
              </div>
            </div>
          `
              : ""
          }

          <!-- Hover-/Markeringsrad + Zoom-kontroller -->
          <div class="ek-chart-bar">
            <div class="ek-readout-left" id="ekReadout">
              ${this._defaultReadoutHtml(visibleSeries.length > AREA_TO_BAR_THRESHOLD, isMultiDayTimeline)}
            </div>

            ${
              cfg.show_zoom_controls !== false && this._state.viewMode !== "7d" && fullSeries.length > MIN_ZOOM_POINTS
                ? `
              <div class="ek-zoom-tools">
                ${
                  isZoomed
                    ? `
                  <button type="button" class="ek-btn" data-zoom-act="pan-left" title="Panorera bakåt">◀</button>
                  <button type="button" class="ek-btn" data-zoom-act="pan-right" title="Panorera framåt">▶</button>
                `
                    : ""
                }
                <button type="button" class="ek-btn" data-zoom-act="in" title="Zooma in">🔍＋</button>
                <button type="button" class="ek-btn" data-zoom-act="out" title="Zooma ut">🔍－</button>
                ${
                  isZoomed
                    ? `<button type="button" class="ek-btn ek-zoom-reset" data-zoom-act="reset" title="Återställ till hela perioden (eller dubbelklicka i grafen)">Återställ</button>`
                    : ""
                }
              </div>
            `
                : ""
            }
          </div>

          <!-- Huvudgraf + Minimap -->
          <div class="ek-chart-wrap">
            ${
              this._error
                ? `<div class="ek-empty">${escapeHtml(this._error)}</div>`
                : this._loading && !payload && !this._summaryPayload && !this._rangePayload
                  ? `<div class="ek-empty">Hämtar elpriser…</div>`
                  : chartMarkup
            }
          </div>

          <!-- Bottenrad: Billigaste timfönster (Av / 2h / 3h / 4h / 5h / 6h) -->
          ${
            cfg.show_cheapest_window && this._state.viewMode !== "7d"
              ? `
            <div class="ek-footer">
              <div style="display:flex; flex-wrap:wrap; align-items:center; gap:6px;">
                <span style="font-weight:600;">🔋 Billigaste fönster:</span>
                <div class="ek-group">
                  ${WINDOW_OPTIONS.map(
                    (hrs) => `
                    <button type="button" class="ek-btn ${this._state.windowHours === hrs ? "active" : ""}" data-window="${hrs}">
                      ${hrs === 0 ? "Av" : `${hrs}h`}
                    </button>
                  `
                  ).join("")}
                </div>
              </div>
              <div style="color: var(--secondary-text-color, #6b7280); font-weight:500;">
                ${
                  cheapestWin
                    ? `${cheapestWin.startLabel}–${cheapestWin.endLabel} · snitt ${this._formatValue(cheapestWin.avgValue)} ${this._unitLabel(false)}`
                    : "Välj 2h–6h för att markera lägsta sammanhängande period"
                }
              </div>
            </div>
          `
              : ""
          }
        </div>
      </ha-card>
    `;

    this._bindEvents(todayIso, tomorrowIso, fullSeries.length);
    requestAnimationFrame(() => {
      this.dispatchEvent(new Event("iron-resize", { bubbles: true, composed: true }));
    });
  }

  /**
   * Standardtext i informationsraden ovanför grafen när ingen punkt hovras eller dras.
   */
  _defaultReadoutHtml(isAreaMode = false, isMultiDay = false) {
    if (this._state.viewMode === "7d") {
      return `
        <span>7-dagars prishistorik (min–medel–max per dygn) · Klicka på en stapel för 96-kvartsdetaljer</span>
      `;
    }
    const showGrayLegend = this._state.showYesterday && !isMultiDay;
    const tipText = isAreaMode
      ? "Dra över grafen för att markera & zooma in till enskilda kvartar"
      : "Dra i grafen för att markera & zooma · Hovra för kvartspris";

    return `
      <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;">
        <span>${escapeHtml(tipText)}</span>
        <span class="ek-legend">
          ${
            isAreaMode
              ? `<span class="ek-legend-item"><span style="width:12px;height:3px;border-radius:2px;background:var(--primary-color,#03a9f4);display:inline-block;"></span> Elpris</span>`
              : `
            <span class="ek-legend-item"><span style="width:8px;height:8px;border-radius:2px;background:var(--success-color,#2e7d32);display:inline-block;"></span> Lågt</span>
            <span class="ek-legend-item"><span style="width:8px;height:8px;border-radius:2px;background:var(--warning-color,#ed6c02);display:inline-block;"></span> Medel</span>
            <span class="ek-legend-item"><span style="width:8px;height:8px;border-radius:2px;background:var(--error-color,#d32f2f);display:inline-block;"></span> Högt</span>
          `
          }
          ${
            showGrayLegend
              ? `<span class="ek-legend-item"><span style="width:13px;height:2px;background:var(--secondary-text-color,#888);display:inline-block;"></span> Föreg. dygn</span>`
              : ""
          }
          <span class="ek-legend-item"><span style="width:13px;border-top:1.5px dashed var(--primary-text-color);display:inline-block;opacity:0.65;"></span> Snitt</span>
        </span>
      </div>
    `;
  }

  /**
   * Bygger huvudgrafen (adaptivt ytkurva vid > 140 punkter eller 15-minutersstaplar vid <= 140 punkter)
   * samt interaktiv markeringsruta (brush) och valfri minimap under grafen.
   */
  _buildTimelineAndMinimapSvg({
    fullSeries,
    visibleSeries,
    visiblePrev,
    zStart,
    zEnd,
    isZoomed,
    isMultiDayTimeline,
    stats,
    cheapestWin,
    localNowInVisible,
    showMinimap,
  }) {
    if (!visibleSeries || visibleSeries.length === 0) {
      this._activePlotMeta = null;
      const msg =
        this._state.viewMode === "tomorrow"
          ? "Morgondagens elpriser har ännu inte publicerats (släpps normalt ca kl. 13:45–14:00)."
          : "Inga elpriser hittades för den valda perioden.";
      return `<div class="ek-empty">${escapeHtml(msg)}</div>`;
    }

    const W = 720;
    const H = 256;
    const padL = 46;
    const padR = 14;
    const padT = 18;
    const padB = 30;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const totalSlots =
      !isZoomed && this._state.viewMode === "48h"
        ? Math.max(visibleSeries.length, 192)
        : !isZoomed && !isMultiDayTimeline
          ? Math.max(visibleSeries.length, 96)
          : visibleSeries.length;

    const isAreaMode = visibleSeries.length > AREA_TO_BAR_THRESHOLD;
    const drawPrev =
      this._state.showYesterday && !isMultiDayTimeline && visiblePrev.length > 0;

    const allVals = drawPrev
      ? [...visibleSeries.map((p) => p.value), ...visiblePrev.map((p) => p.value)]
      : visibleSeries.map((p) => p.value);

    const rawMin = Math.min(0, ...allVals);
    const rawMax = Math.max(...allVals);
    const span = Math.max(rawMax - rawMin, this._state.unit === "ore" ? 10 : 0.1);
    const yMax = rawMax + span * 0.11;
    const yMin = rawMin < 0 ? rawMin - span * 0.08 : 0;

    const xFor = (idx) => padL + (idx / Math.max(1, totalSlots)) * plotW;
    const barGap = totalSlots > 100 ? 0.6 : totalSlots > 50 ? 1.3 : 2.2;
    const barW = Math.max(1.5, plotW / Math.max(1, totalSlots) - barGap);
    const yFor = (v) => padT + plotH - ((v - yMin) / (yMax - yMin)) * plotH;
    const zeroY = yFor(0);

    const parts = [];

    // SVG-gradienter för modern finish
    parts.push(`
      <defs>
        <linearGradient id="ekAreaGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--primary-color, #03a9f4)" stop-opacity="0.38" />
          <stop offset="100%" stop-color="var(--primary-color, #03a9f4)" stop-opacity="0.02" />
        </linearGradient>
        <linearGradient id="ekLowGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--success-color, #2e7d32)" stop-opacity="0.95" />
          <stop offset="100%" stop-color="var(--success-color, #2e7d32)" stop-opacity="0.68" />
        </linearGradient>
        <linearGradient id="ekMidGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--warning-color, #ed6c02)" stop-opacity="0.95" />
          <stop offset="100%" stop-color="var(--warning-color, #ed6c02)" stop-opacity="0.68" />
        </linearGradient>
        <linearGradient id="ekHighGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="var(--error-color, #d32f2f)" stop-opacity="0.95" />
          <stop offset="100%" stop-color="var(--error-color, #d32f2f)" stop-opacity="0.7" />
        </linearGradient>
      </defs>
    `);

    // 1. Horisontella stödlinjer
    const steps = 4;
    for (let s = 0; s <= steps; s++) {
      const val = yMin + ((yMax - yMin) / steps) * s;
      const y = yFor(val);
      parts.push(
        `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--divider-color, rgba(127,127,127,0.22))" stroke-width="1" />`
      );
      const axisText =
        this._state.unit === "ore" ? String(Math.round(val)) : val.toFixed(2).replace(".", ",");
      parts.push(
        `<text x="${padL - 7}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--secondary-text-color, #6b7280)" font-size="12">${axisText}</text>`
      );
    }

    // 2. Billigaste sammanhängande timfönster
    if (cheapestWin) {
      const wx = xFor(cheapestWin.startIdx);
      const ww = ((cheapestWin.endIdx - cheapestWin.startIdx + 1) / Math.max(1, totalSlots)) * plotW;
      parts.push(
        `<rect x="${wx.toFixed(1)}" y="${padT}" width="${ww.toFixed(1)}" height="${plotH}" rx="5" fill="var(--success-color, #2e7d32)" fill-opacity="0.14" />`
      );
      parts.push(
        `<text x="${(wx + ww / 2).toFixed(1)}" y="${padT + 13}" text-anchor="middle" fill="var(--success-color, #2e7d32)" font-size="12" font-weight="600">${this._state.windowHours}h</text>`
      );
    }

    // 3. Vertikala dygnsgränser vid flerdagarsvy
    if (isMultiDayTimeline && visibleSeries.length > 1) {
      let prevDayTag = visibleSeries[0].dayTag;
      for (let i = 1; i < visibleSeries.length; i++) {
        const tag = visibleSeries[i].dayTag;
        if (tag && tag !== prevDayTag) {
          prevDayTag = tag;
          const dx = xFor(i);
          parts.push(
            `<line x1="${dx.toFixed(1)}" y1="${padT}" x2="${dx.toFixed(1)}" y2="${padT + plotH}" stroke="var(--divider-color, rgba(127,127,127,0.35))" stroke-width="1" stroke-dasharray="3,3" />`
          );
        }
      }
    }

    // 4. Huvuddata: Ytkurva (> 140 punkter) ELLER Gradientstaplar (<= 140 punkter)
    if (isAreaMode) {
      const linePts = visibleSeries.map((pt, i) => {
        const px = padL + (i / Math.max(1, visibleSeries.length - 1)) * plotW;
        const py = yFor(pt.value);
        return `${px.toFixed(1)},${py.toFixed(1)}`;
      });
      const firstX = padL.toFixed(1);
      const lastX = (padL + plotW).toFixed(1);
      const baseLineY = zeroY.toFixed(1);
      const areaD = `M${firstX},${baseLineY} L${linePts.join(" L")} L${lastX},${baseLineY} Z`;
      const strokeD = `M${linePts.join(" L")}`;

      parts.push(`<path d="${areaD}" fill="url(#ekAreaGrad)" />`);
      parts.push(
        `<path d="${strokeD}" fill="none" stroke="var(--primary-color, #03a9f4)" stroke-width="1.9" stroke-linejoin="round" />`
      );
    } else {
      for (let i = 0; i < visibleSeries.length; i++) {
        const val = visibleSeries[i].value;
        const x = xFor(i);
        const yVal = yFor(val);
        const rectY = val >= 0 ? yVal : zeroY;
        const rectH = Math.max(2, Math.abs(zeroY - yVal));
        const isPast = localNowInVisible >= 0 && i < localNowInVisible && !isZoomed;
        const opacity = isPast ? "0.45" : "0.95";
        const fill = this._barFill(val, stats.min ?? 0, stats.max ?? 1);
        const rx = barW > 4 ? "2.2" : "1.2";
        parts.push(
          `<rect x="${x.toFixed(1)}" y="${rectY.toFixed(1)}" width="${barW.toFixed(1)}" height="${rectH.toFixed(1)}" rx="${rx}" fill="${fill}" fill-opacity="${opacity}" />`
        );
      }
    }

    // Platshållarzon i utzoomad 48h-vy om imorgon ännu ej släppts
    if (!isZoomed && this._state.viewMode === "48h" && visibleSeries.length <= 96) {
      const mx = xFor(96);
      const mw = W - padR - mx;
      parts.push(
        `<rect x="${mx.toFixed(1)}" y="${padT}" width="${mw.toFixed(1)}" height="${plotH}" rx="5" fill="var(--secondary-text-color, #888)" fill-opacity="0.06" />`
      );
      parts.push(
        `<text x="${(mx + mw / 2).toFixed(1)}" y="${(padT + plotH / 2).toFixed(1)}" text-anchor="middle" fill="var(--secondary-text-color, #888)" font-size="12">Imorgon släpps ca 14:00</text>`
      );
    }

    // 5. Gårdagens kurva i grått
    if (drawPrev) {
      const prevSlots = !isZoomed ? Math.max(visiblePrev.length, 96) : visibleSeries.length;
      const dPath = visiblePrev
        .map((pt, idx) => {
          const px = padL + (idx / Math.max(1, prevSlots)) * plotW + barW / 2;
          const py = yFor(pt.value);
          return `${idx === 0 ? "M" : "L"}${px.toFixed(1)},${py.toFixed(1)}`;
        })
        .join(" ");
      parts.push(
        `<path d="${dPath}" fill="none" stroke="var(--secondary-text-color, #8a94a6)" stroke-width="2.1" stroke-opacity="0.8" stroke-linejoin="round" />`
      );
    }

    // 6. Medelprislinje (streckad)
    if (stats.avg !== null) {
      const avgY = yFor(stats.avg);
      parts.push(
        `<line x1="${padL}" y1="${avgY.toFixed(1)}" x2="${W - padR}" y2="${avgY.toFixed(1)}" stroke="var(--primary-text-color)" stroke-opacity="0.52" stroke-width="1.4" stroke-dasharray="5,4" />`
      );
    }

    // 7. Lysande "Nu"-markör
    if (localNowInVisible >= 0 && localNowInVisible < visibleSeries.length) {
      const nowX = isAreaMode
        ? padL + (localNowInVisible / Math.max(1, visibleSeries.length - 1)) * plotW
        : xFor(localNowInVisible) + barW / 2;
      const nowY = yFor(visibleSeries[localNowInVisible].value);
      parts.push(
        `<line x1="${nowX.toFixed(1)}" y1="${padT}" x2="${nowX.toFixed(1)}" y2="${padT + plotH}" stroke="var(--primary-color, #03a9f4)" stroke-width="2" />`
      );
      parts.push(
        `<circle cx="${nowX.toFixed(1)}" cy="${nowY.toFixed(1)}" r="8" fill="var(--primary-color, #03a9f4)" fill-opacity="0.22" />`
      );
      parts.push(
        `<circle cx="${nowX.toFixed(1)}" cy="${nowY.toFixed(1)}" r="4.3" fill="var(--primary-color, #03a9f4)" />`
      );
    }

    // 8. Dynamiska X-axeletiketter anpassade efter zoom och periodlängd
    if (!isZoomed && !isMultiDayTimeline && visibleSeries.length >= 90) {
      for (let h = 0; h <= 24; h += 3) {
        const x = padL + (h / 24) * plotW;
        parts.push(
          `<text x="${x.toFixed(1)}" y="${H - 7}" text-anchor="middle" fill="var(--secondary-text-color, #6b7280)" font-size="12">${String(h).padStart(2, "0")}:00</text>`
        );
      }
    } else {
      const tickCount = 6;
      for (let t = 0; t <= tickCount; t++) {
        const idx = Math.min(
          visibleSeries.length - 1,
          Math.round((t / tickCount) * (visibleSeries.length - 1))
        );
        const pt = visibleSeries[idx];
        const x = padL + (t / tickCount) * plotW;
        const showDateOnAxis = isMultiDayTimeline && visibleSeries.length > 96;
        const lbl = showDateOnAxis
          ? (pt.dayTag ? pt.dayTag.slice(5) : formatHhMm(pt.time_start))
          : formatStamp(pt.time_start, isMultiDayTimeline);
        const anchor = t === 0 ? "start" : t === tickCount ? "end" : "middle";
        parts.push(
          `<text x="${x.toFixed(1)}" y="${H - 7}" text-anchor="${anchor}" fill="var(--secondary-text-color, #6b7280)" font-size="12">${escapeHtml(lbl)}</text>`
        );
      }
    }

    // 9. Brush-markeringsruta (visas medan man drar för att zooma)
    parts.push(`
      <rect id="ekBrushRect" x="0" y="${padT}" width="0" height="${plotH}" rx="4"
        fill="var(--primary-color, #03a9f4)" fill-opacity="0.2"
        stroke="var(--primary-color, #03a9f4)" stroke-width="1.5"
        style="display:none; pointer-events:none;" />
    `);

    // 10. Hover-markör
    parts.push(`
      <g id="ekHoverLayer" style="display:none; pointer-events:none;">
        <line id="ekHoverLine" x1="0" y1="${padT}" x2="0" y2="${padT + plotH}" stroke="var(--primary-text-color)" stroke-opacity="0.48" stroke-width="1.3" />
        <circle id="ekHoverDotMain" cx="0" cy="0" r="4.5" fill="var(--primary-text-color)" />
        <circle id="ekHoverDotPrev" cx="0" cy="0" r="3.8" fill="var(--secondary-text-color, #8a94a6)" style="display:none;" />
      </g>
    `);

    // 11. Interaktionsyta för hover, drag-zoom och dubbelklick
    parts.push(
      `<rect id="ekHitRect" x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="transparent" style="cursor:crosshair;" />`
    );

    this._activePlotMeta = {
      W,
      padL,
      plotW,
      totalSlots,
      barW,
      isAreaMode,
      isMultiDayTimeline,
      yMin,
      yMax,
      padT,
      plotH,
      zStart,
      zEnd,
      fullLength: fullSeries.length,
      visibleSeries,
      visiblePrev: drawPrev ? visiblePrev : [],
      avg: stats.avg,
    };

    const mainSvgHtml = `<svg class="ek-svg" id="ekQuarterSvg" viewBox="0 0 ${W} ${H}">${parts.join("")}</svg>`;

    if (!showMinimap) {
      return mainSvgHtml;
    }

    // Bygg Minimap-tidslinje under huvudgrafen
    const miniH = 42;
    const mPadT = 5;
    const mPadB = 5;
    const mPlotH = miniH - mPadT - mPadB;
    const fullVals = fullSeries.map((p) => p.value);
    const fMin = Math.min(0, ...fullVals);
    const fMax = Math.max(...fullVals);
    const fSpan = Math.max(fMax - fMin, 0.01);
    const myFor = (v) => mPadT + mPlotH - ((v - fMin) / fSpan) * mPlotH;

    // Sampla max ~240 punkter i minimapen för blixtsnabb SVG-rendering även vid 31 dygn
    const step = Math.max(1, Math.floor(fullSeries.length / 240));
    const mPts = [];
    for (let i = 0; i < fullSeries.length; i += step) {
      const mx = padL + (i / Math.max(1, fullSeries.length - 1)) * plotW;
      const my = myFor(fullSeries[i].value);
      mPts.push(`${mx.toFixed(1)},${my.toFixed(1)}`);
    }
    const selX = padL + (zStart / Math.max(1, fullSeries.length)) * plotW;
    const selW = Math.max(
      8,
      ((zEnd - zStart + 1) / Math.max(1, fullSeries.length)) * plotW
    );

    const minimapHtml = `
      <svg class="ek-minimap" id="ekMinimapSvg" viewBox="0 0 ${W} ${miniH}" title="Klicka i översiktsraden för att flytta zoomfönstret">
        <path d="M${mPts.join(" L")}" fill="none" stroke="var(--secondary-text-color, #8a94a6)" stroke-width="1.3" stroke-opacity="0.7" />
        <rect x="${padL}" y="2" width="${Math.max(0, selX - padL).toFixed(1)}" height="${miniH - 4}" fill="var(--card-background-color, #000)" fill-opacity="0.45" />
        <rect x="${(selX + selW).toFixed(1)}" y="2" width="${Math.max(0, padL + plotW - (selX + selW)).toFixed(1)}" height="${miniH - 4}" fill="var(--card-background-color, #000)" fill-opacity="0.45" />
        <rect x="${selX.toFixed(1)}" y="2" width="${selW.toFixed(1)}" height="${miniH - 4}" rx="4"
          fill="var(--primary-color, #03a9f4)" fill-opacity="0.16"
          stroke="var(--primary-color, #03a9f4)" stroke-width="1.5" />
      </svg>
    `;

    return `${mainSvgHtml}${minimapHtml}`;
  }

  /**
   * Bygger SVG-översikten för 7 dagars historik (min–medel–max per dygn, klickbar).
   */
  _build7DaySvg() {
    this._activePlotMeta = null;
    const days = this._summaryPayload?.days_summary || [];
    if (!days.length) {
      return `<div class="ek-empty">Ingen 7-dagarshistorik tillgänglig.</div>`;
    }

    const converted = days.map((d) => ({
      date: d.date,
      count: d.count,
      min: d.count > 0 ? this._convertPrice(d.min_sek) : null,
      avg: d.count > 0 ? this._convertPrice(d.avg_sek) : null,
      max: d.count > 0 ? this._convertPrice(d.max_sek) : null,
    }));

    const valid = converted.filter((d) => d.count > 0 && d.max !== null && d.min !== null);
    if (!valid.length) {
      return `<div class="ek-empty">Inga priser hittades för de valda 7 dygnen.</div>`;
    }

    const W = 720;
    const H = 240;
    const padL = 46;
    const padR = 16;
    const padT = 18;
    const padB = 34;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const rawMin = Math.min(0, ...valid.map((d) => d.min));
    const rawMax = Math.max(...valid.map((d) => d.max));
    const span = Math.max(rawMax - rawMin, this._state.unit === "ore" ? 10 : 0.1);
    const yMax = rawMax + span * 0.12;
    const yMin = rawMin < 0 ? rawMin - span * 0.08 : 0;
    const yFor = (v) => padT + plotH - ((v - yMin) / (yMax - yMin)) * plotH;

    const parts = [];
    for (let s = 0; s <= 4; s++) {
      const val = yMin + ((yMax - yMin) / 4) * s;
      const y = yFor(val);
      parts.push(
        `<line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--divider-color, rgba(127,127,127,0.25))" stroke-width="1" />`
      );
      const axisText =
        this._state.unit === "ore" ? String(Math.round(val)) : val.toFixed(2).replace(".", ",");
      parts.push(
        `<text x="${padL - 7}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="var(--secondary-text-color, #6b7280)" font-size="12">${axisText}</text>`
      );
    }

    const colW = plotW / converted.length;
    converted.forEach((d, idx) => {
      const cx = padL + (idx + 0.5) * colW;
      const shortDate = d.date.slice(5);
      parts.push(`<g class="ek-day-bar-hit" data-jump-date="${escapeHtml(d.date)}">`);
      parts.push(
        `<rect class="ek-7d-bg" x="${(padL + idx * colW + 4).toFixed(1)}" y="${padT}" width="${(colW - 8).toFixed(1)}" height="${plotH}" rx="9" fill="var(--primary-color, #03a9f4)" fill-opacity="0.04" />`
      );
      if (d.count > 0 && d.min !== null && d.max !== null && d.avg !== null) {
        const yTop = yFor(d.max);
        const yBot = yFor(d.min);
        const yAvg = yFor(d.avg);
        const barH = Math.max(6, yBot - yTop);
        parts.push(
          `<rect x="${(cx - 12).toFixed(1)}" y="${yTop.toFixed(1)}" width="24" height="${barH.toFixed(1)}" rx="6" fill="var(--primary-color, #03a9f4)" fill-opacity="0.35" />`
        );
        parts.push(
          `<circle cx="${cx.toFixed(1)}" cy="${yAvg.toFixed(1)}" r="5" fill="var(--primary-text-color)" />`
        );
        parts.push(
          `<text x="${cx.toFixed(1)}" y="${Math.max(padT + 10, yTop - 5).toFixed(1)}" text-anchor="middle" fill="var(--secondary-text-color, #6b7280)" font-size="12">${this._formatValue(d.avg, true)}</text>`
        );
      }
      parts.push(
        `<text x="${cx.toFixed(1)}" y="${H - 10}" text-anchor="middle" fill="var(--primary-text-color)" font-size="12" font-weight="600">${escapeHtml(shortDate)}</text>`
      );
      parts.push(`</g>`);
    });

    return `<svg class="ek-svg" viewBox="0 0 ${W} ${H}">${parts.join("")}</svg>`;
  }

  /**
   * Omvandlar pekarens X-koordinat på skärmen till lokalt index i visibleSeries.
   */
  _localIndexAtClientX(clientX, svgEl) {
    const meta = this._activePlotMeta;
    if (!meta || !svgEl) return -1;
    const rect = svgEl.getBoundingClientRect();
    if (!rect.width) return -1;
    const svgX = ((clientX - rect.left) / rect.width) * meta.W;
    const rawRatio = (svgX - meta.padL) / meta.plotW;
    const clampedRatio = Math.max(0, Math.min(0.999999, rawRatio));
    const idx = meta.isAreaMode
      ? Math.round(clampedRatio * Math.max(0, meta.visibleSeries.length - 1))
      : Math.floor(clampedRatio * meta.totalSlots);
    return clampInt(idx, 0, meta.visibleSeries.length - 1);
  }

  /**
   * Uppdaterar hover-markör eller pågående brush-markering i realtid.
   */
  _handlePointerMoveOnChart(clientX, svgEl) {
    const meta = this._activePlotMeta;
    if (!meta || !svgEl || !this.shadowRoot) return;

    const hoverLayer = this.shadowRoot.getElementById("ekHoverLayer");
    const brushRect = this.shadowRoot.getElementById("ekBrushRect");
    const readout = this.shadowRoot.getElementById("ekReadout");
    if (!readout) return;

    // Om användaren håller nere musknappen och drar för att markera & zooma
    if (this._dragState && this._dragState.active) {
      const rect = svgEl.getBoundingClientRect();
      if (!rect.width) return;
      const curSvgX = Math.max(
        meta.padL,
        Math.min(meta.padL + meta.plotW, ((clientX - rect.left) / rect.width) * meta.W)
      );
      const deltaPx = Math.abs(clientX - this._dragState.startClientX);
      if (deltaPx >= 6) {
        this._dragState.moved = true;
      }

      if (this._dragState.moved && brushRect) {
        if (hoverLayer) hoverLayer.style.display = "none";
        const x1 = Math.min(this._dragState.startSvgX, curSvgX);
        const x2 = Math.max(this._dragState.startSvgX, curSvgX);
        brushRect.style.display = "";
        brushRect.setAttribute("x", x1.toFixed(1));
        brushRect.setAttribute("width", Math.max(2, x2 - x1).toFixed(1));

        const curIdx = this._localIndexAtClientX(clientX, svgEl);
        const aIdx = Math.min(this._dragState.startLocalIdx, curIdx);
        const bIdx = Math.max(this._dragState.startLocalIdx, curIdx);
        const slice = meta.visibleSeries.slice(aIdx, bIdx + 1);
        const sliceAvg =
          slice.length > 0
            ? slice.reduce((acc, p) => acc + p.value, 0) / slice.length
            : null;
        const tFrom = formatStamp(slice[0]?.time_start, meta.isMultiDayTimeline);
        const lastPt = slice[slice.length - 1];
        const tTo = lastPt?.time_end
          ? formatStamp(lastPt.time_end, meta.isMultiDayTimeline)
          : formatStamp(lastPt?.time_start, meta.isMultiDayTimeline);

        readout.innerHTML = `
          <span style="color:var(--primary-color,#03a9f4); font-weight:700;">
            🔎 Markerar: ${escapeHtml(tFrom)} – ${escapeHtml(tTo)} (${slice.length} kvartar) · Snitt: ${this._formatValue(sliceAvg)} ${escapeHtml(this._unitLabel(false))} — släpp för att zooma
          </span>
        `;
        return;
      }
    }

    // Vanlig hover-avläsning
    const idx = this._localIndexAtClientX(clientX, svgEl);
    if (idx < 0 || idx >= meta.visibleSeries.length) return;
    const pt = meta.visibleSeries[idx];

    const xCenter = meta.isAreaMode
      ? meta.padL + (idx / Math.max(1, meta.visibleSeries.length - 1)) * meta.plotW
      : meta.padL + (idx / Math.max(1, meta.totalSlots)) * meta.plotW + meta.barW / 2;
    const yFor = (v) =>
      meta.padT + meta.plotH - ((v - meta.yMin) / (meta.yMax - meta.yMin)) * meta.plotH;

    const hoverLine = this.shadowRoot.getElementById("ekHoverLine");
    const hoverDotMain = this.shadowRoot.getElementById("ekHoverDotMain");
    const hoverDotPrev = this.shadowRoot.getElementById("ekHoverDotPrev");

    if (!hoverLayer || !hoverLine || !hoverDotMain) return;

    hoverLayer.style.display = "";
    hoverLine.setAttribute("x1", xCenter.toFixed(1));
    hoverLine.setAttribute("x2", xCenter.toFixed(1));
    hoverDotMain.setAttribute("cx", xCenter.toFixed(1));
    hoverDotMain.setAttribute("cy", yFor(pt.value).toFixed(1));

    let prevComparisonHtml = "";
    if (meta.visiblePrev && idx < meta.visiblePrev.length && hoverDotPrev) {
      const prevPt = meta.visiblePrev[idx];
      hoverDotPrev.style.display = "";
      hoverDotPrev.setAttribute("cx", xCenter.toFixed(1));
      hoverDotPrev.setAttribute("cy", yFor(prevPt.value).toFixed(1));
      const diff = pt.value - prevPt.value;
      prevComparisonHtml = `Föreg. dygn: ${this._formatValue(prevPt.value)} (${diff >= 0 ? "+" : ""}${this._formatValue(diff, true)}) · `;
    } else if (hoverDotPrev) {
      hoverDotPrev.style.display = "none";
    }

    const startT = formatStamp(pt.time_start, meta.isMultiDayTimeline);
    const endT = pt.time_end ? formatHhMm(pt.time_end) : "";

    readout.innerHTML = `
      <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;">
        <span style="color:var(--primary-text-color); font-weight:700;">
          🕒 ${escapeHtml(startT)}${endT ? `–${endT}` : ""} · ${this._formatValue(pt.value)} ${escapeHtml(this._unitLabel(false))}
        </span>
        <span>
          ${prevComparisonHtml}Snitt: ${this._formatValue(meta.avg)} ${escapeHtml(this._unitLabel(true))}
        </span>
      </div>
    `;
  }

  /**
   * Kopplar händelselyssnare för knappar, periodval, drag-zoom, minimap och dubbelklick.
   */
  _bindEvents(todayIso, tomorrowIso, fullSeriesLength) {
    const root = this.shadowRoot;
    if (!root) return;

    root.querySelectorAll("[data-action]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const action = btn.getAttribute("data-action");
        if (action === "toggle-unit") {
          this._state.unit = this._state.unit === "ore" ? "sek" : "ore";
          this._render();
        } else if (action === "toggle-vat") {
          this._state.includeVat = !this._state.includeVat;
          this._render();
        } else if (action === "toggle-surcharge") {
          this._state.includeSurcharge = !this._state.includeSurcharge;
          this._render();
        } else if (action === "toggle-yesterday") {
          this._state.showYesterday = !this._state.showYesterday;
          this._render();
        } else if (action === "prev-day") {
          const base = this._effectiveTargetDate();
          this._state.selectedDate = shiftIsoDate(base, -1);
          if (this._state.viewMode === "tomorrow" || this._state.viewMode === "48h") {
            this._state.viewMode = "day";
          }
          this._triggerDataFetchIfNeeded(true);
        } else if (action === "next-day") {
          const base = this._effectiveTargetDate();
          const candidate = shiftIsoDate(base, 1);
          if (candidate <= tomorrowIso) {
            this._state.selectedDate = candidate;
            if (this._state.viewMode === "tomorrow" || this._state.viewMode === "48h") {
              this._state.viewMode = "day";
            }
            this._triggerDataFetchIfNeeded(true);
          }
        } else if (action === "view-today") {
          this._state.viewMode = "day";
          this._state.selectedDate = todayIso;
          this._resetZoom(false);
          this._triggerDataFetchIfNeeded();
          this._render();
        } else if (action === "view-tomorrow") {
          this._state.viewMode = "tomorrow";
          this._state.selectedDate = tomorrowIso;
          this._resetZoom(false);
          this._triggerDataFetchIfNeeded();
        } else if (action === "view-48h") {
          this._state.viewMode = "48h";
          this._state.selectedDate = todayIso;
          this._resetZoom(false);
          this._triggerDataFetchIfNeeded();
          this._render();
        } else if (action === "view-7d") {
          this._state.viewMode = "7d";
          this._resetZoom(false);
          this._triggerDataFetchIfNeeded();
          this._render();
        } else if (action === "view-period") {
          this._state.viewMode = "period";
          this._resetZoom(false);
          this._triggerDataFetchIfNeeded();
          this._render();
        }
      });
    });

    // Enkelt datumval
    const dateInput = root.getElementById("ekDateInput");
    if (dateInput) {
      dateInput.addEventListener("change", (ev) => {
        const val = ev.target?.value;
        if (val) {
          this._state.selectedDate = val;
          if (this._state.viewMode !== "7d") {
            this._state.viewMode = "day";
          }
          this._triggerDataFetchIfNeeded(true);
        }
      });
    }

    // Period-intervall (Från / Till + Snabbknappar 3d, 7d, 14d, 30d)
    const rangeStartEl = root.getElementById("ekRangeStart");
    const rangeEndEl = root.getElementById("ekRangeEnd");
    if (rangeStartEl) {
      rangeStartEl.addEventListener("change", (ev) => {
        if (ev.target?.value) {
          this._state.rangeStart = ev.target.value;
          this._state.periodPreset = 0;
          this._triggerDataFetchIfNeeded(true);
        }
      });
    }
    if (rangeEndEl) {
      rangeEndEl.addEventListener("change", (ev) => {
        if (ev.target?.value) {
          this._state.rangeEnd = ev.target.value;
          this._state.periodPreset = 0;
          this._triggerDataFetchIfNeeded(true);
        }
      });
    }
    root.querySelectorAll("[data-period-days]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const days = Number(btn.getAttribute("data-period-days"));
        if (days > 0) {
          this._state.periodPreset = days;
          this._state.rangeEnd = todayIso;
          this._state.rangeStart = shiftIsoDate(todayIso, -(days - 1));
          this._triggerDataFetchIfNeeded(true);
        }
      });
    });

    // Zoom-knappar (+, -, panorera, återställ)
    root.querySelectorAll("[data-zoom-act]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const act = btn.getAttribute("data-zoom-act");
        if (act === "in") {
          this._zoomByFactor(0.5, fullSeriesLength);
        } else if (act === "out") {
          this._zoomByFactor(2.0, fullSeriesLength);
        } else if (act === "pan-left") {
          this._panZoomWindow(-1, fullSeriesLength);
        } else if (act === "pan-right") {
          this._panZoomWindow(1, fullSeriesLength);
        } else if (act === "reset") {
          this._resetZoom(true);
        }
      });
    });

    // Billigaste fönster
    root.querySelectorAll("[data-window]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this._state.windowHours = Number(btn.getAttribute("data-window"));
        this._render();
      });
    });

    // Klick på stapel i 7d-vy
    root.querySelectorAll("[data-jump-date]").forEach((el) => {
      el.addEventListener("click", () => {
        const jumpDate = el.getAttribute("data-jump-date");
        if (jumpDate) {
          this._state.selectedDate = jumpDate;
          this._state.viewMode = "day";
          this._triggerDataFetchIfNeeded(true);
        }
      });
    });

    // Drag-to-Select (Brush Zoom), Hover & Dubbelklick i huvudgrafen
    const quarterSvg = root.getElementById("ekQuarterSvg");
    if (quarterSvg) {
      quarterSvg.addEventListener("pointerdown", (ev) => {
        const meta = this._activePlotMeta;
        if (!meta || ev.button !== 0) return;
        const rect = quarterSvg.getBoundingClientRect();
        if (!rect.width) return;
        const startSvgX = Math.max(
          meta.padL,
          Math.min(meta.padL + meta.plotW, ((ev.clientX - rect.left) / rect.width) * meta.W)
        );
        const startLocalIdx = this._localIndexAtClientX(ev.clientX, quarterSvg);
        if (startLocalIdx < 0) return;

        this._dragState = {
          active: true,
          moved: false,
          startClientX: ev.clientX,
          startSvgX,
          startLocalIdx,
        };
        if (quarterSvg.setPointerCapture) {
          try {
            quarterSvg.setPointerCapture(ev.pointerId);
          } catch (_) {
            // Ignorera om syntetiskt pointerevent saknar aktiv pointerId
          }
        }
      });

      quarterSvg.addEventListener("pointermove", (ev) => {
        this._handlePointerMoveOnChart(ev.clientX, quarterSvg);
      });

      const finishDrag = (ev) => {
        if (!this._dragState || !this._dragState.active) return;
        const drag = this._dragState;
        this._dragState = null;

        const brushRect = root.getElementById("ekBrushRect");
        if (brushRect) brushRect.style.display = "none";

        const meta = this._activePlotMeta;
        if (!drag.moved || !meta) return;

        const endLocalIdx = this._localIndexAtClientX(ev.clientX, quarterSvg);
        const localA = Math.min(drag.startLocalIdx, endLocalIdx);
        const localB = Math.max(drag.startLocalIdx, endLocalIdx);

        if (localB - localA + 1 >= 4) {
          this._state.zoomStart = meta.zStart + localA;
          this._state.zoomEnd = meta.zStart + localB;
          this._render();
        }
      };

      quarterSvg.addEventListener("pointerup", finishDrag);
      quarterSvg.addEventListener("pointercancel", () => {
        this._dragState = null;
        const brushRect = root.getElementById("ekBrushRect");
        if (brushRect) brushRect.style.display = "none";
      });

      quarterSvg.addEventListener("pointerleave", () => {
        if (this._dragState?.active) return;
        const hoverLayer = root.getElementById("ekHoverLayer");
        const readout = root.getElementById("ekReadout");
        const meta = this._activePlotMeta;
        if (hoverLayer) hoverLayer.style.display = "none";
        if (readout && meta) {
          readout.innerHTML = this._defaultReadoutHtml(meta.isAreaMode, meta.isMultiDayTimeline);
        }
      });

      quarterSvg.addEventListener("dblclick", () => {
        if (this._state.zoomStart !== null) {
          this._resetZoom(true);
        }
      });
    }

    // Klick i Minimap för direkt panorering av zoomfönstret
    const minimapSvg = root.getElementById("ekMinimapSvg");
    if (minimapSvg) {
      minimapSvg.addEventListener("click", (ev) => {
        const meta = this._activePlotMeta;
        if (!meta || meta.fullLength <= MIN_ZOOM_POINTS) return;
        const rect = minimapSvg.getBoundingClientRect();
        if (!rect.width) return;
        const svgX = ((ev.clientX - rect.left) / rect.width) * meta.W;
        const ratio = Math.max(0, Math.min(1, (svgX - meta.padL) / meta.plotW));
        const clickedGlobalIdx = Math.round(ratio * (meta.fullLength - 1));

        const curSpan =
          this._state.zoomStart !== null && this._state.zoomEnd !== null
            ? this._state.zoomEnd - this._state.zoomStart + 1
            : Math.min(96, Math.max(MIN_ZOOM_POINTS, Math.round(meta.fullLength * 0.25)));

        const nextStart = clampInt(
          clickedGlobalIdx - Math.round(curSpan / 2),
          0,
          meta.fullLength - curSpan
        );
        this._state.zoomStart = nextStart;
        this._state.zoomEnd = nextStart + curSpan - 1;
        this._render();
      });
    }
  }
}

/**
 * Visuell Lovelace-kortredigerare för Elpris Kvart.
 */
class ElprisKvartCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = { ...DEFAULT_CONFIG };
    this._hass = null;
    this._areas = [];
    this._loadedAreas = false;
  }

  setConfig(config) {
    this._config = { ...DEFAULT_CONFIG, ...config };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (hass && !this._loadedAreas) {
      this._loadedAreas = true;
      hass
        .callWS({ type: WS_CONFIG_INFO })
        .then((res) => {
          if (Array.isArray(res?.areas)) {
            this._areas = res.areas;
            this._render();
          }
        })
        .catch(() => {});
    }
  }

  _updateConfigValue(key, value) {
    const updated = {
      ...this._config,
      [key]: value,
    };
    this._config = updated;
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config: updated },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    if (!this.shadowRoot) return;
    const c = this._config;

    const areaOptions = [
      `<option value="" ${!c.price_area ? "selected" : ""}>Automatiskt (första konfigurerade)</option>`,
    ];
    const knownCodes = new Set(this._areas.map((a) => a.price_area));
    for (const a of this._areas) {
      areaOptions.push(
        `<option value="${escapeHtml(a.price_area)}" ${c.price_area === a.price_area ? "selected" : ""}>${escapeHtml(a.price_area)} – ${escapeHtml(a.title)}</option>`
      );
    }
    for (const fallbackArea of ["SE1", "SE2", "SE3", "SE4"]) {
      if (!knownCodes.has(fallbackArea)) {
        areaOptions.push(
          `<option value="${fallbackArea}" ${c.price_area === fallbackArea ? "selected" : ""}>${fallbackArea}</option>`
        );
      }
    }

    const visibilityRows = [
      ["show_header_live", "Visa aktuellt pris & nästa kvarts trend i toppen"],
      ["show_history_controls", "Visa datumväljare och historikpilar (◀ / ▶)"],
      ["show_view_selector", "Visa vyväljare (Idag / Imorgon / 48h / 7 dagar / Period)"],
      ["show_zoom_controls", "Visa zoom-verktyg (🔍＋ / 🔍－) och minimap-tidslinje"],
      ["show_unit_toggle", "Visa enhetsknapp (öre/kWh ↔ SEK/kWh)"],
      ["show_vat_toggle", "Visa momsknapp (Inkl. / Exkl. moms)"],
      ["show_surcharge_toggle", "Visa knapp för elpåslag (+ Påslag)"],
      ["show_yesterday_toggle", "Visa knapp för gårdagens priser (grå kurva)"],
      ["show_stats_cards", "Visa statistikrutor (Lägsta, Medelpris, Högsta)"],
      ["show_cheapest_window", "Visa raden för Billigaste timfönster (Av / 2h–6h)"],
    ];

    this.shadowRoot.innerHTML = `
      <style>
        :host {
          display: block;
          color: var(--primary-text-color);
          font-size: 0.9rem;
        }
        .ed-wrap {
          display: flex;
          flex-direction: column;
          gap: 16px;
          padding: 4px 0;
        }
        .ed-section {
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.25));
          border-radius: 12px;
          padding: 12px 14px;
          display: flex;
          flex-direction: column;
          gap: 10px;
        }
        .ed-heading {
          margin: 0 0 2px 0;
          font-size: 0.92rem;
          font-weight: 700;
        }
        .ed-grid {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
          gap: 10px;
        }
        label.ed-field {
          display: flex;
          flex-direction: column;
          gap: 4px;
          font-size: 0.8rem;
          color: var(--secondary-text-color);
        }
        input[type="text"],
        select {
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, rgba(127, 127, 127, 0.35));
          background: var(--card-background-color, #fff);
          color: var(--primary-text-color);
          font-family: inherit;
          font-size: 0.88rem;
        }
        label.ed-check {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          padding: 4px 0;
          cursor: pointer;
          font-size: 0.85rem;
          color: var(--primary-text-color);
        }
        input[type="checkbox"] {
          width: 18px;
          height: 18px;
          accent-color: var(--primary-color, #03a9f4);
          cursor: pointer;
        }
      </style>

      <div class="ed-wrap">
        <div class="ed-section">
          <h3 class="ed-heading">Grundinställningar</h3>
          <div class="ed-grid">
            <label class="ed-field">
              <span>Kortrubrik (lämna tom för automatisk)</span>
              <input type="text" data-key="title" value="${escapeHtml(c.title)}" placeholder="Elpris Kvart · SE3" />
            </label>
            <label class="ed-field">
              <span>Elområde</span>
              <select data-key="price_area">${areaOptions.join("")}</select>
            </label>
          </div>
        </div>

        <div class="ed-section">
          <h3 class="ed-heading">Förvalda standardlägen (när kortet laddas)</h3>
          <div class="ed-grid">
            <label class="ed-field">
              <span>Förvald enhet</span>
              <select data-key="default_unit">
                <option value="ore" ${c.default_unit === "ore" ? "selected" : ""}>öre/kWh</option>
                <option value="sek" ${c.default_unit === "sek" ? "selected" : ""}>SEK/kWh</option>
              </select>
            </label>

            <label class="ed-field">
              <span>Förvald startvy</span>
              <select data-key="default_view_mode">
                <option value="day" ${c.default_view_mode === "day" ? "selected" : ""}>Idag (96 kvartar)</option>
                <option value="48h" ${c.default_view_mode === "48h" ? "selected" : ""}>48h (Idag + Imorgon)</option>
                <option value="7d" ${c.default_view_mode === "7d" ? "selected" : ""}>7 dagar (Stapelöversikt)</option>
                <option value="period" ${c.default_view_mode === "period" ? "selected" : ""}>Period (Valfritt intervall & zoom)</option>
              </select>
            </label>

            <label class="ed-field">
              <span>Förvald periodlängd (i Period-vy)</span>
              <select data-int-key="default_period_days">
                <option value="3" ${Number(c.default_period_days) === 3 ? "selected" : ""}>3 dygn (3d)</option>
                <option value="7" ${Number(c.default_period_days) === 7 ? "selected" : ""}>7 dygn (7d)</option>
                <option value="14" ${Number(c.default_period_days) === 14 ? "selected" : ""}>14 dygn (14d)</option>
                <option value="30" ${Number(c.default_period_days) === 30 ? "selected" : ""}>30 dygn (30d)</option>
              </select>
            </label>

            <label class="ed-field">
              <span>Förvalt billigaste timfönster</span>
              <select data-int-key="default_cheapest_window">
                <option value="0" ${Number(c.default_cheapest_window) === 0 ? "selected" : ""}>Av</option>
                <option value="2" ${Number(c.default_cheapest_window) === 2 ? "selected" : ""}>2 timmar (2h)</option>
                <option value="3" ${Number(c.default_cheapest_window) === 3 ? "selected" : ""}>3 timmar (3h)</option>
                <option value="4" ${Number(c.default_cheapest_window) === 4 ? "selected" : ""}>4 timmar (4h)</option>
                <option value="5" ${Number(c.default_cheapest_window) === 5 ? "selected" : ""}>5 timmar (5h)</option>
                <option value="6" ${Number(c.default_cheapest_window) === 6 ? "selected" : ""}>6 timmar (6h)</option>
              </select>
            </label>
          </div>

          <label class="ed-check">
            <span>Inkludera 25 % moms som standard</span>
            <input type="checkbox" data-bool-key="default_include_vat" ${c.default_include_vat ? "checked" : ""} />
          </label>
          <label class="ed-check">
            <span>Inkludera inställt elpåslag (+ Påslag) som standard</span>
            <input type="checkbox" data-bool-key="default_include_surcharge" ${c.default_include_surcharge ? "checked" : ""} />
          </label>
          <label class="ed-check">
            <span>Visa gårdagens elpriser (grå kurva) som standard</span>
            <input type="checkbox" data-bool-key="default_show_yesterday" ${c.default_show_yesterday ? "checked" : ""} />
          </label>
        </div>

        <div class="ed-section">
          <h3 class="ed-heading">Synliga knappar och funktioner (avmarkera för att dölja)</h3>
          ${visibilityRows
            .map(
              ([key, label]) => `
            <label class="ed-check">
              <span>${escapeHtml(label)}</span>
              <input type="checkbox" data-bool-key="${key}" ${c[key] !== false ? "checked" : ""} />
            </label>
          `
            )
            .join("")}
        </div>
      </div>
    `;

    this.shadowRoot.querySelectorAll("[data-key]").forEach((el) => {
      el.addEventListener("change", (ev) => {
        this._updateConfigValue(el.getAttribute("data-key"), ev.target.value);
      });
    });

    this.shadowRoot.querySelectorAll("[data-int-key]").forEach((el) => {
      el.addEventListener("change", (ev) => {
        this._updateConfigValue(el.getAttribute("data-int-key"), Number(ev.target.value));
      });
    });

    this.shadowRoot.querySelectorAll("[data-bool-key]").forEach((el) => {
      el.addEventListener("change", (ev) => {
        this._updateConfigValue(el.getAttribute("data-bool-key"), Boolean(ev.target.checked));
      });
    });
  }
}

if (!customElements.get(EDITOR_TAG)) {
  customElements.define(EDITOR_TAG, ElprisKvartCardEditor);
}
if (!customElements.get(CARD_TAG)) {
  customElements.define(CARD_TAG, ElprisKvartCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((card) => card.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Elpris Kvart – Prisgraf & Analys",
    description:
      "Toppmodern kvartsprisgraf med valfri tidsperiod, markera-och-zooma (brush + minimap), gårdagens kurva i grått, min/medel/max, moms, påslag och billigaste timfönster (2h–6h).",
    preview: true,
    documentationURL: "https://github.com/AlleHj/elpris-kvart",
  });
}
