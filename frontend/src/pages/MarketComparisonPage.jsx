import React, { useEffect, useState } from "react";
import MarketCard from "../components/MarketCard";
import PriceHistoryChart from "../components/PriceHistoryChart";
import WarningBanner from "../components/WarningBanner";
import { fetchMarketPrices, fetchMarkets } from "../services/api";

export default function MarketComparisonPage({ farmerCase, onProceedNext, t }) {
  const [varietyFilter, setVarietyFilter] = useState(farmerCase?.variety || "Tomato");
  const [marketsState, setMarketsState] = useState({
    loading: true,
    error: null,
    data: null,
  });
  const [selectedMarketId, setSelectedMarketId] = useState(null);
  const [pricesState, setPricesState] = useState({
    loading: false,
    error: null,
    data: null,
  });

  const loadMarkets = async () => {
    setMarketsState({ loading: true, error: null, data: null });
    try {
      const res = await fetchMarkets({
        commodity: farmerCase?.commodity || "Tomato",
        district: farmerCase?.district || "Kolar",
        variety: varietyFilter,
      });
      setMarketsState({ loading: false, error: null, data: res });
      if (res.markets && res.markets.length > 0) {
        setSelectedMarketId((prev) =>
          prev && res.markets.some((m) => m.market_id === prev)
            ? prev
            : res.markets[0].market_id
        );
      } else {
        setSelectedMarketId(null);
      }
    } catch (err) {
      setMarketsState({
        loading: false,
        error: err.message || "Backend request failed",
        data: null,
      });
    }
  };

  useEffect(() => {
    loadMarkets();
  }, [farmerCase?.commodity, farmerCase?.district, varietyFilter]);

  useEffect(() => {
    if (!selectedMarketId) {
      setPricesState({ loading: false, error: null, data: null });
      return;
    }

    let cancelled = false;
    setPricesState({ loading: true, error: null, data: null });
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

    return () => {
      cancelled = true;
    };
  }, [selectedMarketId, farmerCase?.commodity, farmerCase?.district, varietyFilter]);

  const marketsData = marketsState.data;
  const markets = marketsData?.markets || [];
  const staleCount = markets.filter((m) => m.freshness?.is_stale).length;

  return (
    <div>
      <div className="card">
        <div className="row-between">
          <div>
            <h2 style={{ margin: 0 }}>{t.markets.heading}</h2>
            <p className="field-help">
              {farmerCase?.district || "Kolar"}, {farmerCase?.commodity || "Tomato"} •{" "}
              {farmerCase?.quantity_kg ? `${farmerCase.quantity_kg.toLocaleString()} kg` : "2,000 kg"}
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
            <button type="button" className="btn btn-secondary" onClick={loadMarkets}>
              {t.markets.refreshBtn}
            </button>
          </div>
        </div>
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
            onClick={loadMarkets}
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

          {staleCount > 0 && (
            <WarningBanner
              variant="warn"
              title={`${staleCount} of ${markets.length} markets have stale reports`}
              messages={[
                "Stale records show their latest report date rather than live prices.",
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
              <p className="field-help" style={{ marginBottom: "8px" }}>
                {t.markets.selectMarketPrompt}
              </p>
              <div className="market-grid">
                {markets.map((market) => (
                  <MarketCard
                    key={market.market_id}
                    market={market}
                    selected={market.market_id === selectedMarketId}
                    onSelect={setSelectedMarketId}
                    t={t}
                    farmerVariety={varietyFilter}
                  />
                ))}
              </div>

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
                      marketName={pricesState.data.market_name}
                      title={t.markets.chartTitle}
                    />
                  )}
                </>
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

              <button type="button" className="btn btn-primary" onClick={onProceedNext}>
                {t.markets.nextStepBtn}
              </button>
            </>
          )}
        </>
      )}
    </div>
  );
}
