import { render } from "@testing-library/react";
import { App } from "../src/app/App";
import { FakeApi, type FakeOptions } from "../src/shared/api/fake";

export function makeFake(options: FakeOptions = {}): FakeApi {
  return new FakeApi(options);
}

/** 가짜 서버를 달아 앱 전체를 그린다(메모리 길 안내). */
export function renderApp(api: FakeApi, path = "/") {
  return render(<App api={api} initialPath={path} />);
}

export function file(name: string, size = 10, type = "application/pdf"): File {
  const f = new File([new Uint8Array(Math.min(size, 16))], name, { type });
  Object.defineProperty(f, "size", { value: size });
  return f;
}
