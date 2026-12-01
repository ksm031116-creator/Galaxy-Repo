import type { Commit } from "../../shared/api/types";

type T = (key: string, options?: Record<string, unknown>) => string;

export function actorName(t: T, c: Pick<Commit, "actor">): string {
  if (c.actor.kind === "ai") return t("yggdrasil.actor.ai");
  if (c.actor.kind === "system") return t("yggdrasil.actor.system");
  return c.actor.login_id ?? t("yggdrasil.actor.user");
}

/** "누가 무엇을 했다" 한 문장 */
export function commitSentence(t: T, c: Pick<Commit, "actor" | "action">): string {
  return t(`yggdrasil.action.${c.action}`, { who: actorName(t, c) });
}

export function fieldLabel(t: T, f: string): string {
  return t(`yggdrasil.field.${f}`, { defaultValue: f });
}
