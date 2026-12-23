import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import "./styles/globals.css";
import { App } from "./App";
import { HowItWorksPage } from "./components/HowItWorksPage";
import { SeoHead } from "./components/SeoHead";
import { initAnalytics } from "./lib/analytics";
import { I18nProvider } from "./lib/i18n";
import { readMapPath } from "./lib/mapPath";
import { loadSeoStats, readInjectedSeoStats, seoForPath } from "./lib/seo";

void initAnalytics();

// For SEO: these public routes receive localized, indexable methodology content.
const METHODOLOGY_PATHS = new Set(["/ca/how-it-works", "/es/how-it-works", "/en/how-it-works"]);

function normalizePathname(pathname: string) {
  const normalized = pathname.startsWith("/") ? pathname : `/${pathname}`;
  return normalized === "/" ? normalized : normalized.replace(/\/+$/, "");
}

export function PublicApp({ pathname = window.location.pathname }: { pathname?: string }) {
  const route = normalizePathname(pathname);
  const [page, setPage] = useState(() => seoForPath(route, readInjectedSeoStats()));
  const methodology = METHODOLOGY_PATHS.has(route);

  useEffect(() => {
    setPage(seoForPath(route, readInjectedSeoStats()));
    const controller = new AbortController();
    void loadSeoStats(route, controller.signal)
      .then((stats) => {
        if (stats && !controller.signal.aborted) setPage(seoForPath(route, stats));
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, [route]);

  return (
    <I18nProvider initialLang={methodology ? page.lang : readMapPath(route).lang}>
      <SeoHead page={page} />
      {methodology ? <HowItWorksPage /> : <App />}
    </I18nProvider>
  );
}

const root = document.getElementById("root");
if (root) {
  ReactDOM.createRoot(root).render(
    <React.StrictMode>
      <PublicApp />
    </React.StrictMode>,
  );
}
