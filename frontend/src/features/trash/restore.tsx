import { Link } from "react-router-dom";
import { toast } from "sonner";
import type { TFunction } from "i18next";
import { codeOf, errorKey } from "../../shared/api/errors";
import type { Api } from "../../shared/api/types";

/** 휴지통의 자료를 되살리고, 되살린 자료로 가는 링크가 있는 토스트를 띄운다. 성공하면 true. */
export async function restoreWithToast(api: Api, t: TFunction, id: number, title: string): Promise<boolean> {
  try {
    const doc = await api.restoreTrash(id);
    toast.success(
      <span>
        {t("trash.restored", { title })}{" "}
        <Link to={`/documents/${doc.id}`} className="text-accent-text underline">
          {t("trash.open")}
        </Link>
      </span>,
    );
    if (doc.restore_detail?.category_changed) {
      toast.info(t(`trash.categoryMoved.${doc.restore_detail.reason ?? "uncategorized"}`, { defaultValue: t("trash.categoryMoved.uncategorized") }), { duration: Infinity, closeButton: true });
    }
    return true;
  } catch (e) {
    toast.error(t(errorKey(codeOf(e))), { duration: Infinity, closeButton: true });
    return false;
  }
}

/** 자료를 휴지통으로 보낸 뒤의 토스트. "되돌리기" 를 누르면 바로 복원한다. */
export function notifyDeleted(api: Api, t: TFunction, doc: { id: number; title: string }) {
  toast.success(t("doc.deleted"), {
    action: { label: t("trash.undo"), onClick: () => void restoreWithToast(api, t, doc.id, doc.title) },
  });
}
