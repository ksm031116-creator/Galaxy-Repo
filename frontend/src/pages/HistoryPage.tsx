import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Bot, Cog, History, User, type LucideIcon } from "lucide-react";
import { Button } from "../components/ui/button";
import { Input, Label, Select } from "../components/ui/input";
import { DocRowSkeleton } from "../components/doc-row";
import { formatDate, formatExact } from "../lib/format";
import { useApi } from "../shared/api/context";
import type { ActorKind, AuditEntry } from "../shared/api/types";

const PAGE_SIZE = 20;
export const AUDIT_ACTIONS = [
  "document.created",
  "document.updated",
  "document.deleted",
  "document.restored",
  "document.purged",
  "document.analyzed",
  "category.created",
  "category.merged",
  "category.renamed",
  "category.reviewed",
  "category.deleted",
  "document.converted",
  "document.version_restored",
  "document.retried",
  "document.reanalyze_requested",
  "account.setup_completed",
  "account.login_locked",
  "change_set.reverted",
  "galaxy.relayout",
  "paper.fetched",
  "paper.merged",
  "paper.metadata_only",
  "account.requested",
  "account.approved",
  "account.rejected",
  "settings.changed",
] as const;
const ACTOR_KINDS: ActorKind[] = ["user", "ai", "system"];
const ACTOR_STYLE: Record<ActorKind, { icon: LucideIcon; cls: string }> = {
  user: { icon: User, cls: "bg-bg3 text-t2" },
  ai: { icon: Bot, cls: "bg-accent-soft text-accent-text" },
  system: { icon: Cog, cls: "bg-warning-soft text-warning" },
};

/** 계약의 action 코드(`document.created`)를 언어 파일 키(`document_created`)로 바꾼다 */
export function actionKey(action: string): string {
  return `audit.actions.${action.replace(".", "_")}`;
}

function Actor({ entry }: { entry: AuditEntry }) {
  const { t } = useTranslation();
  const { kind, login_id, on_behalf_of } = entry.actor;
  const s = ACTOR_STYLE[kind];
  const Icon = s.icon;
  return (
    <span data-actor={kind} className="flex min-w-0 flex-col gap-0.5">
      <span className="flex items-center gap-1.5">
        <span className={`inline-flex h-5 shrink-0 items-center gap-1 rounded-[var(--radius-xs)] px-1.5 text-[11px] font-medium ${s.cls}`}>
          <Icon className="size-3" aria-hidden />
          {kind === "user" ? (login_id ?? "") : t(`audit.actorKind.${kind}`)}
        </span>
      </span>
      {kind === "ai" && on_behalf_of && <span className="truncate text-xs text-t3">{t("audit.onBehalf", { id: on_behalf_of })}</span>}
    </span>
  );
}

function Target({ entry }: { entry: AuditEntry }) {
  const target = entry.target;
  if (!target || !target.title) return null;
  // 지워졌거나 완전히 사라진 자료는 열 수 없으므로 링크를 걸지 않는다
  const gone = entry.action === "document.deleted" || entry.action === "document.purged";
  if (target.type === "document" && target.id !== null && !gone) {
    return (
      <Link to={`/documents/${target.id}`} className="truncate text-t1 hover:underline">
        {target.title}
      </Link>
    );
  }
  return <span className="truncate text-t2">{target.title}</span>;
}

