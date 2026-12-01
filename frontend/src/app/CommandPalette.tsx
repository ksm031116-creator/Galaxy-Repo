import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { FileText, Folder, GitBranch, Home, Link2, Moon, Orbit, Search, Sparkles, StickyNote } from "lucide-react";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "../components/ui/dialog";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "../components/ui/misc";
import { Kbd } from "../components/ui/tooltip";
import { CategoryMarker } from "../components/badges";
import { useApi } from "../shared/api/context";
import type { Category, DocumentSummary } from "../shared/api/types";
import { toggleTheme } from "./theme";

/** Ctrl/Cmd+K 명령 팔레트. 입력이 있으면 맨 위에 "AI에게 묻기" 항목이 나온다. */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [recent, setRecent] = useState<DocumentSummary[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    let alive = true;
    api.listDocuments({ limit: 5 }).then((r) => alive && setRecent(r.items)).catch(() => undefined);
    api.listCategories().then((r) => alive && setCategories(r.items.filter((c) => c.document_count > 0))).catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [open, api]);

  const go = (to: string) => {
    onOpenChange(false);
    navigate(to);
  };
  const q = query.trim();

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="top-[20%] w-[min(640px,calc(100vw-32px))] -translate-y-0 p-0">
        <DialogTitle className="sr-only">{t("palette.title")}</DialogTitle>
        <DialogDescription className="sr-only">{t("palette.placeholder")}</DialogDescription>
        <Command loop>
          <CommandInput
            value={query}
            onValueChange={setQuery}
            placeholder={t("palette.placeholder")}
            aria-label={t("palette.title")}
            onKeyDown={(e) => {
              // 한글 입력기 조합 중의 Enter 는 항목 선택으로 보지 않는다
              if (e.nativeEvent.isComposing) e.stopPropagation();
            }}
          />
          <CommandList>
            <CommandEmpty className="px-2 py-6 text-center text-sm text-t3">{t("palette.empty")}</CommandEmpty>
            {q && (
              <CommandGroup>
                <CommandItem forceMount value={`ask ${q}`} onSelect={() => go(`/search?q=${encodeURIComponent(q)}&ask=1`)}>
                  <Sparkles className="size-4 text-accent-text" aria-hidden />
                  {t("palette.askAi", { query: q })}
                </CommandItem>
              </CommandGroup>
            )}
            <CommandGroup heading={t("palette.groupGo")}>
              <CommandItem onSelect={() => go("/")}>
                <Home className="size-4" aria-hidden />
                {t("nav.home")}
                <span className="ml-auto flex gap-1"><Kbd>G</Kbd><Kbd>H</Kbd></span>
              </CommandItem>
              <CommandItem onSelect={() => go("/search")}>
                <Search className="size-4" aria-hidden />
                {t("nav.search")}
                <span className="ml-auto flex gap-1"><Kbd>G</Kbd><Kbd>S</Kbd></span>
              </CommandItem>
              <CommandItem onSelect={() => go("/galaxy")}>
                <Orbit className="size-4" aria-hidden />
                {t("nav.galaxy")}
                <span className="ml-auto flex gap-1"><Kbd>G</Kbd><Kbd>G</Kbd></span>
              </CommandItem>
              <CommandItem onSelect={() => go("/yggdrasil")}>
                <GitBranch className="size-4" aria-hidden />
                {t("nav.yggdrasil")}
              </CommandItem>
            </CommandGroup>
            <CommandGroup heading={t("palette.groupActions")}>
              <CommandItem onSelect={() => go("/?add=memo")}>
                <StickyNote className="size-4" aria-hidden />
                {t("palette.newMemo")}
                <Kbd className="ml-auto">N</Kbd>
              </CommandItem>
              <CommandItem onSelect={() => go("/?add=url")}>
                <Link2 className="size-4" aria-hidden />
                {t("palette.addUrl")}
                <Kbd className="ml-auto">U</Kbd>
              </CommandItem>
              <CommandItem
                onSelect={() => {
                  toggleTheme();
                  onOpenChange(false);
                }}
              >
                <Moon className="size-4" aria-hidden />
                {t("palette.toggleTheme")}
              </CommandItem>
            </CommandGroup>
            {recent.length > 0 && (
              <CommandGroup heading={t("palette.groupRecent")}>
                {recent.map((d) => (
                  <CommandItem key={d.id} value={`doc ${d.id} ${d.title}`} onSelect={() => go(`/documents/${d.id}`)}>
                    <FileText className="size-4" aria-hidden />
                    <span className="truncate">{d.title}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
            {categories.length > 0 && (
              <CommandGroup heading={t("palette.groupCategories")}>
                {categories.map((c) => (
                  <CommandItem key={c.id} value={`category ${c.id} ${c.name}`} onSelect={() => go(`/?category=${c.id}`)}>
                    <Folder className="size-4 text-t3" aria-hidden />
                    <CategoryMarker colorIndex={c.color_index} />
                    <span className="truncate">{c.name}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            )}
          </CommandList>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
