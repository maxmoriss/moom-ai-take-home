import type { ChecklistItem, Doc, Missing, Unresolved } from "../lib/api";

const VERDICT = {
  complete: "Complete",
  incomplete: "Incomplete",
  cannot_evaluate: "Can't evaluate",
};

function describe(u: Unresolved) {
  if (u.reason === "product_unset") return "Loan product is not set";
  if (u.reason === "no_checklist_for_product") return "This product has no checklist defined";
  return `${u.filename} is unclassified`;
}

const GROUPS: { status: ChecklistItem["status"]; label: string }[] = [
  { status: "missing", label: "Missing" },
  { status: "unknown", label: "Can't confirm" },
  { status: "satisfied", label: "On file" },
];

function summary(report: Missing) {
  const total = report.items.length;
  const count = (s: ChecklistItem["status"]) =>
    report.items.filter((i) => i.status === s).length;
  if (total === 0) return "No checklist to check this file against";
  if (report.status === "complete") return `All ${total} required documents on file`;
  if (report.status === "incomplete") return `${count("missing")} of ${total} required documents missing`;
  return `${count("unknown")} of ${total} required documents can't be confirmed until every document is classified`;
}

function Report({ report }: { report: Missing }) {
  return (
    <div className="report">
      <div className="verdict-line">
        <span className={`pill verdict ${report.status}`}>{VERDICT[report.status]}</span>
        <span>{summary(report)}</span>
      </div>
      {report.items.length > 0 && (
        <dl className="checks">
          {GROUPS.map(({ status, label }) => {
            const items = report.items.filter((i) => i.status === status);
            if (items.length === 0) return null;
            return (
              <div key={status} className="check-row">
                <dt>{label}</dt>
                <dd>
                  {items.map((i) => (
                    <span key={i.doc_type} className={`pill ${status}`}>{i.doc_type}</span>
                  ))}
                </dd>
              </div>
            );
          })}
        </dl>
      )}
      {report.unresolved.length > 0 && (
        <ul className="unresolved">
          {report.unresolved.map((u, n) => (
            <li key={n}>{describe(u)}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function DocumentList({
  docs,
  missing,
}: {
  docs: Doc[];
  missing: Missing | null;
}) {
  return (
    <div className="card">
      <h2>Documents</h2>
      {missing && <Report report={missing} />}
      {docs.length === 0 ? (
        <div className="empty">Select a loan file.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>File</th>
              <th>Type</th>
              <th>Conf.</th>
            </tr>
          </thead>
          <tbody>
            {docs.map((d) => (
              <tr key={d.id}>
                <td><code>{d.filename}</code></td>
                <td>
                  {d.doc_type ?? <span className="pill none">unclassified</span>}
                </td>
                <td><code>{d.confidence ?? "-"}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
