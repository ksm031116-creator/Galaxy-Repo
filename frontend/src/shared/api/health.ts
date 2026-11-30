import { ApiError, apiFetch } from "./client";

export type HealthStatus = "ok" | "degraded" | "unreachable";

export async function fetchHealth(): Promise<HealthStatus> {
  try {
    const body = await apiFetch<{ status: string }>("/api/health");
    return body.status === "ok" ? "ok" : "degraded";
  } catch (error) {
    // 서버가 503 으로 "켜졌지만 데이터베이스가 없음"을 알리는 경우
    if (error instanceof ApiError && error.status === 503) return "degraded";
    return "unreachable";
  }
}
