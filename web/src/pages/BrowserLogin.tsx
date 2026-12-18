import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type MouseEvent, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { PageTitle } from "../components/Layout";
import { Button, LinkButton } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { formatDateTime, t } from "../i18n";
import { href } from "../lib/router";

type View = Schemas["LoginView"];
type Action = Schemas["LoginClick"] | Schemas["LoginType"] | Schemas["LoginPress"] | Schemas["LoginScroll"];

/** Teclas que a API aceita em `press` (ADR-0035): só digitação e navegação, sem atalhos. */
export const LOGIN_KEYS = ["Enter", "Tab", "Backspace", "Escape", "ArrowUp", "ArrowDown"] as const;

/** Converte o clique na imagem exibida (que pode estar reduzida) para pixels da página. */
export function pagePoint(
  offsetX: number,
  offsetY: number,
  shown: { width: number; height: number },
  page: { width: number; height: number },
): { x: number; y: number } {
  const clamp = (v: number, max: number) => Math.min(Math.max(Math.round(v), 0), max - 1);
  return {
    x: clamp((offsetX / shown.width) * page.width, page.width),
    y: clamp((offsetY / shown.height) * page.height, page.height),
  };
}

export function BrowserLoginPage({ targetId }: { targetId: string }) {
  const queryClient = useQueryClient();
  const path = { params: { path: { target_id: targetId } } };
  const target = useQuery({
    queryKey: ["target", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}", path)),
  });
  const approvals = useQuery({
    queryKey: ["approvals", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}/scope-approvals", path)),
  });
  const usable = (approvals.data ?? []).filter((a) => !a.revoked_at && new Date(a.valid_until) > new Date());
  const [approvalId, setApprovalId] = useState("");
  const chosenApproval = approvalId || usable[0]?.id || "";
  const [url, setUrl] = useState("");
  const chosenUrl = url || target.data?.base_url || "";
  const [view, setView] = useState<View | null>(null);
  const [text, setText] = useState("");
  const [done, setDone] = useState<Schemas["BrowserSessionInfo"] | null>(null);
  const sid = view?.session_id;

  const start = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/targets/{target_id}/login-sessions", {
          ...path,
          body: { approval_id: chosenApproval, url: chosenUrl },
        }),
      ),
    onSuccess: (v) => {
      setView(v);
      setDone(null);
    },
  });
  const refresh = useMutation({
    mutationFn: () =>
      call(api.GET("/v1/login-sessions/{session_id}/frame", { params: { path: { session_id: sid! } } })),
    onSuccess: setView,
  });
  // O texto digitado vai direto ao navegador do sidecar e é apagado daqui assim que é enviado.
  const act = useMutation({
    mutationFn: (action: Action) =>
      call(
        api.POST("/v1/login-sessions/{session_id}/actions", {
          params: { path: { session_id: sid! } },
          body: action,
        }),
      ),
    onSuccess: (v) => {
      setView(v);
      act.reset(); // descarta as variáveis da mutação, que incluem o texto digitado
    },
  });
  const finish = useMutation({
    mutationFn: () =>
      call(api.POST("/v1/login-sessions/{session_id}/finish", { params: { path: { session_id: sid! } } })),
    onSuccess: (info) => {
      setView(null);
      setDone(info);
      void queryClient.invalidateQueries({ queryKey: ["browser-session", targetId] });
    },
  });
  const cancel = useMutation({
    mutationFn: () =>
      call(api.DELETE("/v1/login-sessions/{session_id}", { params: { path: { session_id: sid! } } })),
    onSuccess: () => setView(null),
  });

  const click = (e: MouseEvent<HTMLImageElement>) => {
    if (!view) return;
    const img = e.currentTarget;
    const point = pagePoint(
      e.nativeEvent.offsetX,
      e.nativeEvent.offsetY,
      { width: img.clientWidth, height: img.clientHeight },
      view,
    );
    act.mutate({ kind: "click", ...point });
  };
  const send = (e: FormEvent) => {
    e.preventDefault();
    if (!text) return;
    act.mutate({ kind: "type", text });
    setText("");
  };
  const busy = act.isPending || refresh.isPending || finish.isPending;

  return (
    <>
      <PageTitle
        kicker={t("browser.shared.kicker")}
        title={t("browser.login.title")}
        aside={<LinkButton href={href("targets", targetId)}>{t("browser.shared.backToTarget")}</LinkButton>}
      />
      <p className="text-sm text-zinc-400">
        {t("browser.login.intro")}
      </p>

      {!view ? (
        <Card>
          <CardHeader
            title={t("browser.login.start.title")}
            description={t("browser.login.start.description")}
          />
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              start.mutate();
            }}
          >
            <div className="min-w-80 flex-1">
              <Field label={t("browser.login.start.url")}>
                {(fid) => <Input id={fid} value={chosenUrl} onChange={(e) => setUrl(e.target.value)} />}
              </Field>
            </div>
            <div className="min-w-64">
              <Field label={t("browser.shared.scopeApproval")}>
                {(fid) => (
                  <Select id={fid} value={chosenApproval} onChange={(e) => setApprovalId(e.target.value)}>
                    {usable.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.id}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            </div>
            <Button type="submit" disabled={!chosenApproval || !chosenUrl || start.isPending}>
              {start.isPending ? t("browser.login.start.opening") : t("browser.login.start.open")}
            </Button>
          </form>
          <ErrorText error={start.error} />
          {done ? (
            <p className="mt-3 text-sm text-emerald-300" data-testid="login-done">
              {t("browser.login.start.done", {
                cookies: done.cookies,
                origins: done.origins,
                date: formatDateTime(done.expires_at),
              })}
            </p>
          ) : null}
        </Card>
      ) : (
        <Card>
          <CardHeader
            title={view.title || t("browser.login.view.untitled")}
            description={t("browser.login.view.description", { url: view.url, minutes: Math.ceil(view.expires_in / 60) })}
            actions={
              <div className="flex gap-2">
                <Button variant="secondary" disabled={busy} onClick={() => refresh.mutate()}>
                  {t("browser.login.view.refresh")}
                </Button>
                <Button disabled={busy} onClick={() => finish.mutate()}>
                  {t("browser.login.view.finish")}
                </Button>
                <Button variant="danger" disabled={cancel.isPending} onClick={() => cancel.mutate()}>
                  {t("browser.login.view.cancel")}
                </Button>
              </div>
            }
          />
          <img
            src={view.image}
            alt={t("browser.login.view.frameAlt")}
            className="w-full max-w-5xl cursor-crosshair rounded border border-zinc-800"
            onClick={click}
            data-testid="login-frame"
          />
          <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={send}>
            <div className="min-w-80 flex-1">
              <Field label={t("browser.login.view.text")} hint={t("browser.login.view.textHint")}>
                {(fid) => (
                  <Input
                    id={fid}
                    type="password"
                    autoComplete="off"
                    maxLength={512}
                    value={text}
                    onChange={(e) => setText(e.target.value)}
                  />
                )}
              </Field>
            </div>
            <Button type="submit" disabled={busy || !text}>
              {t("browser.login.view.type")}
            </Button>
            {LOGIN_KEYS.map((k) => (
              <Button key={k} variant="secondary" disabled={busy} onClick={() => act.mutate({ kind: "press", key: k })}>
                {k}
              </Button>
            ))}
            <Button variant="ghost" disabled={busy} onClick={() => act.mutate({ kind: "scroll", dy: -400 })}>
              {t("browser.login.view.scrollUp")}
            </Button>
            <Button variant="ghost" disabled={busy} onClick={() => act.mutate({ kind: "scroll", dy: 400 })}>
              {t("browser.login.view.scrollDown")}
            </Button>
          </form>
          <ErrorText error={act.error ?? refresh.error ?? finish.error ?? cancel.error} />
        </Card>
      )}
    </>
  );
}
