"use client";

import { loadMine, loadShared } from "@/components/cases/model";
import { MyCases } from "@/components/cases/my-cases";
import { SharedCases } from "@/components/cases/shared-cases";
import { Waiting } from "@/components/cases/states";
import { useRequest } from "@/components/cases/use-request";
import { momen } from "@/lib/momen";

/** A worker sees their own saved checks, a support group member every shared case. */
export default function CasesPage() {
  const { request, retry } = useRequest("cases", async () => {
    // Without accounts there is nothing saved: the invented cases show what a support group sees.
    const support = !momen || momen.session()?.isSupport === true;
    return support ? { support, cases: await loadShared() } : { support, cases: await loadMine() };
  });

  if (request.state !== "ready") return <Waiting request={request} retry={retry} path="/cases" />;
  const { data } = request;
  return data.support ? <SharedCases cases={data.cases} /> : <MyCases cases={data.cases} />;
}
