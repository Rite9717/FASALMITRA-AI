import React from "react";

export default function WarningBanner({ variant = "warn", title, messages = [], children }) {
  if (!title && messages.length === 0 && !children) {
    return null;
  }

  const cls =
    variant === "danger"
      ? "banner banner-danger"
      : variant === "info"
        ? "banner banner-info"
        : "banner banner-warn";

  return (
    <div className={cls} role={variant === "danger" ? "alert" : "status"}>
      {title && <strong>{title}</strong>}
      {messages.length > 0 && (
        <ul style={{ margin: title ? "6px 0 0 18px" : "0 0 0 18px", padding: 0 }}>
          {messages.map((msg, idx) => (
            <li key={idx}>{msg}</li>
          ))}
        </ul>
      )}
      {children}
    </div>
  );
}
