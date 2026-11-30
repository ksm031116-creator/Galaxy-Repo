// 소유자의 AI 한도 설정을 보내기 전에 확인하는 규칙(계약에는 범위가 없어 화면이 정한 값이다).
import type { AdminSettings } from "./api/types";

export const SETTINGS_MAX = 100_000_000;

export type SettingsField = "member_daily_tokens" | "team_daily_tokens" | "per_request_tokens";
/** 값은 언어 파일의 `team.settings.errors.<값>` 키 */
export type SettingsProblem = "notNumber" | "tooSmall" | "tooLarge" | "perRequestOverMember" | "memberOverTeam";

/** 입력창의 글자(문자열)나 숫자를 받아 문제가 있는 칸만 돌려준다. 문제가 없으면 빈 객체. */
export function validateSettings(values: Record<SettingsField, string | number>): Partial<Record<SettingsField, SettingsProblem>> {
  const problems: Partial<Record<SettingsField, SettingsProblem>> = {};
  const nums = {} as Record<SettingsField, number>;
  for (const key of ["member_daily_tokens", "team_daily_tokens", "per_request_tokens"] as const) {
    const raw = String(values[key]).trim();
    if (!/^\d+$/.test(raw)) {
      problems[key] = "notNumber";
      continue;
    }
    const n = Number(raw);
    nums[key] = n;
    if (n < 1) problems[key] = "tooSmall";
    else if (n > SETTINGS_MAX) problems[key] = "tooLarge";
  }
  if (!problems.per_request_tokens && !problems.member_daily_tokens && nums.per_request_tokens > nums.member_daily_tokens) {
    problems.per_request_tokens = "perRequestOverMember";
  }
  if (!problems.member_daily_tokens && !problems.team_daily_tokens && nums.member_daily_tokens > nums.team_daily_tokens) {
    problems.member_daily_tokens = "memberOverTeam";
  }
  return problems;
}

export function settingsEqual(a: AdminSettings, b: AdminSettings): boolean {
  return (
    a.member_ai_enabled === b.member_ai_enabled &&
    a.member_daily_tokens === b.member_daily_tokens &&
    a.team_daily_tokens === b.team_daily_tokens &&
    a.per_request_tokens === b.per_request_tokens
  );
}
