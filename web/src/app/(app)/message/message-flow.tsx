"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { checkRecruiterMessage, MessageCheckError, type MessageCheckResult } from "@/lib/message-check";
import { ConsentStep } from "./consent-step";
import { ResultStep } from "./result-step";
import { WriteStep } from "./write-step";

/** What the person gave: typed words, or a picture. The picture wins when both are there. */
export interface Message {
  text: string;
  picture: File | null;
}

// A little longer than the service allows itself (docs/product-rules.md, rule 25). A picture may upload slowly.
const WAIT_TEXT_MS = 180_000;
const WAIT_PICTURE_MS = 480_000;

/**
 * Write, choose, see the result. The step is in the address, so the Back button of a phone goes one step back and
 * keeps the message. Nothing is stored: a reload starts again.
 */
export function MessageFlow() {
  const asked = useSearchParams().get("step");
  const [message, setMessage] = useState<Message>({ text: "", picture: null });
  const [result, setResult] = useState<MessageCheckResult | null>(null);
  const [checking, setChecking] = useState<"asking" | "local" | null>(null);
  const [problem, setProblem] = useState<MessageCheckError | null>(null);
  const run = useRef<AbortController | null>(null);

  const filled = message.picture !== null || message.text.trim() !== "";
  const step = asked === "result" && result ? "result" : asked === "consent" && filled ? "consent" : "write";

  function stop() {
    run.current?.abort();
    run.current = null;
    setChecking(null);
  }

  // Going back while a check runs stops waiting for it.
  useEffect(() => {
    if (step !== "consent") stop();
    window.scrollTo(0, 0);
  }, [step]);
  useEffect(() => () => run.current?.abort(), []);

  async function check(consent: boolean) {
    if (run.current) return;
    const mine = new AbortController();
    run.current = mine;
    setProblem(null);
    setChecking(consent ? "asking" : "local");
    const timer = setTimeout(() => mine.abort(), message.picture ? WAIT_PICTURE_MS : WAIT_TEXT_MS);
    try {
      const input = message.picture ? { image: message.picture } : { message: message.text };
      const answer = await checkRecruiterMessage(input, consent, undefined, mine.signal);
      if (run.current !== mine) return;
      setResult(answer);
      window.history.replaceState(null, "", "/message?step=result");
    } catch (error) {
      if (run.current === mine) setProblem(error instanceof MessageCheckError ? error : new MessageCheckError("bad_reply", null));
    } finally {
      clearTimeout(timer);
      if (run.current === mine) {
        run.current = null;
        setChecking(null);
      }
    }
  }

  if (step === "result") {
    return (
      <ResultStep
        message={message}
        result={result!}
        onAgain={() => {
          setMessage({ text: "", picture: null });
          setResult(null);
          window.history.pushState(null, "", "/message");
        }}
      />
    );
  }
  if (step === "consent") {
    return (
      <ConsentStep
        message={message}
        checking={checking}
        problem={problem}
        onChoose={check}
        onStop={stop}
        onChange={() => window.history.back()}
      />
    );
  }
  return (
    <WriteStep
      message={message}
      onChange={(next) => {
        // What went wrong with the old message says nothing about the new one.
        setProblem(null);
        setMessage(next);
      }}
      onNext={() => {
        // A double tap must not leave two steps to go back.
        if (new URLSearchParams(window.location.search).get("step") !== "consent") {
          window.history.pushState(null, "", "/message?step=consent");
        }
      }}
    />
  );
}
