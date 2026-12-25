"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { fontRoles } from "@/app/fonts";
import { useLanguage } from "@/components/language";
import { Mark } from "@/components/mark";
import type { Lang } from "@/copy";
import { momen, MomenError } from "@/lib/momen";
import { LoginCanvas } from "./login-canvas";
import type { FoxMood } from "./login-scene";
import { nextPath } from "./next-path";
import styles from "./login.module.css";

type Problem = "empty" | "taken" | "wrong" | "unreachable" | "failed";
/** Long enough to see the drawer open, short enough not to wait for it. */
const DRAWER_MS = 900;

function problemOf(error: unknown): Problem {
  if (!(error instanceof MomenError)) return "failed";
  if (error.problem === "username_taken") return "taken";
  if (error.problem === "bad_credentials") return "wrong";
  return error.problem === "unreachable" ? "unreachable" : "failed";
}

export function Login() {
  const { lang, t, setLang } = useLanguage();
  const copy = t.login;
  const router = useRouter();
  const next = nextPath(useSearchParams().get("next"));
  const other: Lang = lang === "en" ? "hi" : "en";

  const [isNew, setIsNew] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [shown, setShown] = useState(false);
  const [state, setState] = useState<"ready" | "sending" | "in">("ready");
  const [problem, setProblem] = useState<Problem | null>(null);
  const [errors, setErrors] = useState(0);
  const [focused, setFocused] = useState<"username" | "password" | null>(null);
  const [already, setAlready] = useState(false);

  const spot = useRef<HTMLDivElement>(null);
  const usernameField = useRef<HTMLInputElement>(null);
  const passwordField = useRef<HTMLInputElement>(null);
  const leaving = useRef<ReturnType<typeof setTimeout>>(undefined);
  /** Set at once, unlike state, so a double tap cannot send twice. */
  const sending = useRef(false);
  const here = useRef(true);

  useEffect(() => {
    here.current = true;
    setAlready(!!momen?.session());
    return () => {
      here.current = false;
      clearTimeout(leaving.current);
    };
  }, []);

  const mood: FoxMood =
    state === "in" ? "open" : focused === "password" ? (shown ? "peek" : "hide") : focused === "username" ? "watch" : "idle";

  function fail(what: Problem) {
    setProblem(what);
    setErrors((n) => n + 1);
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!momen || sending.current) return;
    const name = username.trim();
    if (!name || !password) {
      fail("empty");
      (name ? passwordField : usernameField).current?.focus();
      return;
    }
    setProblem(null);
    sending.current = true;
    setState("sending");
    try {
      await (isNew ? momen.signUp(name, password) : momen.signIn(name, password));
    } catch (error) {
      sending.current = false;
      setState("ready");
      fail(problemOf(error));
      return;
    }
    // The person may have gone to another screen meanwhile: leave them there.
    if (!here.current) return;
    setState("in");
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    leaving.current = setTimeout(() => router.push(next), calm ? 0 : DRAWER_MS);
  }

  function form() {
    if (!momen) {
      return (
        <>
          <h1 className={styles.title}>{copy.titleIn}</h1>
          <p className={styles.notice}>{copy.notConnected}</p>
          <Link href="/check" className={styles.main}>
            {copy.skip}
          </Link>
        </>
      );
    }
    if (already) {
      return (
        <>
          <h1 className={styles.title}>{copy.alreadyTitle}</h1>
          <p className={styles.why}>{copy.alreadyText}</p>
          <Link href={next} className={styles.main}>
            {copy.goOn}
          </Link>
          <button
            type="button"
            className={styles.quiet}
            onClick={() => {
              momen?.signOut();
              setAlready(false);
            }}
          >
            {copy.logOut}
          </button>
        </>
      );
    }
    return (
      <>
        <h1 className={styles.title}>{isNew ? copy.titleUp : copy.titleIn}</h1>
        <p className={styles.why}>{copy.why}</p>
        <form onSubmit={submit} noValidate className={styles.form}>
          <div className={styles.field}>
            <label htmlFor="username">{copy.username}</label>
            <input
              id="username"
              ref={usernameField}
              name="username"
              autoComplete="username"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              enterKeyHint="next"
              value={username}
              aria-describedby={isNew ? "username-help" : undefined}
              onChange={(e) => setUsername(e.target.value)}
              onFocus={() => setFocused("username")}
              onBlur={() => setFocused(null)}
            />
            {isNew && (
              <small id="username-help" className={styles.help}>
                {copy.usernameHelp}
              </small>
            )}
          </div>
          <div className={styles.field}>
            <label htmlFor="password">{copy.password}</label>
            <div
              className={styles.secret}
              // The fox keeps its eyes covered while the focus goes between the field and its Show button.
              onFocus={() => setFocused("password")}
              onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setFocused(null)}
            >
              <input
                ref={passwordField}
                id="password"
                name="password"
                type={shown ? "text" : "password"}
                autoComplete={isNew ? "new-password" : "current-password"}
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                enterKeyHint="go"
                value={password}
                aria-describedby={isNew ? "no-reset" : undefined}
                onChange={(e) => setPassword(e.target.value)}
              />
              <button
                type="button"
                className={styles.show}
                aria-label={shown ? copy.hideLabel : copy.showLabel}
                // Keeps the field, and the phone's keyboard, where they are.
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => setShown(!shown)}
              >
                {shown ? copy.hide : copy.show}
              </button>
            </div>
          </div>
          {isNew && (
            <p id="no-reset" className={styles.notice}>
              <strong>{copy.noResetTitle}</strong> {copy.noReset}
            </p>
          )}
          <div role="alert">{problem && <p className={styles.problem}>{copy.problems[problem]}</p>}</div>
          <button type="submit" className={styles.main} aria-disabled={state !== "ready"}>
            {state === "sending" ? copy.sending : state === "in" ? copy.done : isNew ? copy.submitUp : copy.submitIn}
          </button>
        </form>
        <button
          type="button"
          className={styles.quiet}
          disabled={state !== "ready"}
          onClick={() => {
            setIsNew(!isNew);
            setProblem(null);
          }}
        >
          {isNew ? copy.haveOne : copy.needOne}
        </button>
      </>
    );
  }

  return (
    <div className={`${styles.page} ${fontRoles}`}>
      <div className={styles.picture} aria-hidden="true">
        {/* Shown until the 3D one is ready, and instead of it where there is no WebGL. */}
        <div className={styles.drawers} />
        <Mark className={styles.drawnFox} />
        <LoginCanvas spot={spot} mood={mood} watching={usernameField} typed={username.length} errors={errors} />
        <div className={styles.shade} />
        <div ref={spot} className={styles.spot} />
      </div>

      <header className={styles.bar}>
        <Link href="/" className={styles.brand}>
          <Mark className={styles.mark} />
          {t.appName}
        </Link>
        <button type="button" className={styles.barButton} lang={other} onClick={() => setLang(other)}>
          {other === "hi" ? "हिन्दी" : "English"}
        </button>
      </header>

      <main className={styles.panel}>
        {form()}
        {momen && !already && (
          <p className={styles.skip}>
            <Link href="/check">{copy.skip}</Link>
          </p>
        )}
      </main>
    </div>
  );
}
