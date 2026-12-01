import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { FolderTree, Inbox, MousePointerClick, Trash2 } from "lucide-react";
import { Button } from "../components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogTitle,
} from "../components/ui/dialog";
import { CategoryMarker } from "../components/badges";
import { DocRow, DocRowSkeleton } from "../components/doc-row";
import { CategoryTree } from "../features/categories/CategoryTree";
import { breadcrumb, buildTree } from "../features/categories/tree";
import { isOwner, useSession } from "../app/session";
import { useApi } from "../shared/api/context";
import { codeOf, errorKey } from "../shared/api/errors";
import { useLoad } from "../shared/hooks";

function ancestorIds(items: { id: number; parent_id: number | null }[], id: number): number[] {
  const byId = new Map(items.map((c) => [c.id, c]));
  const out: number[] = [];
  for (let c = byId.get(id); c && c.parent_id !== null && !out.includes(c.parent_id); c = byId.get(c.parent_id)) out.push(c.parent_id);
  return out;
}

/** 카테고리(SC08): 나무로 보고, 고른 카테고리의 자료를 나열한다 */
export function CategoriesPage() {
  const { t } = useTranslation();
  const api = useApi();
  const { session } = useSession();
  const owner = isOwner(session);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [params, setParams] = useSearchParams();
  const selectedParam = params.get("selected");
  const selectedId = selectedParam && Number.isFinite(Number(selectedParam)) ? Number(selectedParam) : null;
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const withDescendants = params.get("sub") === "1";

  const categories = useLoad(() => api.listCategories(), [api]);
  const items = useMemo(() => categories.data?.items ?? [], [categories.data]);
  const roots = useMemo(() => buildTree(items), [items]);
  const selected = items.find((c) => c.id === selectedId) ?? null;
  const node = useMemo(() => {
    const find = (list: typeof roots): (typeof roots)[number] | null => {
      for (const n of list) {
        if (n.category.id === selectedId) return n;
        const hit = find(n.children);
        if (hit) return hit;
      }
      return null;
    };
    return find(roots);
  }, [roots, selectedId]);

  // 고른 카테고리의 윗단계는 펼쳐서 보여 준다
  useEffect(() => {
    if (selectedId === null || items.length === 0) return;
    setExpanded((prev) => new Set([...prev, ...ancestorIds(items, selectedId)]));
  }, [selectedId, items]);

  const docs = useLoad(
    () => (selected ? api.listDocuments({ category_id: selected.id, include_descendants: withDescendants || undefined, limit: 50 }) : Promise.resolve(null)),
    [api, selected?.id, withDescendants],
  );

  // 고른 카테고리와 아래에 자료가 하나도 없을 때만 소유자에게 지우기를 보인다(미분류는 지울 수 없다)
  const descendantCount = (n: typeof node): number => (n ? n.children.reduce((s, c) => s + 1 + descendantCount(c), 0) : 0);
  const canDelete = owner && !!selected && !!node && !selected.is_uncategorized && node.total === 0;

  const removeCategory = async () => {
    if (!selected) return;
    setDeleting(true);
    try {
      await api.deleteCategory(selected.id);
      setConfirmDelete(false);
      toast.success(t("catpage.deleted"));
      const next = new URLSearchParams(params);
      next.delete("selected");
      setParams(next);
      await categories.reload();
    } catch (e) {
      setConfirmDelete(false);
      toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
      await categories.reload();
    } finally {
      setDeleting(false);
    }
  };

  const toggle = (id: number) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const select = (id: number) => {
    const next = new URLSearchParams(params);
    next.set("selected", String(id));
    setParams(next);
  };

  return (
    <div className="mx-auto max-w-[1100px] p-6">
      <h1 className="mb-4 text-2xl font-[650] leading-8 text-t1">{t("catpage.title")}</h1>
      <div className="grid grid-cols-[360px_minmax(0,1fr)] gap-6">
        <section aria-label={t("catpage.treeLabel")} className="rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-2">
          {categories.loading && !categories.data ? (
            <DocRowSkeleton />
          ) : categories.error && !categories.data ? (
            <p role="alert" className="p-4 text-center text-sm text-danger">
              {t("common.loadFailed")}
            </p>
          ) : roots.length === 0 ? (
            <div className="flex flex-col items-center gap-1 p-8 text-center">
              <FolderTree className="size-8 text-t3" aria-hidden />
              <p className="text-base font-semibold text-t1">{t("catpage.noCategories")}</p>
              <p className="text-sm text-t3">{t("catpage.noCategoriesHelp")}</p>
            </div>
          ) : (
            <CategoryTree roots={roots} selectedId={selectedId} expanded={expanded} onToggle={toggle} onSelect={select} />
          )}
        </section>

        <section aria-live="polite" className="min-w-0">
          {!selected || !node ? (
            <div className="flex flex-col items-center gap-1 py-16 text-center">
              <MousePointerClick className="size-8 text-t3" aria-hidden />
              <p className="text-sm text-t3">{t("catpage.selectPrompt")}</p>
            </div>
          ) : (
            <>
              <header className="mb-3 space-y-1">
                <p aria-label={t("catpage.pathLabel")} className="flex items-center gap-1.5 text-[13px] text-t2" data-testid="breadcrumb">
                  <CategoryMarker colorIndex={selected.color_index} />
                  {breadcrumb(items, selected.id).join(" > ")}
                </p>
                <h2 className="text-base font-semibold leading-6 text-t1">{t("catpage.docsOf", { name: selected.name })}</h2>
                {selected.description && <p className="text-sm text-t3">{selected.description}</p>}
                {canDelete && (
                  <Button size="sm" variant="danger" loading={deleting} onClick={() => setConfirmDelete(true)}>
                    <Trash2 className="size-3.5" aria-hidden />
                    {t("catpage.delete")}
                  </Button>
                )}
                {node.total !== selected.document_count && (
                  <label className="flex w-fit items-center gap-2 text-[13px] text-t2">
                    <input
                      type="checkbox"
                      checked={withDescendants}
                      onChange={(e) => {
                        const next = new URLSearchParams(params);
                        if (e.target.checked) next.set("sub", "1");
                        else next.delete("sub");
                        setParams(next);
                      }}
                    />
                    {t("catpage.includeDescendants", { count: node.total })}
                  </label>
                )}
              </header>
              {docs.loading && !docs.data ? (
                <DocRowSkeleton />
              ) : docs.error && !docs.data ? (
                <p role="alert" className="py-6 text-center text-sm text-danger">
                  {t("common.loadFailed")}
                </p>
              ) : (docs.data?.items.length ?? 0) === 0 ? (
                <div className="flex flex-col items-center gap-1 py-12 text-center">
                  <Inbox className="size-8 text-t3" aria-hidden />
                  <p className="text-base font-semibold text-t1">{t("catpage.empty")}</p>
                </div>
              ) : (
                <ul aria-label={t("catpage.docsOf", { name: selected.name })} className="space-y-0.5">
                  {docs.data!.items.map((d) => (
                    <DocRow key={d.id} doc={d} />
                  ))}
                </ul>
              )}
            </>
          )}
        </section>
      </div>

      <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
        <AlertDialogContent>
          <AlertDialogTitle>{t("catpage.deleteTitle")}</AlertDialogTitle>
          <AlertDialogDescription>{t("catpage.deleteBody", { name: selected?.name ?? "", count: descendantCount(node) })}</AlertDialogDescription>
          <div className="mt-6 flex justify-end gap-2">
            <AlertDialogCancel autoFocus>{t("common.cancel")}</AlertDialogCancel>
            <AlertDialogAction
              onClick={(e) => {
                e.preventDefault();
                void removeCategory();
              }}
            >
              {t("catpage.deleteConfirm")}
            </AlertDialogAction>
          </div>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
