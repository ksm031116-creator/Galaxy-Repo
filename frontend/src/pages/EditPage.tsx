import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useBlocker, useNavigate, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { FileQuestion, Lock, LockOpen } from "lucide-react";
import { Button } from "../components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "../components/ui/dialog";
import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "../components/ui/dialog";
import { FieldError, Input, Label, Select, Textarea } from "../components/ui/input";
import { Skeleton } from "../components/ui/misc";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import { Markdown } from "../components/markdown";
import { ApiError } from "../shared/api/client";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey, isNetworkError } from "../shared/api/errors";
import { useLoad } from "../shared/hooks";
import type { Category, DocumentDetail, DocumentPatch, Locks } from "../shared/api/types";
import { buttonVariants } from "../components/ui/button";

type FieldKey = "title" | "summary" | "keywords" | "category" | "body";

interface Form {
  title: string;
  summary: string;
  keywords: string;
  categoryId: number;
  body: string;
}

function formOf(d: DocumentDetail): Form {
  return { title: d.title, summary: d.summary ?? "", keywords: d.keywords.join(", "), categoryId: d.category?.id ?? 0, body: d.body_markdown };
}

function parseKeywords(s: string): string[] {
  return s.split(",").map((k) => k.trim()).filter(Boolean);
}

/** 바뀐 항목만 모아 PATCH 본문을 만든다. `unlock` 에 든 항목은 AI에게 다시 맡긴다. */
function buildPatch(base: DocumentDetail, f: Form, unlock: Set<keyof Locks>): DocumentPatch {
  const b = formOf(base);
  const patch: DocumentPatch = { row_version: base.row_version };
  if (f.title !== b.title) patch.title = f.title;
  if (f.summary !== b.summary) patch.summary = f.summary;
  if (f.keywords !== b.keywords) patch.keywords = parseKeywords(f.keywords);
  if (f.categoryId !== b.categoryId) patch.category_id = f.categoryId;
  if (f.body !== b.body) patch.body_markdown = f.body;
  if (unlock.size) patch.locks = Object.fromEntries([...unlock].map((k) => [k, false]));
  return patch;
}

/** 자료 편집(SC06) */
export function EditPage() {
  const { t } = useTranslation();
  const api = useApi();
  const id = Number(useParams().id);
  const doc = useLoad(() => api.getDocument(id), [api, id]);
  const categories = useLoad(() => api.listCategories(), [api]);

  if (doc.loading && !doc.data) {
    return (
      <div className="mx-auto max-w-[1100px] space-y-3 p-6" aria-busy>
        <Skeleton className="h-8 w-1/2" />
        <Skeleton className="h-64" />
      </div>
    );
  }
  if (doc.error || !doc.data) {
    return (
      <div className="flex flex-col items-center gap-2 p-16 text-center" role="alert">
        <FileQuestion className="size-8 text-t3" aria-hidden />
        <h1 className="text-base font-semibold text-t1">{t("doc.notFound")}</h1>
        <p className="text-sm text-t3">{t("doc.notFoundHelp")}</p>
        <Button asChild variant="primary" className="mt-2">
          <Link to="/">{t("nav.goHome")}</Link>
        </Button>
      </div>
    );
  }
  return <EditForm initial={doc.data} categories={categories.data?.items ?? []} />;
}

const FIELD_LABEL: Record<FieldKey, string> = {
  title: "edit.conflict.field.title",
  summary: "edit.conflict.field.summary",
  keywords: "edit.conflict.field.keywords",
  category: "edit.conflict.field.category",
  body: "edit.conflict.field.body",
};

