"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { CameraIcon, FileIcon } from "@/components/icons";
import { InventedBanner } from "@/components/invented-banner";
import { useLanguage } from "@/components/language";
import { ProblemText } from "@/components/problem-text";
import { Screen } from "@/components/screen";
import { api, ReaderNotConnectedError, ServiceError, serviceConnected } from "@/lib/api/client";
import type { CheckInput, DocumentInfo, Example } from "@/lib/api/types";
import { keepDraft, readDraft } from "@/lib/check-draft";
import { PICTURES } from "@/lib/pictures";
import styles from "./check.module.css";
import { FileSheet } from "./file-sheet";
import { Sheet } from "./sheet";

type Problem = "notConnected" | "emptyPromise" | "emptyContract" | "wrongOfferFile" | "wrongContractFile" | "oneFile" | "failed" | ServiceError;

const CONTRACTS = [...PICTURES, "application/pdf"];

export default function NewCheckPage() {
  const { t } = useLanguage();
  const router = useRouter();
  const [example, setExample] = useState<Example | null>(null);
  const [offerText, setOfferText] = useState(() => readDraft().offerText);
  const [offerPicture, setOfferPicture] = useState(() => readDraft().offerPicture);
  const [contract, setContract] = useState(() => readDraft().contract);
  const [problem, setProblem] = useState<Problem | null>(() => readDraft().problem);
  const [starting, setStarting] = useState(false);
  const alert = useRef<HTMLParagraphElement>(null);

  // A failed check comes back here with everything still chosen.
  useEffect(() => keepDraft({ offerText, offerPicture, contract }), [offerText, offerPicture, contract]);
  useEffect(() => keepDraft({ problem: null }), []);
  useEffect(() => {
    if (problem) alert.current?.scrollIntoView({ block: "center" });
  }, [problem]);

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

  /** For files dropped or pasted. The file chooser offers only the right kinds, and the service checks every file. */
  function take(file: File, count: number, kinds: string[], wrong: Problem, keep: (file: File) => void) {
    // Never keep the first page and drop the rest without a word.
    if (count > 1) return setProblem("oneFile");
    if (file.type && !kinds.includes(file.type)) return setProblem(wrong);
    setProblem(null);
    keep(file);
  }

  function choose(files: FileList | null, keep: (file: File) => void) {
    if (!files?.length) return;
    setProblem(null);
    keep(files[0]);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!offerPicture && !offerText.trim()) return setProblem("emptyPromise");
    if (!contract) return setProblem("emptyContract");
    start({ kind: "upload", promise: offerPicture ? { image: offerPicture } : { text: offerText }, contract });
  }

  const problemText = problem && (
    <p ref={alert} className={`error ${styles.problem}`} role="alert">
      {problem instanceof ServiceError ? (
        <ProblemText problem={problem} />
      ) : problem === "failed" ? (
        t.loadError
      ) : (
        t.upload[problem]
      )}
    </p>
  );

  if (example) {
    return (
      <Screen ground="cobalt" className={styles.page}>
        <InventedBanner />
        <h1 className="visually-hidden">{t.upload.title}</h1>
        <div className={styles.sheets}>
          <ExampleSheet title={t.upload.offerTitle} document={example.documents.promise} />
          <ExampleSheet title={t.upload.contractTitle} document={example.documents.contract} />
        </div>
        {problemText}
        <div className={styles.actions}>
          <button
            type="button"
            className={`button primary ${styles.compare}`}
            disabled={starting}
            onClick={() => start({ kind: "example" })}
          >
            {t.upload.exampleSubmit}
          </button>
          <button
            type="button"
            className={`text-button ${styles.second}`}
            disabled={starting}
            onClick={() => {
              setProblem(null);
              setExample(null);
            }}
          >
            {t.upload.exampleClear}
          </button>
        </div>
      </Screen>
    );
  }

  return (
    <Screen ground="cobalt" className={styles.page}>
      <h1 className={styles.title}>{t.upload.title}</h1>
      <form onSubmit={submit} noValidate>
        <div className={styles.sheets}>
          <Sheet title={t.upload.offerTitle} onFile={(file, count) => take(file, count, CONTRACTS, "wrongOfferFile", setOfferPicture)}>
            {offerPicture ? (
              <FileSheet file={offerPicture} onRemove={() => setOfferPicture(null)} />
            ) : (
              <>
                <textarea
                  className={styles.writing}
                  dir="auto"
                  aria-label={t.upload.promiseTextLabel}
                  placeholder={t.upload.offerPlaceholder}
                  value={offerText}
                  onChange={(event) => {
                    setProblem(null);
                    setOfferText(event.target.value);
                  }}
                />
                <div className={styles.pick}>
                  <label className={`button ${styles.pickButton}`}>
                    <CameraIcon />
                    {t.upload.addOfferFile}
                    <input
                      type="file"
                      className="visually-hidden"
                      aria-label={t.upload.promiseImageLabel}
                      accept={CONTRACTS.join(",")}
                      onChange={(event) => choose(event.target.files, setOfferPicture)}
                    />
                  </label>
                </div>
              </>
            )}
          </Sheet>

          <Sheet title={t.upload.contractTitle} onFile={(file, count) => take(file, count, CONTRACTS, "wrongContractFile", setContract)}>
            {contract ? (
              <FileSheet file={contract} onRemove={() => setContract(null)} />
            ) : (
              <>
                <p className={styles.help}>{t.upload.contractHelp}</p>
                <div className={styles.drop}>
                  <div className={styles.pick}>
                    <label className={`button ${styles.pickButton} ${styles.photo}`}>
                      <CameraIcon />
                      {t.upload.takePhoto}
                      <input
                        type="file"
                        className="visually-hidden"
                        accept="image/*"
                        capture="environment"
                        onChange={(event) => choose(event.target.files, setContract)}
                      />
                    </label>
                    <span className={`button ${styles.pickButton}`}>
                      <FileIcon />
                      {t.upload.chooseFile}
                      <input
                        type="file"
                        aria-label={t.upload.contractLabel}
                        accept={CONTRACTS.join(",")}
                        onChange={(event) => choose(event.target.files, setContract)}
                      />
                    </span>
                  </div>
                </div>
              </>
            )}
          </Sheet>
        </div>

        {problemText}

        <div className={styles.actions}>
          <button type="submit" className={`button primary ${styles.compare}`} disabled={starting}>
            {t.upload.submit}
          </button>
          <button type="button" className={`text-button ${styles.second}`} disabled={starting} onClick={showExample}>
            {t.upload.tryExample}
          </button>
        </div>
        <p className={styles.small} role="status" data-testid={serviceConnected ? "privacy" : "not-connected"}>
          {serviceConnected ? t.upload.privacy : t.upload.notConnectedNotice}
        </p>
      </form>
    </Screen>
  );
}

function ExampleSheet({ title, document }: { title: string; document: DocumentInfo }) {
  return (
    <Sheet title={title}>
      <blockquote
        className={`document ${styles.words}`}
        lang={document.language}
        dir={document.language === "ar" ? "rtl" : "ltr"}
      >
        {document.text}
      </blockquote>
    </Sheet>
  );
}