/** 변경 로그(SC09): 읽기만 된다. 고치거나 지우는 조작은 어디에도 없다. */
export function HistoryPage() {
  const { t, i18n } = useTranslation();
  const api = useApi();
  const [actor, setActor] = useState<ActorKind | "">("");
  const [action, setAction] = useState("");
  const [docText, setDocText] = useState("");
  const [loginId, setLoginId] = useState("");
  const docId = /^\d+$/.test(docText.trim()) ? Number(docText.trim()) : undefined;

  const [rows, setRows] = useState<AuditEntry[]>([]);
  const [cursor, setCursor] = useState<string | null>(null);
  const [phase, setPhase] = useState<"loading" | "ready" | "error">("loading");
  const [loadingMore, setLoadingMore] = useState(false);

  const query = { actor: actor || undefined, login_id: loginId.trim() || undefined, action: action || undefined, document_id: docId, limit: PAGE_SIZE };

  useEffect(() => {
    let alive = true;
    setPhase("loading");
    api
      .listAudit({ actor: actor || undefined, login_id: loginId.trim() || undefined, action: action || undefined, document_id: docId, limit: PAGE_SIZE })
      .then((r) => {
        if (!alive) return;
        setRows(r.items);
        setCursor(r.next_cursor);
        setPhase("ready");
      })
      .catch(() => alive && setPhase("error"));
    return () => {
      alive = false;
    };
  }, [api, actor, loginId, action, docId]);

  const more = async () => {
    if (!cursor) return;
    setLoadingMore(true);
    try {
      const r = await api.listAudit({ ...query, cursor });
      setRows((prev) => [...prev, ...r.items]);
      setCursor(r.next_cursor);
    } catch {
      setPhase("error");
    } finally {
      setLoadingMore(false);
    }
  };

  const filtered = !!(actor || loginId || action || docText);

  return (
    <div className="mx-auto max-w-[1100px] space-y-4 p-6">
      <header>
        <h1 className="text-2xl font-[650] leading-8 text-t1">{t("audit.title")}</h1>
        <p className="mt-1 text-sm text-t3">{t("audit.help")}</p>
        <Link to="/changes" className="mt-1 inline-block text-[13px] text-accent-text underline">
          {t("audit.toChanges")}
        </Link>
      </header>

      <div className="flex flex-wrap items-end gap-3">
        <div>
          <Label htmlFor="audit-actor">{t("audit.filterActor")}</Label>
          <Select id="audit-actor" value={actor} onChange={(e) => setActor(e.target.value as ActorKind | "")}>
            <option value="">{t("audit.all")}</option>
            {ACTOR_KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`audit.actorKind.${k}`)}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="audit-login">{t("audit.filterLoginId")}</Label>
          <Input id="audit-login" value={loginId} onChange={(e) => setLoginId(e.target.value)} className="w-32 font-mono" />
        </div>
        <div>
          <Label htmlFor="audit-action">{t("audit.filterAction")}</Label>
          <Select id="audit-action" value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">{t("audit.all")}</option>
            {AUDIT_ACTIONS.map((a) => (
              <option key={a} value={a}>
                {t(actionKey(a))}
              </option>
            ))}
          </Select>
        </div>
        <div>
          <Label htmlFor="audit-doc">{t("audit.filterDocument")}</Label>
          <Input id="audit-doc" inputMode="numeric" value={docText} onChange={(e) => setDocText(e.target.value)} className="w-28" />
        </div>
        {filtered && (
          <Button
            variant="ghost"
            size="md"
            onClick={() => {
              setActor("");
              setLoginId("");
              setAction("");
              setDocText("");
            }}
          >
            {t("audit.clearFilters")}
          </Button>
        )}
      </div>

      {phase === "loading" ? (
        <DocRowSkeleton />
      ) : phase === "error" && rows.length === 0 ? (
        <p role="alert" className="py-6 text-center text-sm text-danger">
          {t("common.loadFailed")}
        </p>
      ) : rows.length === 0 ? (
        <div className="flex flex-col items-center gap-1 py-16 text-center">
          <History className="size-8 text-t3" aria-hidden />
          <p className="text-base font-semibold text-t1">{t("audit.empty")}</p>
          <p className="text-sm text-t3">{t("audit.emptyHelp")}</p>
        </div>
      ) : (
        <ol aria-label={t("audit.listLabel")} className="divide-y divide-line-subtle rounded-[var(--radius-md)] border border-line-subtle bg-bg2">
          {rows.map((e) => (
            <li key={e.id} data-action={e.action} className="grid grid-cols-[130px_200px_minmax(0,1fr)] items-center gap-4 px-4 py-2 text-[13px]">
              <time dateTime={e.at} title={formatExact(e.at, i18n.language)} className="font-mono text-xs text-t3">
                {formatDate(e.at, i18n.language)}
              </time>
              <Actor entry={e} />
              <span className="flex min-w-0 items-center gap-2">
                <span className="shrink-0 text-t2">{t(actionKey(e.action), { defaultValue: e.action })}</span>
                <Target entry={e} />
              </span>
            </li>
          ))}
        </ol>
      )}

      {phase !== "loading" && cursor && (
        <div className="flex justify-center">
          <Button variant="secondary" loading={loadingMore} onClick={() => void more()}>
            {t("audit.more")}
          </Button>
        </div>
      )}
    </div>
  );
}
