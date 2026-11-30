// 별 스프라이트 셰이더. 부드러운 원형 + 가운데는 흰빛(색의 40% 이상 섞임), 가장자리는 카테고리 색.
// aFlag: 0 보통, 1 흰 링(호버/검색 일치), 2 선택 링, 3 처리 중(속 빈 링), 4 성운(크고 흐린 덩어리)
export const VERTEX_SHADER = /* glsl */ `
attribute vec3 aColor;
attribute float aSize;
attribute float aBright;
attribute float aFlag;
attribute float aPulse;
uniform float uScale;
uniform float uPixelRatio;
uniform float uTime;
uniform float uPulseAmp;
uniform float uMinSize;
uniform float uMaxSize;
varying vec3 vColor;
varying float vBright;
varying float vFlag;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  float size = aSize * uPixelRatio * uScale / max(-mv.z, 0.001);
  gl_PointSize = clamp(size, uMinSize * uPixelRatio, uMaxSize * uPixelRatio);
  gl_Position = projectionMatrix * mv;
  vColor = aColor;
  vBright = aBright * (1.0 + aPulse * uPulseAmp * sin(uTime * 2.0943951));
  vFlag = aFlag;
}
`;

export const FRAGMENT_SHADER = /* glsl */ `
varying vec3 vColor;
varying float vBright;
varying float vFlag;
void main() {
  float d = length(gl_PointCoord - 0.5) * 2.0;
  if (d > 1.0 || vBright <= 0.0) discard;
  vec3 col = vColor;
  float a;
  if (vFlag > 3.5) {
    a = pow(1.0 - d, 2.0) * 0.5;
  } else if (vFlag > 2.5) {
    a = smoothstep(0.55, 0.7, d) * (1.0 - smoothstep(0.8, 0.95, d));
  } else {
    a = d < 0.25 ? mix(1.0, 0.6, d / 0.25) : mix(0.6, 0.0, (d - 0.25) / 0.75);
    col = mix(col, vec3(1.0), (1.0 - smoothstep(0.0, 0.45, d)) * 0.8);
    if (vFlag > 0.5) {
      float ring = smoothstep(0.72, 0.8, d) * (1.0 - smoothstep(0.9, 0.97, d));
      vec3 rc = vFlag > 1.5 ? vec3(0.647, 0.671, 1.0) : vec3(1.0);
      col = mix(col, rc, ring);
      a = max(a, ring);
    }
  }
  gl_FragColor = vec4(col * vBright, a);
}
`;
