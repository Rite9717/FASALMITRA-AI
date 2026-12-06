import React from "react";
import FormField from "./FormField";

export default function TapButtonGroup({
  label,
  value,
  options,
  onChange,
  helpText,
  error,
}) {
  return (
    <FormField label={label} helpText={helpText} error={error}>
      <div className="choice-grid">
        {options.map((opt) => (
          <button
            key={String(opt.value)}
            type="button"
            className={`choice-btn ${value === opt.value ? "selected" : ""}`}
            onClick={() => onChange(opt.value)}
          >
            {opt.label}
          </button>
        ))}
      </div>
    </FormField>
  );
}
