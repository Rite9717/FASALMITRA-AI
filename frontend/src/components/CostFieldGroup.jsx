import React from "react";
import FormField from "./FormField";
import TapButtonGroup from "./TapButtonGroup";

export function MarketTransportCostFields({
  label,
  helpText,
  error,
  quotes,
  onChangeQuote,
}) {
  return (
    <FormField label={label} helpText={helpText} error={error}>
      <div className="grid-2">
        {quotes.map((q) => (
          <div key={q.market_id}>
            <label
              className="field-help"
              htmlFor={`tr-${q.market_id}`}
              style={{ display: "block", marginBottom: "4px" }}
            >
              {q.display_name} {q.source === "synthetic_demo_only" ? "(Demo)" : ""}
            </label>
            <input
              id={`tr-${q.market_id}`}
              type="number"
              min="0"
              placeholder="Unknown (₹)"
              className="input"
              value={q.amount_rs}
              onChange={(e) => onChangeQuote(q.market_id, e.target.value)}
            />
          </div>
        ))}
      </div>
    </FormField>
  );
}

export function KnownOrUnknownCostField({
  label,
  unknownLabel,
  knownLabel,
  isKnown,
  amountRs,
  onToggleKnown,
  onChangeAmount,
  error,
}) {
  return (
    <FormField label={label} error={error}>
      <TapButtonGroup
        value={isKnown}
        onChange={onToggleKnown}
        options={[
          { value: false, label: unknownLabel },
          { value: true, label: knownLabel },
        ]}
      />
      {isKnown && (
        <input
          type="number"
          min="0"
          placeholder="Total commission / fees in ₹"
          className="input"
          value={amountRs}
          onChange={(e) => onChangeAmount(e.target.value)}
        />
      )}
    </FormField>
  );
}
