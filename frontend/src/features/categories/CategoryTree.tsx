import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { useTranslation } from "react-i18next";
import { ChevronDown, ChevronRight } from "lucide-react";
import { CategoryMarker } from "../../components/badges";
import { cn } from "../../lib/utils";
import { visibleNodes, type TreeNode } from "./tree";

interface Props {
  roots: TreeNode[];
  selectedId: number | null;
  expanded: Set<number>;
  onToggle: (id: number) => void;
  onSelect: (id: number) => void;
}

/** 카테고리 나무. 화살표 키로 이동·펼치기·접기, Enter 로 고른다(WAI-ARIA tree 방식). */
export function CategoryTree({ roots, selectedId, expanded, onToggle, onSelect }: Props) {
  const { t } = useTranslation();
  const rows = useMemo(() => visibleNodes(roots, expanded), [roots, expanded]);
  const [focusId, setFocusId] = useState<number | null>(null);
  const refs = useRef(new Map<number, HTMLLIElement>());
  const wantFocus = useRef(false);

  // 눈에 보이는 항목 중 하나만 Tab 으로 닿는다(고른 것, 없으면 맨 위)
  const tabStop = rows.find((r) => r.category.id === focusId) ? focusId : rows.find((r) => r.category.id === selectedId) ? selectedId : (rows[0]?.category.id ?? null);

  useEffect(() => {
    if (wantFocus.current && focusId !== null) {
      refs.current.get(focusId)?.focus();
      wantFocus.current = false;
    }
  }, [focusId, rows]);

  const moveTo = (id: number | undefined) => {
    if (id === undefined) return;
    wantFocus.current = true;
    setFocusId(id);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLElement>, node: TreeNode) => {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const i = rows.indexOf(node);
    const id = node.category.id;
    const open = expanded.has(id);
    switch (e.key) {
      case "ArrowDown":
        moveTo(rows[i + 1]?.category.id);
        break;
      case "ArrowUp":
        moveTo(rows[i - 1]?.category.id);
        break;
      case "Home":
        moveTo(rows[0]?.category.id);
        break;
      case "End":
        moveTo(rows[rows.length - 1]?.category.id);
        break;
      case "ArrowRight":
        if (node.children.length === 0) return;
        if (!open) onToggle(id);
        else moveTo(node.children[0].category.id);
        break;
      case "ArrowLeft":
        if (open && node.children.length > 0) onToggle(id);
        else moveTo([...rows.slice(0, i)].reverse().find((r) => r.level === node.level - 1)?.category.id);
        break;
      case "Enter":
      case " ":
        onSelect(id);
        break;
      default:
        return;
    }
    e.preventDefault();
  };

  return (
    <ul role="tree" aria-label={t("catpage.treeLabel")} className="space-y-0.5">
      {rows.map((node) => {
        const c = node.category;
        const open = expanded.has(c.id);
        const hasChildren = node.children.length > 0;
        const selected = c.id === selectedId;
        return (
          <li
            key={c.id}
            ref={(el) => {
              if (el) refs.current.set(c.id, el);
              else refs.current.delete(c.id);
            }}
            role="treeitem"
            aria-level={node.level}
            aria-selected={selected}
            aria-expanded={hasChildren ? open : undefined}
            tabIndex={c.id === tabStop ? 0 : -1}
            data-category-id={c.id}
            onKeyDown={(e) => {
              if (e.target === e.currentTarget) onKeyDown(e, node);
            }}
            onFocus={(e) => {
              if (e.target === e.currentTarget) setFocusId(c.id);
            }}
            onClick={() => onSelect(c.id)}
            style={{ paddingLeft: 8 + (node.level - 1) * 16 }}
            className={cn(
              "flex h-8 cursor-pointer items-center gap-1.5 rounded-[var(--radius-sm)] pr-2 text-[13px] text-t2 outline-none hover:bg-bg3 focus-visible:outline-2 focus-visible:outline-[var(--focus-ring)]",
              selected && "border-l-2 border-accent bg-accent-soft text-t1",
            )}
          >
            <span
              aria-hidden
              data-testid={`toggle-${c.id}`}
              onClick={(e) => {
                e.stopPropagation();
                if (hasChildren) onToggle(c.id);
              }}
              className={cn("grid size-5 shrink-0 place-items-center rounded-[var(--radius-xs)] text-t3", hasChildren && "hover:bg-bg4 hover:text-t1")}
            >
              {hasChildren ? open ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" /> : null}
            </span>
            <CategoryMarker colorIndex={c.color_index} />
            <span className="min-w-0 flex-1 truncate font-medium">{c.name}</span>
            {c.is_new && (
              <span className="shrink-0 rounded-[var(--radius-xs)] bg-info-soft px-1.5 text-[11px] font-medium leading-4 text-info">{t("catpage.newBadge")}</span>
            )}
            <span className="shrink-0 text-right font-mono text-xs text-t3">
              {t("catpage.count", { count: c.document_count })}
              {node.total !== c.document_count && <span> · {t("catpage.total", { count: node.total })}</span>}
            </span>
          </li>
        );
      })}
    </ul>
  );
}
