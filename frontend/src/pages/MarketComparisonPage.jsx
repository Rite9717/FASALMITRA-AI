import React, { useEffect, useRef, useState } from "react";
import { ChartBarIcon, RefreshIcon } from "../components/Icons";
import MarketCard from "../components/MarketCard";
import PriceHistoryChart from "../components/PriceHistoryChart";
import WarningBanner from "../components/WarningBanner";
import { fetchMarketPrices, fetchMarkets, fetchTrends, postForecast, syncMarkets } from "../services/api";

function forecastBadgeInfo(status) {
  if (status === "accepted") return { cls: "badge badge-recent", label: "ML ACCEPTED" };
  if (status === "experimental") return { cls: "badge badge-delayed", label: "EXPERIMENTAL" };
  if (status === "baseline_only") return { cls: "badge badge-delayed", label: "BASELINE ONLY" };
  return { cls: "badge badge-stale", label: "FORECAST UNAVAILABLE" };
}

export default function MarketComparisonPage({
  farmerCase,
  savedUiState = null,
  onUiStateChange,
  onProceedNext,
  onClearForm,
  t,
}) {
  const defaultVariety =
    farmerCase?.variety === "Hybrid"
      ? "All"
      : farmerCase?.variety && farmerCase.variety !== "All"
        ? farmerCase.variety
        : "All";
  const [varietyFilter, setVarietyFilterState] = useState(
    savedUiState?.varietyFilter || defaultVariety
  );
  const [marketsState, setMarketsState] = useState({
    loading: true,
    error: null,
    data: null,
  });
  const [trendsState, setTrendsState] = useState({
    loading: false,
    data: null,
  });
  const [selectedMarketId, setSelectedMarketIdState] = useState(
    savedUiState?.selectedMarketId || null
  );

  const setVarietyFilter = (val) => {
    setVarietyFilterState(val);
    onUiStateChange?.({ varietyFilter: val });
  };

  const setSelectedMarketId = (updater) => {
    setSelectedMarketIdState((prev) => {
      const next = typeof updater === "function" ? updater(prev) : updater;
      onUiStateChange?.({ selectedMarketId: next });
      return next;
    });
  };
  const [pricesState, setPricesState] = useState({
    loading: false,
    error: null,
    data: null,
  });
  const [forecastState, setForecastState] = useState({
    loading: false,
    error: null,
    data: null,
  });
  const [syncingRates, setSyncingRates] = useState(false);
  const autoSyncedRef = useRef(false);

  const loadMarketsAndTrends = async () => {
    setMarketsState({ loading: true, error: null, data: null });
    setTrendsState({ loading: true, data: null });
    try {
      const [marketsRes, trendsRes] = await Promise.all([
        fetchMarkets({
          commodity: farmerCase?.commodity || "Tomato",
          district: farmerCase?.district || "Kolar",
          variety: varietyFilter,
        }),
        fetchTrends({
          commodity: farmerCase?.commodity || "Tomato",
          district: farmerCase?.district || "Kolar",
          variety: varietyFilter === "All" ? "Tomato" : varietyFilter,
          grade: farmerCase?.grade && farmerCase.grade !== "All" ? farmerCase.grade : undefined,
          includeAliases: true,
        }).catch(() => null),
      ]);

      setMarketsState({ loading: false, error: null, data: marketsRes });
      setTrendsState({ loading: false, data: trendsRes });

      if (marketsRes.markets && marketsRes.markets.length > 0) {
        setSelectedMarketId((prev) =>
          prev && marketsRes.markets.some((m) => m.market_id === prev)
            ? prev
            : marketsRes.markets[0].market_id
        );
      } else {
        setSelectedMarketId(null);
      }

      const hasStale = (marketsRes.markets || []).some((m) => m.freshness?.is_stale);
      if (hasStale && !autoSyncedRef.current) {
        autoSyncedRef.current = true;
        setSyncingRates(true);
        syncMarkets({ force: false })
          .then((syncRes) => {
            if (syncRes?.added_rows > 0) {
              loadMarketsAndTrends();
            }
          })
          .catch(() => {})
          .finally(() => setSyncingRates(false));
      }
    } catch (err) {
      setMarketsState({
        loading: false,
        error: err.message || "Backend request failed",
        data: null,
      });
      setTrendsState({ loading: false, data: null });
    }
  };

  const handleRefreshAndSync = async () => {
    setSyncingRates(true);
    try {
      await syncMarkets({ force: true });
    } catch {
      // Fall back to reloading cached local market data if offline.
    } finally {
      setSyncingRates(false);
    }
    await loadMarketsAndTrends();
  };

  useEffect(() => {
    loadMarketsAndTrends();
  }, [farmerCase?.commodity, farmerCase?.district, farmerCase?.grade, varietyFilter]);

  useEffect(() => {
    if (!selectedMarketId) {
      setPricesState({ loading: false, error: null, data: null });
      setForecastState({ loading: false, error: null, data: null });
      return;
    }

    let cancelled = false;
    setPricesState({ loading: true, error: null, data: null });
    setForecastState({ loading: true, error: null, data: null });

    fetchMarketPrices({
      marketId: selectedMarketId,
      commodity: farmerCase?.commodity || "Tomato",
      district: farmerCase?.district || "Kolar",
      variety: varietyFilter,
      limit: 45,
    })
      .then((res) => {
        if (!cancelled) {
          setPricesState({ loading: false, error: null, data: res });
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setPricesState({
            loading: false,
            error: err.message || "Could not load historical prices",
            data: null,
          });
        }
      });

    postForecast({
      marketId: selectedMarketId,
      commodity: farmerCase?.commodity || "Tomato",
      district: farmerCase?.district || "Kolar",
      variety: varietyFilter,
      grade: farmerCase?.grade,
    })
      .then((res) => {
        if (!cancelled) {
          setForecastState({ loading: false, error: null, data: res });
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setForecastState({
            loading: false,
            error: err.message || "Forecast unavailable",
            data: null,
          });
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedMarketId, farmerCase?.commodity, farmerCase?.district, farmerCase?.grade, varietyFilter]);

  const marketsData = marketsState.data;
  const markets = marketsData?.markets || [];
  const activeMarkets = markets.filter(
    (m) => m.freshness?.age_days === null || m.freshness?.age_days === undefined || m.freshness.age_days <= 30
  );
  const inactiveMarkets = markets.filter(
    (m) => typeof m.freshness?.age_days === "number" && m.freshness.age_days > 30
  );
  const visibleGridMarkets = activeMarkets.length > 0 ? activeMarkets : markets;
  const activeStaleCount = visibleGridMarkets.filter((m) => m.freshness?.is_stale).length;

  const selectedMarketTrend = (trendsState.data?.trends || []).find(
    (tr) =>
      tr.canonical_market_id === selectedMarketId ||
      tr.source_market_ids?.includes(selectedMarketId)
  );

  return (
    <div>
      <div className="card">
        <div className="page-media-banner">
          <img
            src="/images/apmc-mandi.jpg"
            alt="Kolar APMC tomato auction market"
            className="page-media-thumb"
          />
          <div className="row-between" style={{ flex: 1 }}>
            <div>
              <h2 className="inline-icon-heading" style={{ margin: 0 }}>
                <ChartBarIcon size={18} />
                <span>{t.markets.heading}</span>
              </h2>
              <p className="field-help">
                {farmerCase?.district || "Kolar"}, {farmerCase?.commodity || "Tomato"}
                {farmerCase?.quantity_kg
                  ? ` • ${Number(farmerCase.quantity_kg).toLocaleString()} kg`
                  : " • Quantity not entered yet"}
              </p>
            </div>
            <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
              <select
                aria-label="Filter variety"
                className="select"
                style={{ width: "auto", minHeight: "42px" }}
                value={varietyFilter}
                onChange={(e) => setVarietyFilter(e.target.value)}
              >
                <option value="Tomato">Variety: Tomato</option>
                <option value="Hybrid">Variety: Hybrid</option>
                <option value="All">All varieties</option>
              </select>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={syncingRates}
                onClick={handleRefreshAndSync}
              >
                <RefreshIcon size={15} />
                <span>{syncingRates ? "Syncing..." : t.markets.refreshBtn}</span>
              </button>
              {onClearForm && (
                <button type="button" className="btn btn-ghost" onClick={onClearForm}>
                  {t.intake.clearFormBtn}
                </button>
              )}
            </div>
          </div>
        </div>

        <details style={{ marginTop: "10px" }}>
          <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "0.9rem" }}>
            What is “Modal Price”? &amp; Why are some markets marked stale or missing?
          </summary>
          <div className="field-help" style={{ marginTop: "6px" }}>
            <p style={{ margin: "4px 0" }}>
              <strong>Modal Price:</strong> The most common rate at which tomatoes actually traded
              in that mandi on the report date—more reliable than just looking at the highest quote.
            </p>
            <p style={{ margin: "4px 0" }}>
              <strong>Why some markets are stale or grouped:</strong> Legacy AGMARKNET names (like{" "}
              <em>Kolar</em> or <em>Mulabagilu</em>) transitioned to <em>APMC</em> names in late
              2025, and some mandis (like Malur APMC or Chintamani APMC) have fewer recent reports.
              Delayed series always display their <em>latest report date</em> rather than “live”.
            </p>
            {farmerCase?.variety === "Hybrid" && varietyFilter === "All" && (
              <p className="field-help" style={{ marginTop: "6px", color: "var(--primary-dark)" }}>
                Showing all tomato varieties (AGMARKNET reports recent Kolar prices mostly under general Tomato rather than separate Hybrid rows).
              </p>
            )}
          </div>
        </details>
      </div>

      {marketsState.loading && (
        <div className="card" aria-busy="true">
          <strong>{t.markets.loading}</strong>
        </div>
      )}

      {marketsState.error && (
        <WarningBanner
          variant="danger"
          title={t.markets.apiErrorTitle}
          messages={[
            marketsState.error,
            "Verify FastAPI backend is running on port 8000 (uvicorn backend.app.main:app --reload).",
          ]}
        >
          <button
            type="button"
            className="btn btn-secondary"
            style={{ marginTop: "8px" }}
            onClick={loadMarketsAndTrends}
          >
            Retry
          </button>
        </WarningBanner>
      )}

      {!marketsState.loading && !marketsState.error && marketsData && (
        <>
          {marketsData.warnings?.length > 0 && (
            <WarningBanner variant="warn" title="Market Data Warnings" messages={marketsData.warnings} />
          )}

          {activeStaleCount > 0 && (
            <WarningBanner
              variant="warn"
              title={`${activeStaleCount} of ${visibleGridMarkets.length} active markets have delayed/stale reports`}
              messages={[
                "AGMARKNET mandis only publish on active auction days (weekend or holiday dates are skipped by data.gov.in until the next reporting day).",
              ]}
            />
          )}

          {markets.length === 0 ? (
            <div className="card">
              <h3>{t.markets.noDataTitle}</h3>
              <p>{t.markets.noDataBody}</p>
              {marketsData.available_varieties?.length > 0 && (
                <p className="field-help">
                  Available varieties: {marketsData.available_varieties.join(", ")}
                </p>
              )}
            </div>
          ) : (
            <>
              <div className="row-between" style={{ marginBottom: "8px" }}>
                <p className="field-help" style={{ margin: 0 }}>
                  {t.markets.selectMarketPrompt}
                </p>
                {inactiveMarkets.length > 0 && (
                  <span className="muted" style={{ fontSize: "0.8rem" }}>
                    Showing {visibleGridMarkets.length} active mandis ({inactiveMarkets.length} stopped/legacy mandis tucked below)
                  </span>
                )}
              </div>
              <div className="market-grid">
                {visibleGridMarkets.map((market) => (
                  <MarketCard
                    key={market.market_id}
                    market={market}
                    selected={market.market_id === selectedMarketId}
                    onSelect={setSelectedMarketId}
                    t={t}
                    farmerVariety={varietyFilter}
                    farmerGrade={farmerCase?.grade}
                  />
                ))}
              </div>

              {inactiveMarkets.length > 0 && (
                <details className="card" style={{ padding: "12px 16px" }}>
                  <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: "0.88rem" }}>
                    Historical / inactive mandis ({inactiveMarkets.length} mandis last reported 30–500+ days ago)
                  </summary>
                  <p className="field-help" style={{ marginBottom: "10px" }}>
                    These markets either switched names to APMC spellings in late 2025 or stopped submitting Tomato quotes to AGMARKNET.
                  </p>
                  <div className="market-grid" style={{ marginBottom: 0 }}>
                    {inactiveMarkets.map((market) => (
                      <MarketCard
                        key={market.market_id}
                        market={market}
                        selected={market.market_id === selectedMarketId}
                        onSelect={setSelectedMarketId}
                        t={t}
                        farmerVariety={varietyFilter}
                        farmerGrade={farmerCase?.grade}
                      />
                    ))}
                  </div>
                </details>
              )}

              {selectedMarketTrend && (
                <div className="card">
                  <div className="row-between">
                    <h3 style={{ margin: 0 }}>
                      Market Details &amp; Recent Observations: {selectedMarketTrend.display_name}
                    </h3>
                    <span className="price-sub">
                      {selectedMarketTrend.variety} / {selectedMarketTrend.grade} • Adjacent-day
                      share: {selectedMarketTrend.adjacent_day_share_pct}%
                    </span>
                  </div>
                  <div className="table-wrap" style={{ marginTop: "8px" }}>
                    <table>
                      <thead>
                        <tr>
                          <th>Window</th>
                          <th>Median (₹/kg)</th>
                          <th>Min–Max (₹/kg)</th>
                          <th>Latest vs Median</th>
                          <th>Date Span</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selectedMarketTrend.windows.map((w) => (
                          <tr key={w.window_observations}>
                            <td>{w.window_label}</td>
                            <td>
                              <strong>₹{w.median_rs_per_kg.toFixed(2)}</strong>
                            </td>
                            <td>
                              ₹{w.min_rs_per_kg.toFixed(2)} – ₹{w.max_rs_per_kg.toFixed(2)}
                            </td>
                            <td>
                              {w.change_vs_window_median_rs_per_kg >= 0 ? "+" : ""}
                              ₹{w.change_vs_window_median_rs_per_kg.toFixed(2)}/kg
                              {w.change_vs_window_median_pct !== null
                                ? ` (${w.change_vs_window_median_pct >= 0 ? "+" : ""}${w.change_vs_window_median_pct.toFixed(1)}%)`
                                : ""}
                            </td>
                            <td>
                              {w.start_report_date} → {w.end_report_date}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {selectedMarketTrend.notes?.length > 0 && (
                    <p className="field-help" style={{ marginTop: "8px" }}>
                      {selectedMarketTrend.notes.join(" ")}
                    </p>
                  )}
                </div>
              )}

              {pricesState.loading && (
                <div className="card">Loading price history for {selectedMarketId}...</div>
              )}

              {pricesState.error && (
                <WarningBanner
                  variant="danger"
                  title="Historical price fetch failed"
                  messages={[pricesState.error]}
                />
              )}

              {!pricesState.loading && !pricesState.error && pricesState.data && (
                <>
                  {pricesState.data.warnings?.length > 0 && (
                    <WarningBanner
                      variant="warn"
                      title={`Notices for ${pricesState.data.market_name}`}
                      messages={pricesState.data.warnings}
                    />
                  )}

                  {!pricesState.data.data_available ? (
                    <div className="card">
                      <h3>{t.markets.noDataTitle}</h3>
                      <p>No dated observations available for {pricesState.data.market_name}.</p>
                    </div>
                  ) : (
                    <PriceHistoryChart
                      observations={pricesState.data.observations}
                      forecast={forecastState.data}
                      marketName={pricesState.data.market_name}
                      title={t.markets.chartTitle}
                    />
                  )}
                </>
              )}

              {forecastState.loading && (
                <div className="card">Checking 1-day forecast eligibility...</div>
              )}

              {!forecastState.loading && forecastState.data && (
                <div className="card">
                  {(() => {
                    const fc = forecastState.data;
                    const badge = forecastBadgeInfo(fc.forecast_status);
                    return (
                      <>
                        <div className="row-between">
                          <h3 style={{ margin: 0 }}>
                            Next-Day (D+1) Price Estimate: {fc.display_name}
                          </h3>
                          <span className={badge.cls}>{badge.label}</span>
                        </div>
                        <p className="field-help" style={{ marginTop: "6px" }}>
                          <strong>Note:</strong> {fc.disclaimer}
                        </p>
                        {fc.forecast_status === "unavailable" ? (
                          <WarningBanner
                            variant="warn"
                            title="Forecast unavailable — use latest reported price"
                            messages={[fc.status_reason, ...(fc.warnings || [])]}
                          />
                        ) : (
                          <>
                            <div className="price-hero">
                              ₹{fc.prediction_p50} / kg{" "}
                              <span className="price-sub">
                                (₹{fc.prediction_p50_rs_qtl} / quintal for {fc.forecast_for_date})
                              </span>
                            </div>
                            {fc.prediction_p10 !== null && fc.prediction_p90 !== null && (
                              <p className="price-sub" style={{ margin: "4px 0" }}>
                                Indicative range (p10–p90):{" "}
                                <strong>
                                  ₹{fc.prediction_p10} – ₹{fc.prediction_p90} / kg
                                </strong>{" "}
                                ({fc.interval_label})
                              </p>
                            )}
                            <p className="field-help" style={{ marginTop: "6px" }}>
                              <strong>Why this method was selected:</strong> {fc.status_reason}
                            </p>
                            <div className="table-wrap" style={{ marginTop: "8px" }}>
                              <table>
                                <tbody>
                                  <tr>
                                    <th>Horizon / Data Date</th>
                                    <td>
                                      1 calendar day ahead • based on{" "}
                                      {fc.last_source_report_date} ({fc.variety} / {fc.grade})
                                    </td>
                                  </tr>
                                  <tr>
                                    <th>Model vs Baseline Test MAE</th>
                                    <td>
                                      {fc.model_name} • ML MAE: ₹{fc.model_mae_rs_per_kg}/kg vs
                                      Best Baseline MAE: ₹{fc.baseline_mae_rs_per_kg}/kg
                                    </td>
                                  </tr>
                                  <tr>
                                    <th>Held-Out Test Samples</th>
                                    <td>
                                      {fc.test_sample_count} in this market (
                                      {fc.global_test_sample_count} pooled total)
                                    </td>
                                  </tr>
                                </tbody>
                              </table>
                            </div>
                          </>
                        )}
                      </>
                    );
                  })()}
                </div>
              )}

              <div className="card">
                <h3>{t.markets.tableTitle}</h3>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Market</th>
                        <th>Variety / Grade</th>
                        <th>Modal (₹/kg)</th>
                        <th>Modal (₹/qtl)</th>
                        <th>Min–Max (₹/kg)</th>
                        <th>Latest Report Date</th>
                        <th>Status</th>
                        <th>Source</th>
                      </tr>
                    </thead>
                    <tbody>
                      {markets.map((m) => (
                        <tr key={m.market_id}>
                          <td>{m.display_name}</td>
                          <td>
                            {m.latest_variety || "—"} / {m.latest_grade || "—"}
                          </td>
                          <td>
                            <strong>₹{m.latest_modal_price_rs_per_kg}</strong>
                          </td>
                          <td>₹{m.latest_modal_price_rs_qtl}</td>
                          <td>
                            ₹{m.latest_min_price_rs_per_kg}–₹{m.latest_max_price_rs_per_kg}
                          </td>
                          <td>{m.latest_report_date}</td>
                          <td>{m.freshness?.status}</td>
                          <td>{m.source?.source_name}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              <button type="button" className="btn btn-primary btn-block" onClick={onProceedNext}>
                {t.markets.nextStepBtn}
              </button>
            </>
          )}
        </>
      )}
    </div>
  );
}
