"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { loadCase } from "@/components/cases/model";
import { Waiting } from "@/components/cases/states";
import { SupportCase } from "@/components/cases/support-case";
import { useRequest } from "@/components/cases/use-request";
import { WorkerCase } from "@/components/cases/worker-case";
import { useLanguage } from "@/components/language";
import { Screen } from "@/components/screen";

export default function CasePage() {
  const { t } = useLanguage();
  const { id } = useParams<{ id: string }>();
  const { request, retry } = useRequest(id, () => loadCase(id));

  if (request.state !== "ready") return <Waiting request={request} retry={retry} path={`/cases/${id}`} />;
  const { data } = request;
  if (!data) {
    return (
      <Screen ground="cobalt" narrow>
        <div className="stack">
          <h1>{t.cases.notFound}</h1>
          <p className="lead">{t.cases.notFoundText}</p>
          <p>
            <Link href="/cases">{t.cases.backMine}</Link>
          </p>
        </div>
      </Screen>
    );
  }
  return data.as === "support" ? <SupportCase key={id} view={data.view} related={data.related} /> : <WorkerCase key={id} view={data.view} />;
}
