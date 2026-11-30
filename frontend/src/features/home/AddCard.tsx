import { useEffect, useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "../../components/ui/button";
import { FieldError, Input, Label, Textarea } from "../../components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui/tabs";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey, isNetworkError } from "../../shared/api/errors";

/** 기사 주소(URL)와 메모를 넣는 카드. 입력 오류는 입력창 아래에 아이콘과 글자로 보여 준다. */
export function AddCard({ initialTab, onAdded }: { initialTab: "url" | "memo" | "paper"; onAdded: () => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const [tab, setTab] = useState<"url" | "memo" | "paper">(initialTab);
  const [url, setUrl] = useState("");
  const [paperUrl, setPaperUrl] = useState("");
  const [memoTitle, setMemoTitle] = useState("");
  const [memo, setMemo] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const urlRef = useRef<HTMLInputElement>(null);
  const memoRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);
  // n / u 단축키로 들어오면 바로 입력할 수 있게 초점을 준다
  useEffect(() => {
    if (new URLSearchParams(window.location.search).get("add")) (tab === "url" ? urlRef : memoRef).current?.focus();
  }, [tab, initialTab]);

  const fail = (e: unknown) => setError(isNetworkError(e) ? "errors.network" : errorKey(codeOf(e)));

  const submitUrl = async (ev: FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.addUrl(url.trim());
      setUrl("");
      toast.success(t("home.add.urlAdded"));
      onAdded();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const submitPaper = async (ev: FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.addPaper(paperUrl.trim());
      setPaperUrl("");
      toast.success(t("home.add.paperAdded"));
      onAdded();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const submitMemo = async (ev: FormEvent) => {
    ev.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.addMemo({ title: memoTitle.trim() || undefined, text: memo });
      setMemo("");
      setMemoTitle("");
      toast.success(t("home.add.memoAdded"));
      onAdded();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label={t("home.add.title")} className="rounded-[var(--radius-md)] border border-line-subtle bg-bg2 p-4">
      <h2 className="mb-2 text-base font-semibold leading-6 text-t1">{t("home.add.title")}</h2>
      <Tabs
        value={tab}
        onValueChange={(v) => {
          setTab(v as "url" | "memo" | "paper");
          setError(null);
        }}
      >
        <TabsList>
          <TabsTrigger value="url">{t("home.add.tabUrl")}</TabsTrigger>
          <TabsTrigger value="memo">{t("home.add.tabMemo")}</TabsTrigger>
          <TabsTrigger value="paper">{t("home.add.tabPaper")}</TabsTrigger>
        </TabsList>
        <TabsContent value="url" className="pt-3">
          <form onSubmit={submitUrl} noValidate>
            <Label htmlFor="add-url">{t("home.add.urlLabel")}</Label>
            <div className="flex gap-2">
              <Input
                id="add-url"
                ref={urlRef}
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder={t("home.add.urlPlaceholder")}
                invalid={!!error}
                aria-describedby={error ? "add-error" : undefined}
                className="font-mono"
              />
              <Button type="submit" variant="primary" loading={busy} disabled={!url.trim()}>
                {t("home.add.urlSubmit")}
              </Button>
            </div>
            {error && <FieldError id="add-error">{t(error)}</FieldError>}
          </form>
        </TabsContent>
        <TabsContent value="paper" className="pt-3">
          <form onSubmit={submitPaper} noValidate>
            <Label htmlFor="add-paper">{t("home.add.paperLabel")}</Label>
            <div className="flex gap-2">
              <Input
                id="add-paper"
                value={paperUrl}
                onChange={(e) => setPaperUrl(e.target.value)}
                placeholder={t("home.add.paperPlaceholder")}
                invalid={!!error}
                aria-describedby={error ? "add-error" : undefined}
                className="font-mono"
              />
              <Button type="submit" variant="primary" loading={busy} disabled={!paperUrl.trim()}>
                {t("home.add.paperSubmit")}
              </Button>
            </div>
            <p className="mt-1 text-xs text-t3">{t("home.add.paperHelp")}</p>
            {error && <FieldError id="add-error">{t(error)}</FieldError>}
          </form>
        </TabsContent>
        <TabsContent value="memo" className="pt-3">
          <form onSubmit={submitMemo} noValidate className="space-y-2">
            <div>
              <Label htmlFor="memo-title">{t("home.add.memoTitleLabel")}</Label>
              <Input id="memo-title" value={memoTitle} onChange={(e) => setMemoTitle(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="memo-text">{t("home.add.memoLabel")}</Label>
              <Textarea
                id="memo-text"
                ref={memoRef}
                value={memo}
                onChange={(e) => setMemo(e.target.value)}
                placeholder={t("home.add.memoPlaceholder")}
                invalid={!!error}
                aria-describedby={error ? "add-error" : undefined}
                rows={3}
              />
              {error && <FieldError id="add-error">{t(error)}</FieldError>}
            </div>
            <Button type="submit" variant="primary" loading={busy}>
              {t("home.add.memoSubmit")}
            </Button>
          </form>
        </TabsContent>
      </Tabs>
    </section>
  );
}
