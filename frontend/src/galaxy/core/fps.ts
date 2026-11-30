/** 초당 프레임 표본을 모아 평균·최소를 낸다(NFR04: 30초 평균). */
export class FpsStats {
  private readonly samples: number[] = [];

  constructor(private readonly windowSize = 30) {}

  add(fps: number): void {
    this.samples.push(fps);
    if (this.samples.length > this.windowSize) this.samples.shift();
  }

  size(): number {
    return this.samples.length;
  }

  average(): number {
    if (this.samples.length === 0) return 0;
    return this.samples.reduce((a, b) => a + b, 0) / this.samples.length;
  }

  min(): number {
    return this.samples.length === 0 ? 0 : Math.min(...this.samples);
  }

  /** 1,000개 이하 평균 30fps, 5,000개 이상 평균 15fps, 사이는 직선으로 잇는다. */
  meets(starCount: number): boolean {
    const t = Math.min(1, Math.max(0, (starCount - 1000) / 4000));
    return this.average() >= 30 - 15 * t;
  }
}
