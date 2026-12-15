import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { type AssessmentEvent, subscribe } from "../api/sse";

/** Progresso ao vivo de uma avaliação. Mudança de estado recarrega os dados do banco. */
export function useAssessmentEvents(assessmentId: string, enabled: boolean): AssessmentEvent[] {
  const queryClient = useQueryClient();
  const [events, setEvents] = useState<AssessmentEvent[]>([]);
  useEffect(() => {
    if (!enabled) return;
    setEvents([]);
    return subscribe(
      assessmentId,
      (event) => {
        setEvents((prev) => [...prev.slice(-199), event]);
        if (event.type === "state") {
          void queryClient.invalidateQueries({ queryKey: ["assessment", assessmentId] });
        }
      },
      () => void queryClient.invalidateQueries({ queryKey: ["assessment", assessmentId] }),
    );
  }, [assessmentId, enabled, queryClient]);
  return events;
}
