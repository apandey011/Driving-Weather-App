import { Capacitor } from "@capacitor/core";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./App.css";

if (Capacitor.isNativePlatform()) {
  import("@capacitor/status-bar").then(({ StatusBar, Style }) => {
    StatusBar.setStyle({ style: Style.Light });
    StatusBar.setOverlaysWebView({ overlay: true });
  }).catch(() => {});
}

const sentryDsn = import.meta.env.VITE_SENTRY_DSN;
if (sentryDsn) {
  // A literal specifier so Vite bundles the SDK as a lazy chunk; a variable
  // specifier is left as a bare "@sentry/react" import browsers can't load.
  void import("@sentry/react")
    .then((Sentry) => {
      Sentry.init({
        dsn: sentryDsn,
        environment: import.meta.env.VITE_SENTRY_ENVIRONMENT || "development",
        release: import.meta.env.VITE_SENTRY_RELEASE || undefined,
        tracesSampleRate: 0,
      });
    })
    .catch(() => {
      // Keep app booting even if optional monitoring dependency is unavailable.
    });
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>
);
