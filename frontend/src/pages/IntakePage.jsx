import React, { useEffect, useState } from "react";
import { ClipboardIcon } from "../components/Icons";
import {
  KnownOrUnknownCostField,
  MarketTransportCostFields,
} from "../components/CostFieldGroup";
import FormField from "../components/FormField";
import SelectField from "../components/SelectField";
import TapButtonGroup from "../components/TapButtonGroup";
import WarningBanner from "../components/WarningBanner";
import {
  createEmptyFarmerCase,
  PILOT_CROPS,
  PILOT_DISTRICTS,
  SAMPLE_FARMER_CASE,
  SUPPORTED_GRADES,
  SUPPORTED_VARIETIES,
} from "../data/sampleFarmerCase";
import {
  buildFarmerCasePayload,
  computeQuantityKg,
  validateIntakeForm,
} from "../utils/intakeHelpers";

export default function IntakePage({
  formState,
  setFormState,
  hasConfirmedCase = false,
  resetNonce = 0,
  onSyncConfirmed,
  onConfirmed,
  onClearForm,
  t,
}) {
  const [errors, setErrors] = useState({});
  const [showSummary, setShowSummary] = useState(false);

  useEffect(() => {
    setShowSummary(false);
    setErrors({});
  }, [resetNonce]);

  const quantityKg = computeQuantityKg(
    formState.quantityValue,
    formState.quantityUnit,
    formState.kgPerCrate
  );

  const syncIfConfirmed = (nextForm) => {
    if (
      hasConfirmedCase &&
      !nextForm.isDemoData &&
      Object.keys(validateIntakeForm(nextForm)).length === 0
    ) {
      onSyncConfirmed?.(buildFarmerCasePayload(nextForm));
    }
  };

  const updateField = (key, value) => {
    setFormState((prev) => {
      const next = {
        ...prev,
        isDemoData: false,
        [key]: value,
      };
      syncIfConfirmed(next);
      return next;
    });
  };

  const updateTransport = (marketId, amount) => {
    setFormState((prev) => {
      const next = {
        ...prev,
        isDemoData: false,
        transport_quotes: prev.transport_quotes.map((q) =>
          q.market_id === marketId
            ? { ...q, amount_rs: amount, source: amount.trim() ? "farmer_quote" : "unknown" }
            : q
        ),
      };
      syncIfConfirmed(next);
      return next;
    });
  };

  const handleClear = () => {
    setErrors({});
    setShowSummary(false);
    if (onClearForm) {
      onClearForm();
    } else {
      setFormState(createEmptyFarmerCase());
    }
  };

  const handleFillDemo = () => {
    setFormState({ ...SAMPLE_FARMER_CASE });
    setErrors({});
    setShowSummary(false);
  };

  const handleReview = (e) => {
    e.preventDefault();
    const nextErrors = validateIntakeForm(formState);
    setErrors(nextErrors);
    if (Object.keys(nextErrors).length === 0) {
      setShowSummary(true);
    }
  };

  if (showSummary) {
    const payload = buildFarmerCasePayload(formState);
    return (
      <div className="card">
        <div className="row-between">
          <h2>{t.intake.confirmHeading}</h2>
          {formState.isDemoData && <span className="badge badge-demo">DEMO DATA</span>}
        </div>

        <WarningBanner
          variant="info"
          title={`${t.intake.convertedConfirm} ${formState.quantityValue} ${formState.quantityUnit} = ${quantityKg.toLocaleString()} kg`}
        />

        <table>
          <tbody>
            <tr>
              <th>Location / Crop</th>
              <td>
                {payload.district}, {payload.state} — {payload.commodity} ({payload.variety} /{" "}
                {payload.grade})
              </td>
            </tr>
            <tr>
              <th>Maturity</th>
              <td>{t.maturityOptions[payload.maturity_stage] || payload.maturity_stage}</td>
            </tr>
            <tr>
              <th>Harvest → Sell-by</th>
              <td>
                {payload.harvest_date} → {payload.sell_by_date} ({payload.cash_urgency})
              </td>
            </tr>
            <tr>
              <th>Storage</th>
              <td>
                {payload.storage_available
                  ? payload.storage_temp_c !== null
                    ? `Available (${payload.storage_temp_c}°C, verified: ${payload.storage_temp_verified})`
                    : "Declared available (temperature unknown)"
                  : "No storage available"}
              </td>
            </tr>
            <tr>
              <th>Unknown Costs</th>
              <td>{payload.unknown_costs.length > 0 ? payload.unknown_costs.join(", ") : "None"}</td>
            </tr>
          </tbody>
        </table>

        <details style={{ marginTop: "12px" }}>
          <summary style={{ cursor: "pointer", fontWeight: 600 }}>
            Agreed JSON Payload (Section 7.2)
          </summary>
          <pre
            style={{
              background: "#f4f6f3",
              padding: "10px",
              borderRadius: "8px",
              overflowX: "auto",
              fontSize: "0.8rem",
            }}
          >
            {JSON.stringify(payload, null, 2)}
          </pre>
        </details>

        <div className="grid-2" style={{ marginTop: "14px" }}>
          <button type="button" className="btn btn-ghost" onClick={() => setShowSummary(false)}>
            {t.intake.editBtn}
          </button>
          <button type="button" className="btn btn-primary btn-block" onClick={() => onConfirmed(payload)}>
            {t.intake.compareMarketsBtn}
          </button>
        </div>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ marginTop: "8px", width: "100%" }}
          onClick={handleClear}
        >
          {t.intake.clearFormBtn}
        </button>
      </div>
    );
  }

  return (
    <form className="card" onSubmit={handleReview} noValidate>
      <div className="page-media-banner">
        <img
          src="/images/kolar-farm.jpg"
          alt="Kolar tomato farm lot"
          className="page-media-thumb"
        />
        <div className="row-between" style={{ flex: 1 }}>
          <div>
            <h2 className="inline-icon-heading" style={{ margin: 0 }}>
              <ClipboardIcon size={18} />
              <span>{t.intake.heading}</span>
            </h2>
            <p className="field-help" style={{ marginTop: "2px" }}>
              Enter harvest volume, maturity stage, overnight storage, and known transport quotes.
            </p>
          </div>
          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-secondary" onClick={handleFillDemo}>
              {t.intake.fillDemoBtn}
            </button>
            <button type="button" className="btn btn-ghost" onClick={handleClear}>
              {t.intake.clearFormBtn}
            </button>
          </div>
        </div>
      </div>

      {formState.isDemoData && <WarningBanner variant="info" title={t.intake.demoNotice} />}

      <div className="grid-2">
        <SelectField
          id="district"
          label={t.intake.districtLabel}
          value={formState.district}
          onChange={(val) => updateField("district", val)}
          options={PILOT_DISTRICTS.map((d) => ({ value: d, label: `${d}, Karnataka` }))}
        />

        <SelectField
          id="commodity"
          label={t.intake.cropLabel}
          value={formState.commodity}
          onChange={(val) => updateField("commodity", val)}
          options={PILOT_CROPS}
        />
      </div>

      <div className="grid-2">
        <SelectField
          id="variety"
          label={t.intake.varietyLabel}
          value={formState.variety}
          onChange={(val) => updateField("variety", val)}
          options={SUPPORTED_VARIETIES}
        />

        <SelectField
          id="grade"
          label={t.intake.gradeLabel}
          value={formState.grade}
          onChange={(val) => updateField("grade", val)}
          options={SUPPORTED_GRADES}
        />
      </div>

      <FormField
        label={t.intake.quantityLabel}
        htmlFor="quantityValue"
        helpText={
          quantityKg > 0
            ? `${t.intake.convertedConfirm} ${formState.quantityValue} ${formState.quantityUnit} = ${quantityKg.toLocaleString()} kg`
            : "1 quintal = 100 kg"
        }
        error={errors.quantity}
      >
        <div className="grid-2">
          <input
            id="quantityValue"
            type="number"
            min="0.1"
            step="any"
            className="input"
            value={formState.quantityValue}
            onChange={(e) => updateField("quantityValue", e.target.value)}
          />
          <select
            aria-label="Quantity unit"
            className="select"
            value={formState.quantityUnit}
            onChange={(e) => updateField("quantityUnit", e.target.value)}
          >
            <option value="quintals">{t.intake.unitQuintals}</option>
            <option value="kg">{t.intake.unitKg}</option>
            <option value="crates">{t.intake.unitCrates}</option>
          </select>
        </div>
        {formState.quantityUnit === "crates" && (
          <div style={{ marginTop: "8px" }}>
            <input
              type="number"
              min="1"
              step="any"
              aria-label={t.intake.kgPerCrateLabel}
              placeholder={`${t.intake.kgPerCrateLabel} (e.g. 20)`}
              className="input"
              value={formState.kgPerCrate || ""}
              onChange={(e) => updateField("kgPerCrate", e.target.value)}
            />
          </div>
        )}
      </FormField>

      <TapButtonGroup
        label={t.intake.maturityLabel}
        value={formState.maturity_stage}
        onChange={(val) => updateField("maturity_stage", val)}
        options={Object.entries(t.maturityOptions).map(([value, label]) => ({
          value,
          label,
        }))}
      />

      <div className="grid-2">
        <FormField
          label={t.intake.harvestDateLabel}
          htmlFor="harvest_date"
          error={errors.harvest_date}
        >
          <input
            id="harvest_date"
            type="date"
            className="input"
            value={formState.harvest_date}
            onChange={(e) => updateField("harvest_date", e.target.value)}
          />
        </FormField>

        <FormField
          label={t.intake.sellByDateLabel}
          htmlFor="sell_by_date"
          error={errors.sell_by_date}
        >
          <input
            id="sell_by_date"
            type="date"
            className="input"
            value={formState.sell_by_date}
            onChange={(e) => updateField("sell_by_date", e.target.value)}
          />
        </FormField>
      </div>

      <TapButtonGroup
        label={t.intake.cashUrgencyLabel}
        value={formState.cash_urgency}
        onChange={(val) => updateField("cash_urgency", val)}
        options={[
          { value: "today", label: t.intake.cashToday },
          { value: "tomorrow", label: t.intake.cashTomorrow },
          { value: "flexible", label: t.intake.cashFlexible },
        ]}
      />

      <TapButtonGroup
        label={t.intake.storageLabel}
        value={formState.storage_available}
        onChange={(val) => updateField("storage_available", val)}
        options={[
          { value: false, label: t.intake.storageNo },
          { value: true, label: t.intake.storageYes },
        ]}
      />

      {formState.storage_available && (
        <FormField
          label={t.intake.storageTempLabel}
          htmlFor="storage_temp"
          helpText="Leave blank if operator-confirmed temperature is not available."
        >
          <input
            id="storage_temp"
            type="number"
            step="0.5"
            placeholder={t.intake.storageTempUnknown}
            className="input"
            value={formState.storage_temp_c}
            onChange={(e) => updateField("storage_temp_c", e.target.value)}
          />
        </FormField>
      )}

      <MarketTransportCostFields
        label={t.intake.transportHeading}
        helpText={t.intake.transportHint}
        error={errors.transport}
        quotes={formState.transport_quotes}
        onChangeQuote={updateTransport}
      />

      <KnownOrUnknownCostField
        label={t.intake.feesLabel}
        unknownLabel={t.intake.feesUnknown}
        knownLabel={t.intake.feesKnown}
        isKnown={formState.handling_fees_known}
        amountRs={formState.handling_fees_rs}
        onToggleKnown={(val) => {
          updateField("handling_fees_known", val);
          if (!val) updateField("loading_unloading_rs", "");
        }}
        onChangeAmount={(val) => {
          updateField("handling_fees_rs", val);
          updateField("loading_unloading_rs", val);
        }}
        error={errors.fees}
      />

      <button type="submit" className="btn btn-primary btn-block">
        {t.intake.reviewBtn}
      </button>
    </form>
  );
}
