import React from "react";
import FormField from "./FormField";

export default function SelectField({
  id,
  label,
  value,
  onChange,
  options,
  helpText,
  error,
}) {
  return (
    <FormField label={label} htmlFor={id} helpText={helpText} error={error}>
      <select
        id={id}
        className="select"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        {options.map((opt) => {
          const optValue = typeof opt === "string" ? opt : opt.value;
          const optLabel = typeof opt === "string" ? opt : opt.label;
          return (
            <option key={optValue} value={optValue}>
              {optLabel}
            </option>
          );
        })}
      </select>
    </FormField>
  );
}
