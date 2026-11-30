import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { toast } from "sonner";
import { Button } from "../../components/ui/button";
import { FieldError, Input, Label } from "../../components/ui/input";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey } from "../../shared/api/errors";
import { useLoad } from "../../shared/hooks";
import { validateSettings, type SettingsField } from "../../shared/settings";
import type { AdminSettings } from "../../shared/api/types";

const FIELDS: SettingsField[] = ["member_daily_tokens", "team_daily_tokens", "per_request_tokens"];

/** 소유자용 AI 한도 설정(AI03~AI07): 팀원 AI 켜기/끄기와 토큰 한도 */
export function SettingsForm() {
  const { t } = useTranslation();
  const api = useApi();
  const load = useLoad(() => api.getSettings(), [api]);
  if (load.loading && !load.data) return <p className="text-sm text-t3">{t("common.loading")}</p>;
  if (load.error && !load.data) return <p role="alert" className="text-sm text-danger">{t(errorKey(codeOf(load.error)))}</p>;
  // 저장된 값이 바뀌면 key 가 바뀌어 입력창이 새 값으로 다시 시작한다
  return <SettingsFields key={JSON.stringify(load.data)} saved={load.data!} onSaved={load.setData} />;
}

const toText = (s: AdminSettings): Record<SettingsField, string> => ({
  member_daily_tokens: String(s.member_daily_tokens),
  team_daily_tokens: String(s.team_daily_tokens),
  per_request_tokens: String(s.per_request_tokens),
});

function SettingsFields({ saved, onSaved }: { saved: AdminSettings; onSaved: (s: AdminSettings) => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const [enabled, setEnabled] = useState(saved.member_ai_enabled);
  const [text, setText] = useState(toText(saved));
  const [touched, setTouched] = useState(false);
  const [busy, setBusy] = useState(false);
  const fill = (s: AdminSettings) => {
    setEnabled(s.member_ai_enabled);
    setText(toText(s));
    setTouched(false);
  };
  const problems = validateSettings(text);
  const invalid = Object.keys(problems).length > 0;
  const patch: Partial<AdminSettings> = {};
  if (enabled !== saved.member_ai_enabled) patch.member_ai_enabled = enabled;
  if (!invalid) for (const f of FIELDS) if (Number(text[f]) !== saved[f]) patch[f] = Number(text[f]);
  const dirty = enabled !== saved.member_ai_enabled || FIELDS.some((f) => text[f].trim() !== String(saved[f]));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setTouched(true);
    if (invalid || !dirty) return;
    setBusy(true);
    try {
      const next = await api.updateSettings(patch);
      onSaved(next);
      toast.success(t("team.settings.saved"));
    } catch (err) {
      toast.error(t(errorKey(codeOf(err))), { duration: Infinity, closeButton: true });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-labelledby="team-settings">
      <h2 id="team-settings" className="mb-1 text-base font-semibold leading-6 text-t1">
        {t("team.settings.title")}
      </h2>
      <p className="mb-3 text-sm text-t3">{t("team.settings.help")}</p>
      <form onSubmit={(e) => void submit(e)} noValidate className="max-w-md space-y-3">
        <label className="flex items-center gap-2 text-[13px] text-t1">
          <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
          {t("team.settings.memberAi")}
        </label>
        {FIELDS.map((f) => {
          const problem = problems[f];
          return (
            <div key={f}>
              <Label htmlFor={`set-${f}`}>{t(`team.settings.${f}`)}</Label>
              <Input
                id={`set-${f}`}
                inputMode="numeric"
                value={text[f]}
                onChange={(e) => setText({ ...text, [f]: e.target.value })}
                onBlur={() => setTouched(true)}
                invalid={touched && !!problem}
                aria-describedby={touched && problem ? `set-${f}-error` : undefined}
                className="font-mono"
              />
              {touched && problem && <FieldError id={`set-${f}-error`}>{t(`team.settings.errors.${problem}`)}</FieldError>}
            </div>
          );
        })}
        <div className="flex gap-2">
          <Button type="submit" variant="primary" loading={busy} disabled={!dirty}>
            {t("team.settings.save")}
          </Button>
          <Button type="button" variant="ghost" disabled={!dirty} onClick={() => fill(saved)}>
            {t("team.settings.reset")}
          </Button>
        </div>
      </form>
    </section>
  );
}