function EditForm({ initial, categories }: { initial: DocumentDetail; categories: Category[] }) {
  const { t } = useTranslation();
  const api = useApi();
  const navigate = useNavigate();
  const [base, setBase] = useState(initial);
  const [form, setForm] = useState<Form>(() => formOf(initial));
  const [unlock, setUnlock] = useState<Set<keyof Locks>>(new Set());
  const [preview, setPreview] = useState<"edit" | "preview">("edit");
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [conflict, setConflict] = useState<DocumentDetail | null>(null);

  const patch = useMemo(() => buildPatch(base, form, unlock), [base, form, unlock]);
  const dirty = Object.keys(patch).length > 1; // row_version 외에 바뀐 것이 있다
  const titleEmpty = form.title.trim() === "";

  // 저장 안 한 채 나가려 하면 묻는다(화면 안 이동 + 브라우저 닫기)
  const savedRef = useRef(false);
  const blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && !savedRef.current && currentLocation.pathname !== nextLocation.pathname);
  useEffect(() => {
    if (!dirty || saved) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, saved]);

  const set = <K extends keyof Form>(k: K, v: Form[K]) => setForm((f) => ({ ...f, [k]: v }));

  const save = async (override?: DocumentPatch) => {
    if (titleEmpty) {
      setError("edit.titleRequired");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.updateDocument(base.id, override ?? patch);
      savedRef.current = true; // 저장한 뒤의 이동은 이탈 확인을 거치지 않는다
      setSaved(true);
      toast.success(t("edit.saved"));
      navigate(`/documents/${base.id}`);
    } catch (e) {
      if (e instanceof ApiError && e.code === "document.conflict" && e.detail?.current) {
        setConflict(e.detail.current as DocumentDetail);
      } else {
        setError(isNetworkError(e) ? "errors.network" : errorKey(codeOf(e)));
      }
    } finally {
      setSaving(false);
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (dirty && !saving) void save();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const lockedField = (key: keyof Locks, label: string, dirtyField: boolean) => {
    if (!base.locks[key]) return <span className="text-xs text-t3">{t("edit.unlocked")}</span>;
    const released = unlock.has(key);
    return (
      <span className="flex items-center gap-2 text-xs">
        <span className="inline-flex items-center gap-1 text-accent-text">
          {released ? <LockOpen className="size-3" aria-hidden /> : <Lock className="size-3" aria-hidden />}
          {released ? t("edit.unlocked") : t("edit.locked")}
        </span>
        <button
          type="button"
          disabled={dirtyField}
          aria-pressed={released}
          onClick={() =>
            setUnlock((s) => {
              const n = new Set(s);
              if (n.has(key)) n.delete(key);
              else n.add(key);
              return n;
            })
          }
          className="rounded-[var(--radius-xs)] text-t2 underline hover:text-t1 disabled:cursor-not-allowed disabled:opacity-45"
        >
          {label}
        </button>
      </span>
    );
  };

  const fieldText = (d: DocumentDetail, f: FieldKey): string =>
    ({
      title: d.title,
      summary: d.summary ?? "",
      keywords: d.keywords.join(", "),
      category: d.category?.path.map((p) => p.name).join(" > ") ?? "",
      body: d.body_markdown,
    })[f];

  const mineText = (f: FieldKey): string => {
    const m: Record<FieldKey, string> = {
      title: form.title,
      summary: form.summary,
      keywords: form.keywords,
      category: categories.find((c) => c.id === form.categoryId)?.name ?? "",
      body: form.body,
    };
    return m[f];
  };

  const changedFields: FieldKey[] = (["title", "summary", "keywords", "category", "body"] as const).filter((f) => {
    const p = patch;
    return ({ title: p.title !== undefined, summary: p.summary !== undefined, keywords: p.keywords !== undefined, category: p.category_id !== undefined, body: p.body_markdown !== undefined })[f];
  });

  return (
    <div className="mx-auto max-w-[1100px] p-6 pb-24">
      <h1 className="mb-4 text-2xl font-[650] leading-8 text-t1">{t("edit.title")}</h1>
      <div className="grid grid-cols-[minmax(0,1fr)_320px] gap-8">
        <div className="min-w-0 space-y-4">
          <div>
            <div className="flex items-center justify-between">
              <Label htmlFor="edit-title">{t("edit.titleLabel")}</Label>
              {lockedField("title", t("edit.unlockTitle"), form.title !== base.title)}
            </div>
            <Input id="edit-title" value={form.title} invalid={titleEmpty} onChange={(e) => set("title", e.target.value)} aria-describedby={titleEmpty ? "title-error" : undefined} />
            {titleEmpty && <FieldError id="title-error">{t("edit.titleRequired")}</FieldError>}
          </div>
          <div>
            <div className="mb-1 flex items-center justify-between">
              <Label htmlFor="edit-body" className="mb-0">
                {t("edit.bodyLabel")}
              </Label>
              <Tabs value={preview} onValueChange={(v) => setPreview(v as "edit" | "preview")}>
                <TabsList className="h-7 gap-3 border-none">
                  <TabsTrigger value="edit" className="h-7">{t("edit.edit")}</TabsTrigger>
                  <TabsTrigger value="preview" className="h-7">{t("edit.preview")}</TabsTrigger>
                </TabsList>
              </Tabs>
            </div>
            {preview === "edit" ? (
              <Textarea id="edit-body" value={form.body} onChange={(e) => set("body", e.target.value)} rows={22} className="font-mono text-[13px] leading-6" />
            ) : (
              <div className="min-h-64 rounded-[var(--radius-sm)] border border-line bg-bg2 p-4">
                <Markdown>{form.body}</Markdown>
              </div>
            )}
          </div>
        </div>

        <aside className="space-y-4">
          <div>
            <div className="flex items-center justify-between">
              <Label htmlFor="edit-category">{t("edit.categoryLabel")}</Label>
              {lockedField("category", t("edit.unlockCategory"), form.categoryId !== (base.category?.id ?? 0))}
            </div>
            <Select id="edit-category" value={form.categoryId} onChange={(e) => set("categoryId", Number(e.target.value))}>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {"  ".repeat(Math.max(0, c.depth - 1))}
                  {c.name}
                </option>
              ))}
            </Select>
          </div>
          <div>
            <div className="flex items-center justify-between">
              <Label htmlFor="edit-summary">{t("edit.summaryLabel")}</Label>
              {lockedField("summary", t("edit.unlockSummary"), form.summary !== (base.summary ?? ""))}
            </div>
            <Textarea id="edit-summary" value={form.summary} rows={5} onChange={(e) => set("summary", e.target.value)} />
          </div>
          <div>
            <Label htmlFor="edit-keywords">{t("edit.keywordsLabel")}</Label>
            <Input id="edit-keywords" value={form.keywords} onChange={(e) => set("keywords", e.target.value)} />
          </div>
          <p className="text-xs text-t3">{t("edit.lockHelp")}</p>
        </aside>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-line bg-bg1 py-3" style={{ left: "var(--sidebar-w)" }}>
        <div className="mx-auto flex max-w-[1100px] items-center gap-3 px-6">
          {dirty && (
            <span className="flex items-center gap-2 text-[13px] text-warning">
              <span className="size-2 rounded-full bg-warning" aria-hidden />
              {t("edit.unsaved")}
            </span>
          )}
          {error && <FieldError>{t(error)}</FieldError>}
          <span className="ml-auto flex gap-2">
            <Button variant="ghost" onClick={() => navigate(`/documents/${base.id}`)}>
              {t("common.cancel")}
            </Button>
            <Button variant="primary" loading={saving} disabled={!dirty || titleEmpty} onClick={() => void save()}>
              {t("common.save")}
            </Button>
          </span>
        </div>
      </div>

      <Dialog open={!!conflict} onOpenChange={(o) => !o && setConflict(null)}>
        <DialogContent wide>
          <DialogTitle>{t("edit.conflict.title")}</DialogTitle>
          <DialogDescription>{t("edit.conflict.help")}</DialogDescription>
          {conflict && (
            <div className="mt-4 space-y-3">
              {changedFields.map((f) => (
                <div key={f} className="rounded-[var(--radius-sm)] border border-line-subtle p-2">
                  <p className="mb-1 text-xs font-medium text-t3">{t(FIELD_LABEL[f])}</p>
                  <div className="grid grid-cols-2 gap-2 text-[13px]">
                    <div>
                      <p className="text-xs text-accent-text">{t("edit.conflict.mine")}</p>
                      <p className="break-anywhere line-clamp-4 text-t1">{mineText(f) || t("edit.conflict.empty")}</p>
                    </div>
                    <div>
                      <p className="text-xs text-warning">{t("edit.conflict.theirs")}</p>
                      <p className="break-anywhere line-clamp-4 text-t1">{fieldText(conflict, f) || t("edit.conflict.empty")}</p>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
          <DialogFooter>
            <Button
              variant="secondary"
              onClick={() => {
                if (!conflict) return;
                setBase(conflict);
                setForm(formOf(conflict));
                setUnlock(new Set());
                setConflict(null);
              }}
            >
              {t("edit.conflict.useTheirs")}
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                if (!conflict) return;
                const next = buildPatch({ ...base, row_version: conflict.row_version }, form, unlock);
                setConflict(null);
                void save(next);
              }}
            >
              {t("edit.conflict.useMine")}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <AlertDialog open={blocker.state === "blocked"}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("edit.leaveTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("edit.leaveBody")}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus onClick={() => blocker.reset?.()}>
              {t("edit.stay")}
            </AlertDialogCancel>
            <button type="button" className={buttonVariants({ variant: "danger-solid" })} onClick={() => blocker.proceed?.()}>
              {t("edit.leave")}
            </button>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
