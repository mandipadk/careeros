"use client";
import { useEffect, useRef, useState } from "react";
import type { Job } from "./types";

// Subscribe to a job's SSE stream. Calls onDone when it reaches a terminal state.
export function useJobProgress(jobId: number | null, onDone?: (job: Job) => void) {
  const [job, setJob] = useState<Job | null>(null);
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;

  useEffect(() => {
    if (jobId == null) {
      setJob(null);
      return;
    }
    const es = new EventSource(`/api/jobs/${jobId}/stream`);
    es.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data) as Job;
        setJob(data);
        if (data.status === "done" || data.status === "error") {
          es.close();
          onDoneRef.current?.(data);
        }
      } catch {
        /* ignore malformed frame */
      }
    };
    es.onerror = () => es.close();
    return () => es.close();
  }, [jobId]);

  return job;
}
