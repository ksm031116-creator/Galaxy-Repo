import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { FileUp } from "lucide-react";
import { Button } from "../../components/ui/button";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";

type Outcome = { kind: "ok" | "warn" | "error"; text: string } | null;

/** 자료 보기의 "새 버전 올리기"(FR103): 고친 파일을 같은 자료의 다음 버전으로 올린다. */
export function NewRevision({ documentId, onUploaded }: { documentId: number; onUploaded: () => void | Promise<void> }) {
  const { t } = useTranslation();
  const api = useApi();
  const picker = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState<Outcome>(null);

  const upload = async (file: File) => {
    setBusy(true);
    setOutcome(null);
    try {
      await api.uploadRevision(documentId, file);
      setOutcome({ kind: "ok", text: t("yggdrasil.revision.done") });
      toast.success(t("yggdrasil.revision.done"));
      await onUploaded();
    } catch (e) {
      const code = codeOf(e);
      if (code === "revision.unchanged") setOutcome({ kind: "warn", text: t("yggdrasil.revision.unchanged") });
      else if (code === "document.duplicate") setOutcome({ kind: "error", text: t("yggdrasil.revision.duplicate") });
      else if (code === "upload.too_large") setOutcome({ kind: "error", text: t("yggdrasil.revision.tooLarge") });
      else setOutcome({ kind: "error", text: t(errorKey(code)) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <Button variant="secondary" loading={busy} onClick={() => picker.current?.click()}>
        <FileUp className="size-3.5" aria-hidden />
        {t("yggdrasil.revision.button")}
      </Button>
      <input
        ref={picker}
        type="file"
        hidden
        aria-label={t("yggdrasil.revision.button")}
        data-testid="revision-input"
        onChange={(e) => {
          const f = e.target.files?.[0];
          e.target.value = "";
          if (f) void upload(f);
        }}
      />
      {outcome && (
        <p
          role={outcome.kind === "ok" ? "status" : "alert"}
          data-testid="revision-outcome"
          className={`basis-full text-[13px] ${outcome.kind === "ok" ? "text-success" : outcome.kind === "warn" ? "text-warning" : "text-danger"}`}
        >
          {outcome.text}
        </p>
      )}
    </>
  );
}
