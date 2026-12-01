import type { YggTreeQuery } from "../../shared/api/types";

/**
 * 나무에 한 번에 그리는 자료 가지 수. 서버 기본값(200)으로 그리면 맨 위 보기에서 가지 200개가 한 화면에 들어가
 * 빽빽해 읽을 수 없다. 80개면 처음 화면에서도 가지와 마디가 하나씩 구분된다. 나머지는 카테고리를 골라 들어가서 본다.
 */
export const TREE_MAX_DOCUMENTS = 80;

/** 나무를 청할 때의 조건. 카테고리를 골랐으면 그 안에서 변경이 많은 순으로 고른다. */
export function treeQuery(categoryId: number | null): YggTreeQuery {
  return categoryId === null ? { max_documents: TREE_MAX_DOCUMENTS } : { category_id: categoryId, max_documents: TREE_MAX_DOCUMENTS };
}
