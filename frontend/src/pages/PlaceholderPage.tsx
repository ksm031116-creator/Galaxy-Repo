import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";
import { Construction, type LucideIcon } from "lucide-react";
import { Button } from "../components/ui/button";

/** 빈 상태 양식: 선 아이콘, 한 줄 제목, 한 줄 설명, 버튼 하나. 아직 만들지 않은 화면에도 쓴다. */
export function PlaceholderPage({ icon: Icon = Construction, title, help }: { icon?: LucideIcon; title?: string; help?: string }) {
  const { t } = useTranslation();
  return (
    <div className="grid h-full place-items-center p-8">
      <div className="flex flex-col items-center gap-2 text-center">
        <Icon className="size-8 text-t3" aria-hidden />
        <h1 className="text-base font-semibold leading-6 text-t1">{title ?? t("nav.comingSoon")}</h1>
        <p className="max-w-sm text-sm text-t3">{help ?? t("nav.comingSoonHelp")}</p>
        <Button asChild variant="primary" className="mt-3">
          <Link to="/">{t("nav.goHome")}</Link>
        </Button>
      </div>
    </div>
  );
}
