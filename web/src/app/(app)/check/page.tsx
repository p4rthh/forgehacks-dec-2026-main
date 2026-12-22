"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { Screen } from "@/components/screen";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { api, ReaderNotConnectedError, ServiceError, serviceConnected } from "@/lib/api/client";
import type { CheckInput, DocumentInfo, Example } from "@/lib/api/types";

type Problem = "notConnected" | "emptyPromise" | "failed" | ServiceError | null;

export default function UploadPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [example, setExample] = useState<Example | null>(null);
  const [promiseMode, setPromiseMode] = useState<"text" | "image">("text");
  const [promiseText, setPromiseText] = useState("");
  const [promiseImage, setPromiseImage] = useState<File | null>(null);
  const [contract, setContract] = useState<File | null>(null);
  const [problem, setProblem] = useState<Problem>(null);
  const [starting, setStarting] = useState(false);

  async function start(input: CheckInput) {
    setProblem(null);
    setStarting(true);
    try {
      const { id } = await api.startCheck(input);
      router.push(`/check/${id}`);
    } catch (error) {
      if (error instanceof ReaderNotConnectedError) setProblem("notConnected");
      else setProblem(error instanceof ServiceError ? error : "failed");
      setStarting(false);
    }
  }

  async function showExample() {
    setProblem(null);
    try {
      setExample(await api.getExample());
      window.scrollTo(0, 0);
    } catch {
      setProblem("failed");
    }
  }

  // The home page's "Try an example" lands here with the example already open.
  useEffect(() => {
    if (new URLSearchParams(window.location.search).has("example")) showExample();
  }, []);

  function choosePromiseMode(mode: "text" | "image") {
    setProblem(null);
    setPromiseMode(mode);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!contract) return;
    if (promiseMode === "image") {
      if (promiseImage) start({ kind: "upload", promise: { image: promiseImage }, contract });
    } else if (promiseText.trim()) {
      start({ kind: "upload", promise: { text: promiseText }, contract });
    } else {
      setProblem("emptyPromise");
    }
  }

  const problemText = problem && (
    <p className="error" role="alert">
      {problem instanceof ServiceError ? (
        <>
          {t.problems[problem.problem]}
          {problem.issues.map((issue, index) => (
            <span key={`${issue.document}-${issue.page}-${index}`}>
              <br />
              {t.problems.retakeItem(
                t.problems.retakeDocument[issue.document],
                issue.page,
                issue.message,
              )}
            </span>
          ))}
          {(problem.status !== null || problem.code !== null) && (
            <>
              <br />
              <small>{t.problems.details(problem.status, problem.code)}</small>
            </>
          )}
        </>
      ) : problem === "failed" ? (
        t.loadError
      ) : (
        t.upload[problem]
      )}
    </p>
  );

  return (
    <Screen narrow>
      {example && (
        <div className="stack">
          <InventedBanner />
          <p>
            {t.upload.exampleWorker}: <strong>{example.workerName}</strong>
          </p>
          <ExampleDocument title={t.upload.examplePromise} document={example.documents.promise} />
          <ExampleDocument title={t.upload.exampleContract} document={example.documents.contract} />
          {problemText}
          <button type="button" className="button primary" disabled={starting} onClick={() => start({ kind: "example" })}>
            {t.upload.exampleSubmit}
          </button>
          <button
            type="button"
            className="button"
            disabled={starting}
            onClick={() => {
              setProblem(null);
              setExample(null);
            }}
          >
            {t.upload.exampleClear}
          </button>
        </div>
      )}

      {/* Hidden, not removed, so chosen files survive a visit to the example. */}
      <div className="stack" hidden={example !== null}>
        <h1>{t.upload.title}</h1>
        <p>{t.upload.intro}</p>
        {!serviceConnected && (
          <p className="muted" role="status" data-testid="not-connected">
            {t.upload.notConnectedNotice}
          </p>
        )}
        <form className="stack" onSubmit={submit}>
          <fieldset className="card stack">
            <legend>{t.upload.promiseTitle}</legend>
            <p className="muted">{t.upload.promiseHelp}</p>
            <div className="choices">
              <button type="button" className="button" aria-pressed={promiseMode === "text"} onClick={() => choosePromiseMode("text")}>
                {t.upload.pasteText}
              </button>
              <button type="button" className="button" aria-pressed={promiseMode === "image"} onClick={() => choosePromiseMode("image")}>
                {t.upload.addImage}
              </button>
            </div>
            <label className="field" hidden={promiseMode !== "text"}>
              <span>{t.upload.promiseTextLabel}</span>
              <textarea
                className="input"
                dir="auto"
                required
                disabled={promiseMode !== "text"}
                value={promiseText}
                onChange={(e) => {
                  setProblem(null);
                  setPromiseText(e.target.value);
                }}
              />
            </label>
            <label className="field" hidden={promiseMode !== "image"}>
              <span>{t.upload.promiseImageLabel}</span>
              <input
                type="file"
                className="input"
                accept="image/*"
                required
                disabled={promiseMode !== "image"}
                onChange={(e) => setPromiseImage(e.target.files?.[0] ?? null)}
              />
            </label>
          </fieldset>

          <fieldset className="card stack">
            <legend>{t.upload.contractTitle}</legend>
            <p className="muted">{t.upload.contractHelp}</p>
            <label className="field">
              <span>{t.upload.contractLabel}</span>
              <input
                type="file"
                className="input"
                accept="image/*,application/pdf"
                required
                onChange={(e) => setContract(e.target.files?.[0] ?? null)}
              />
            </label>
          </fieldset>

          {problemText}
          {starting && (
            <p className="muted" role="status">
              {t.upload.reading}
            </p>
          )}
          <button type="submit" className="button primary" disabled={starting}>
            {t.upload.submit}
          </button>
        </form>
        <button type="button" className="button" disabled={starting} onClick={showExample}>
          {t.upload.tryExample}
        </button>
      </div>
    </Screen>
  );
}

function ExampleDocument({ title, document }: { title: string; document: DocumentInfo }) {
  return (
    <section className="card stack">
      <h2>{title}</h2>
      <blockquote className="document" lang={document.language} dir={document.language === "ar" ? "rtl" : "ltr"}>
        {document.text}
      </blockquote>
    </section>
  );
}
