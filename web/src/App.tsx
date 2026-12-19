import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import { Layout } from "./components/Layout";
import { t, useLocale } from "./i18n";
import { type Route, useRoute } from "./lib/router";
import { getToken } from "./lib/token";
import { AssessmentPage } from "./pages/Assessment";
import { AuditPage } from "./pages/Audit";
import { BrowserLoginPage } from "./pages/BrowserLogin";
import { CapabilitiesPage } from "./pages/Capabilities";
import { CatalogPage } from "./pages/Catalog";
import { FindingPage } from "./pages/Finding";
import { HomePage } from "./pages/Home";
import { LoginPage } from "./pages/Login";
import { MetricsPage } from "./pages/Metrics";
import { NewAssessmentPage } from "./pages/NewAssessment";
import { ProjectPage } from "./pages/Project";
import { RecorderPage } from "./pages/Recorder";
import { ReportsPage } from "./pages/Reports";
import { SecretsPage } from "./pages/Secrets";
import { SettingsPage } from "./pages/Settings";
import { SystemPage } from "./pages/System";
import { TargetPage } from "./pages/Target";

function page(route: Route) {
  switch (route.name) {
    case "home":
      return <HomePage />;
    case "project":
      return <ProjectPage id={route.id} />;
    case "target":
      return <TargetPage id={route.id} />;
    case "new-assessment":
      return <NewAssessmentPage targetId={route.targetId} />;
    case "recorder":
      return <RecorderPage targetId={route.targetId} />;
    case "browser-login":
      return <BrowserLoginPage targetId={route.targetId} />;
    case "assessment":
      return <AssessmentPage id={route.id} />;
    case "finding":
      return <FindingPage id={route.id} />;
    case "audit":
      return <AuditPage />;
    case "metrics":
      return <MetricsPage />;
    case "system":
      return <SystemPage />;
    case "secrets":
      return <SecretsPage />;
    case "capabilities":
      return <CapabilitiesPage />;
    case "catalog":
      return <CatalogPage />;
    case "reports":
      return <ReportsPage />;
    case "settings":
      return <SettingsPage />;
    default:
      return <p className="text-sm text-zinc-400">{t("common.notFound")}</p>;
  }
}

export function App() {
  const locale = useLocale(); // trocar o idioma re-renderiza a árvore, sem desmontar nada
  const queryClient = useQueryClient();
  const first = useRef(true);
  useEffect(() => {
    // as mensagens vindas da API seguem o Accept-Language (ADR-0041): busca de novo no idioma novo
    if (first.current) {
      first.current = false;
      return;
    }
    void queryClient.invalidateQueries();
  }, [locale, queryClient]);
  const route = useRoute();
  if (route.name === "login" || !getToken()) return <LoginPage />;
  return <Layout>{page(route)}</Layout>;
}
