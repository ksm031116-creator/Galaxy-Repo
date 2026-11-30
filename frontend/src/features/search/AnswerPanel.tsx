import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { AlertTriangle, Ban, SearchX, Sparkles } from "lucide-react";
import { Button } from "../../components/ui/button";
import { ApiError } from "../../shared/api/client";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { usePolling } from "../../shared/hooks";
import type { AnswerResult } from "../../shared/api/types";

type State =
  | { kind: "idle" }
  | { kind: "requesting" }
  | { kind: "waiting"; jobId: number; quota: boolean }
  | { kind: "done"; result: AnswerResult }
  | { kind: "unavailable" }
  | { kind: "blocked"; code: "ai.quota_exceeded" | "ai.member_disabled" }
  | { kind: "failed"; code: string | null };

/** AI 답변 카드: 질문을 보내고, 작업을 확인하다가, 근거와 함께 답을 보여 준다. */
export function AnswerPanel({ question, autoStart }: { question: string; autoStart: boolean }) {
  const { t } = useTranslation();
  const api = useApi();
  const [state, setState] = useState<State>({ kind: "idle" });
  const started = useRef(false);

  const start = async () => {
    setState({ kind: "requesting" });
    try {
      const { job_id } = await api.requestAnswer(question);
      setState({ kind: "waiting", jobId: job_id, quota: false });
    } catch (e) {
      if (e instanceof ApiError && (e.code === "ai.unavailable" || e.status === 503)) setState({ kind: "unavailable" });
      else if (codeOf(e) === "ai.quota_exceeded" || codeOf(e) === "ai.member_disabled") setState({ kind: "blocked", code: codeOf(e) as "ai.quota_exceeded" });
      else setState({ kind: "failed", code: codeOf(e) });
    }
  };

  useEffect(() => {
    if (autoStart && !started.current) {
      started.current = true;
      void start();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoStart]);

  const waiting = state.kind === "waiting";
  usePolling(async () => {
    if (state.kind !== "waiting") return;
    try {
      const job = await api.getJob(state.jobId);
      if (job.status === "done") setState({ kind: "done", result: job.result as AnswerResult });
      else if (job.status === "failed") {
        setState(job.error_code === "ai.unavailable" ? { kind: "unavailable" } : { kind: "failed", code: job.error_code });
      } else setState({ kind: "waiting", jobId: state.jobId, quota: job.status === "waiting_quota" });
    } catch (e) {
      setState({ kind: "failed", code: codeOf(e) });
    }
  }, waiting);

  return (
    <section aria-label={t("answer.title")} className="rounded-[var(--radius-md)] border border-line-subtle border-l-2 border-l-accent bg-bg2 p-4">
      <h2 className="mb-2 flex items-center gap-2 text-base font-semibold leading-6 text-t1">
        <Sparkles className="size-4 text-accent-text" aria-hidden />
        {t("answer.title")}
      </h2>

      {state.kind === "idle" && (
        <Button variant="secondary" onClick={() => void start()}>
          {t("answer.ask")}
        </Button>
      )}

      {(state.kind === "requesting" || state.kind === "waiting") && (
        <p role="status" className="flex items-center gap-2 text-sm text-t2">
          {state.kind === "waiting" && state.quota ? (
            <>
              <AlertTriangle className="size-4 text-warning" aria-hidden />
              {t("answer.waitingQuota")}
            </>
          ) : (
            <>
              <span className="size-3.5 animate-spin rounded-full border-2 border-t3 border-t-accent" aria-hidden />
              {state.kind === "requesting" ? t("answer.queued") : t("answer.asking")}
            </>
          )}
        </p>
      )}

      {state.kind === "unavailable" && (
        <div role="status" data-testid="answer-unavailable" className="flex gap-2">
          <Ban className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <div>
            <p className="text-sm font-medium text-t1">{t("answer.unavailableTitle")}</p>
            <p className="text-sm text-t3">{t("answer.unavailableHelp")}</p>
          </div>
        </div>
      )}

      {state.kind === "blocked" && (
        <div role="alert" data-testid="answer-blocked" data-code={state.code} className="flex gap-2">
          <Ban className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
          <div>
            <p className="text-sm font-medium text-t1">{t(state.code === "ai.quota_exceeded" ? "answer.quotaTitle" : "answer.memberDisabledTitle")}</p>
            <p className="text-sm text-t3">{t(errorKey(state.code))}</p>
            <p className="text-sm text-t3">{t("answer.blockedHelp")}</p>
          </div>
        </div>
      )}

      {state.kind === "failed" && (
        <div role="alert" className="flex items-center gap-3 text-sm text-danger">
          <span>
            {t("answer.failed")}: {t(errorKey(state.code))}
          </span>
          <Button size="sm" variant="secondary" onClick={() => void start()}>
            {t("answer.retry")}
          </Button>
        </div>
      )}

      {state.kind === "done" && !state.result.found && (
        <div role="status" data-testid="answer-not-found" className="flex gap-2">
          <SearchX className="mt-0.5 size-4 shrink-0 text-t3" aria-hidden />
          <div>
            <p className="text-sm font-medium text-t1">{t("answer.notFoundTitle")}</p>
            <p className="text-sm text-t3">{t("answer.notFoundHelp")}</p>
          </div>
        </div>
      )}

      {state.kind === "done" && state.result.found && (
        <div>
          <p className="text-sm leading-[22px] text-t1" data-testid="answer-text">
            {state.result.answer}
            {state.result.citations.map((c, i) => (
              <a
                key={`${c.document_id}-${i}`}
                href={`#cite-${i + 1}`}
                aria-label={t("answer.citation", { n: i + 1 })}
                className="ml-1 inline-flex h-4 min-w-4 items-center justify-center rounded-[var(--radius-xs)] bg-accent-soft px-1 align-text-top font-mono text-[11px] text-accent-text"
              >
                {i + 1}
              </a>
            ))}
          </p>
          <h3 className="mb-1 mt-4 text-xs font-medium text-t3">{t("answer.sources", { count: state.result.citations.length })}</h3>
          <ol className="space-y-2">
            {state.result.citations.map((c, i) => (
              <li key={`${c.document_id}-${i}`} id={`cite-${i + 1}`} className="rounded-[var(--radius-sm)] bg-bg3 p-2">
                <div className="flex items-center gap-2 text-[13px]">
                  <span className="font-mono text-xs text-accent-text">[{i + 1}]</span>
                  <Link to={`/documents/${c.document_id}`} className="font-medium text-t1 hover:underline">
                    {c.title}
                  </Link>
                  {c.heading_path && <span className="truncate text-xs text-t3">{c.heading_path}</span>}
                </div>
                <blockquote className="mt-1 border-l-2 border-line-strong pl-2 text-xs text-t2">{c.quote}</blockquote>
              </li>
            ))}
          </ol>
        </div>
      )}
    </section>
  );
}
