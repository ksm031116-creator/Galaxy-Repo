import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Hourglass, Orbit } from "lucide-react";
import { Button } from "../../components/ui/button";
import { FieldError, Input, Label } from "../../components/ui/input";
import { useApi } from "../../shared/api/context";
import { codeOf, errorKey, isNetworkError } from "../../shared/api/errors";
import type { SessionResponse } from "../../shared/api/types";

const MIN_PASSWORD = 8;

type View = "login" | "register" | "pending";

function Frame({ title, help, children }: { title: string; help?: string; children: ReactNode }) {
  const { t } = useTranslation();
  return (
    <div className="grid min-h-full place-items-center bg-bg0 p-6">
      <div className="w-[min(400px,100%)] rounded-[var(--radius-lg)] border border-line bg-bg2 p-6 shadow-[var(--shadow-md)]">
        <div className="mb-4 flex items-center gap-2 text-sm font-semibold text-t1">
          <Orbit className="size-4 text-accent-text" aria-hidden />
          {t("app.title")}
        </div>
        <h1 className="text-base font-semibold leading-6 text-t1">{title}</h1>
        {help && <p className="mt-1 text-sm text-t3">{help}</p>}
        <div className="mt-4">{children}</div>
      </div>
    </div>
  );
}

function useSubmit(run: (fail: (message: string) => void) => Promise<void>) {
  const { t } = useTranslation();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await run(setError);
    } catch (err) {
      setError(isNetworkError(err) ? t("errors.network") : t(errorKey(codeOf(err))));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, submit };
}

function SetupForm({ ownerId, onDone }: { ownerId: string; onDone: () => Promise<void> }) {
  const { t } = useTranslation();
  const api = useApi();
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const form = useSubmit(async (fail) => {
    if (password.length < MIN_PASSWORD) {
      fail(t("errors.password.too_short"));
      return;
    }
    await api.setup({ setup_code: code.trim(), password });
    await onDone();
  });
  return (
    <Frame title={t("signin.setup.title")} help={t("signin.setup.help")}>
      <p data-testid="setup-owner" className="mb-3 text-[13px] text-t2">
        {t("signin.setup.ownerId", { id: ownerId })}
      </p>
      <form onSubmit={form.submit} className="space-y-3" noValidate>
        <div>
          <Label htmlFor="setup-code">{t("signin.setup.code")}</Label>
          <Input id="setup-code" value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" required />
        </div>
        <div>
          <Label htmlFor="setup-password">{t("signin.password")}</Label>
          <Input id="setup-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required aria-describedby="setup-hint" />
          <p id="setup-hint" className="mt-1 text-xs text-t3">
            {t("signin.passwordHint")}
          </p>
        </div>
        {form.error && <FieldError>{form.error}</FieldError>}
        <Button type="submit" variant="primary" className="w-full" loading={form.busy}>
          {t("signin.setup.submit")}
        </Button>
      </form>
    </Frame>
  );
}

function LoginForm({ initialId, notice, onLoggedIn, onRegister, onPending }: { initialId: string; notice: string | null; onLoggedIn: () => Promise<void>; onRegister: () => void; onPending: () => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const [loginId, setLoginId] = useState(initialId);
  const [password, setPassword] = useState("");
  const form = useSubmit(async () => {
    try {
      await api.login({ login_id: loginId.trim(), password });
    } catch (err) {
      if (codeOf(err) === "auth.pending") onPending();
      throw err;
    }
    await onLoggedIn();
  });
  return (
    <Frame title={t("signin.login.title")} help={t("signin.login.help")}>
      {notice && (
        <p role="status" className="mb-3 rounded-[var(--radius-sm)] bg-success-soft px-3 py-2 text-[13px] text-success">
          {notice}
        </p>
      )}
      <form onSubmit={form.submit} className="space-y-3" noValidate>
        <div>
          <Label htmlFor="login-id">{t("signin.id")}</Label>
          <Input id="login-id" value={loginId} onChange={(e) => setLoginId(e.target.value)} autoComplete="username" required />
        </div>
        <div>
          <Label htmlFor="login-password">{t("signin.password")}</Label>
          <Input id="login-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" required />
        </div>
        {form.error && <FieldError>{form.error}</FieldError>}
        <Button type="submit" variant="primary" className="w-full" loading={form.busy}>
          {t("signin.login.submit")}
        </Button>
      </form>
      <Button variant="ghost" size="sm" className="mt-3 w-full" onClick={onRegister}>
        {t("signin.login.toRegister")}
      </Button>
    </Frame>
  );
}

function RegisterForm({ onSent, onBack }: { onSent: () => void; onBack: () => void }) {
  const { t } = useTranslation();
  const api = useApi();
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const form = useSubmit(async (fail) => {
    if (password.length < MIN_PASSWORD) {
      fail(t("errors.password.too_short"));
      return;
    }
    await api.register({ login_id: loginId.trim(), password });
    onSent();
  });
  return (
    <Frame title={t("signin.register.title")} help={t("signin.register.help")}>
      <form onSubmit={form.submit} className="space-y-3" noValidate>
        <div>
          <Label htmlFor="register-id">{t("signin.id")}</Label>
          <Input id="register-id" value={loginId} onChange={(e) => setLoginId(e.target.value)} autoComplete="username" required />
        </div>
        <div>
          <Label htmlFor="register-password">{t("signin.password")}</Label>
          <Input id="register-password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required aria-describedby="register-hint" />
          <p id="register-hint" className="mt-1 text-xs text-t3">
            {t("signin.passwordHint")}
          </p>
        </div>
        {form.error && <FieldError>{form.error}</FieldError>}
        <Button type="submit" variant="primary" className="w-full" loading={form.busy}>
          {t("signin.register.submit")}
        </Button>
      </form>
      <Button variant="ghost" size="sm" className="mt-3 w-full" onClick={onBack}>
        {t("signin.register.toLogin")}
      </Button>
    </Frame>
  );
}

/**
 * 계정 모드에서 로그인하기 전에 보이는 화면들: 최초 설정, 로그인, 가입 요청, 승인 대기.
 * 주소는 그대로 두므로, 로그인하면 처음 가려던 화면이 바로 열린다.
 */
export function AuthGate({ session, reload }: { session: SessionResponse; reload: () => Promise<void> }) {
  const { t } = useTranslation();
  const [view, setView] = useState<View>("login");
  const [notice, setNotice] = useState<string | null>(null);

  // 설정이 끝나면 서버가 바로 로그인시키므로, 세션을 다시 읽으면 앱이 열린다
  if (session.setup_required) return <SetupForm ownerId={session.setup_owner_login_id ?? "owner"} onDone={reload} />;
  if (view === "pending") {
    return (
      <Frame title={t("signin.pending.title")} help={t("signin.pending.help")}>
        <div className="mb-4 grid place-items-center text-warning">
          <Hourglass className="size-8" aria-hidden />
        </div>
        <Button
          variant="secondary"
          className="w-full"
          onClick={() => {
            setNotice(null);
            setView("login");
          }}
        >
          {t("signin.pending.back")}
        </Button>
      </Frame>
    );
  }
  if (view === "register") return <RegisterForm onSent={() => setView("pending")} onBack={() => setView("login")} />;
  return (
    <LoginForm
      initialId=""
      notice={notice}
      onLoggedIn={reload}
      onRegister={() => {
        setNotice(null);
        setView("register");
      }}
      onPending={() => setView("pending")}
    />
  );
}
