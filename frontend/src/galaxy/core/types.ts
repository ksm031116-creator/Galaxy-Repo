// 서버 약속(docs/API_CONTRACT.md "전체 구조 화면")과 같은 모양. 이 폴더의 core/ 는 three.js 를 쓰지 않는다.
export type Vec3 = [number, number, number];

export interface GalaxyCategory {
  id: number;
  parent_id: number | null;
  name: string;
  /** 0부터 시작, 10을 넘으면 팔레트를 돌려 쓴다. 없으면 은회색. */
  color_index: number | null;
  center: Vec3;
  document_count: number;
}

export interface GalaxyStar {
  document_id: number;
  title: string;
  category_id: number;
  position: Vec3;
  pending: boolean;
  status: string;
  created_at: string;
}

export interface Galaxy {
  layout_version: number;
  categories: GalaxyCategory[];
  stars: GalaxyStar[];
}

/** 이름표 하나(HTML 겹침 화면에 그린다). x, y 는 캔버스 안 픽셀. */
export interface GalaxyLabel {
  key: string;
  text: string;
  x: number;
  y: number;
  kind: "category" | "star";
  /** 카테고리 깊이: 0 = 최상위 */
  depth: number;
  selected?: boolean;
}
