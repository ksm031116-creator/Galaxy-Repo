import type { Commit } from "../../shared/api/types";

export type NodeShape = "circle" | "diamond" | "ring";
export type NodeKind = "person" | "ai" | "restore";

export interface NodeStyle {
  kind: NodeKind;
  shape: NodeShape;
  color: string;
  /** 지름(px, 화면 확대 1배 기준) 6~10 */
  size: number;
}

export const NODE_COLORS: Record<NodeKind, string> = { person: "#ffffff", ai: "#b9a5ff", restore: "#ffd08a" };
export const NODE_SHAPES: Record<NodeKind, NodeShape> = { person: "circle", ai: "diamond", restore: "ring" };

/** 변경 하나를 마디의 색·모양으로 바꾼다: 되돌리기는 호박빛 고리, AI 는 보랏빛 마름모, 사람은 흰 원. */
export function nodeKind(c: Pick<Commit, "actor" | "action">): NodeKind {
  if (c.action === "restored" || c.action === "reverted") return "restore";
  if (c.actor.kind === "ai") return "ai";
  return "person";
}

/** 마디 한가운데 점의 화면 지름(px)이 이보다 작아지지 않는다(전체 보기에서 점 하나로 뭉개지지 않게) */
export const MIN_NODE_PX = 3;

/** 마디 한가운데 점의 화면 지름(px). 확대 배율 k 의 제곱근을 따라 커지되(최대 1.8배), 작게 볼 때도 MIN_NODE_PX 밑으로 줄지 않는다. */
export function nodeScreenPx(size: number, k: number): number {
  return Math.max(MIN_NODE_PX, size * 0.9 * Math.min(1.8, Math.sqrt(k)));
}

export function nodeStyle(c: Pick<Commit, "actor" | "action" | "is_head">): NodeStyle {
  const kind = nodeKind(c);
  return { kind, shape: NODE_SHAPES[kind], color: NODE_COLORS[kind], size: c.is_head ? 10 : c.action === "created" ? 7 : 6 };
}
