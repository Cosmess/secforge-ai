import { getToken } from "../lib/token";

export type AssessmentEvent = {
  type: "state" | "test.started" | "test.finished";
  assessment_id: string;
  state?: string;
  test_id?: string;
  status?: string;
  actor?: string;
};

/**
 * Extrai os eventos completos de um buffer SSE e devolve o resto ainda incompleto.
 * Comentários (`: keepalive`) e campos que não sejam `data` são ignorados.
 */
export function parseSse(buffer: string): { events: AssessmentEvent[]; rest: string } {
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  const events: AssessmentEvent[] = [];
  for (const block of blocks) {
    const data = block
      .split("\n")
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trimStart())
      .join("\n");
    if (!data) continue;
    try {
      events.push(JSON.parse(data) as AssessmentEvent);
    } catch {
      // evento malformado: ignora, o estado no banco continua sendo a fonte de verdade
    }
  }
  return { events, rest };
}

/**
 * Assina o progresso de uma avaliação. Usa fetch com stream porque `EventSource` não envia
 * cabeçalhos, e o token não pode ir na URL (ADR-0021). Devolve a função de cancelamento.
 */
export function subscribe(
  assessmentId: string,
  onEvent: (event: AssessmentEvent) => void,
  onEnd: () => void,
): () => void {
  const controller = new AbortController();
  const token = getToken();
  void (async () => {
    try {
      const response = await fetch(`/v1/assessments/${encodeURIComponent(assessmentId)}/events`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        signal: controller.signal,
      });
      if (!response.ok || !response.body) return;
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        const parsed = parseSse(buffer + value);
        buffer = parsed.rest;
        parsed.events.forEach(onEvent);
      }
    } catch {
      // abortado ou conexão perdida
    } finally {
      onEnd();
    }
  })();
  return () => controller.abort();
}
