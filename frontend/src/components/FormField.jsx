import React from "react";

export default function FormField({ label, helpText, error, htmlFor, children }) {
  return (
    <div className="field-group">
      {label && (
        <label className="field-label" htmlFor={htmlFor}>
          {label}
        </label>
      )}
      {children}
      {helpText && <p className="field-help">{helpText}</p>}
      {error && <p className="field-error">{error}</p>}
    </div>
  );
}
