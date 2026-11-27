import { useEffect, useState } from "react";
import LoanList from "./components/LoanList";
import DocumentList from "./components/DocumentList";
import {
  listLoans,
  getLoan,
  getMissing,
  classifyPending,
  type Loan,
  type Doc,
  type Missing,
} from "./lib/api";

export default function App() {
  const [loans, setLoans] = useState<Loan[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [missing, setMissing] = useState<Missing | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    listLoans().then(setLoans).catch((e) => setError(String(e)));
  }, []);

  useEffect(() => {
    if (selected === null) return;
    let stale = false;
    setDocs([]);
    setMissing(null);
    getLoan(selected)
      .then((l) => !stale && setDocs(l.documents))
      .catch(() => !stale && setDocs([]));
    getMissing(selected)
      .then((m) => !stale && setMissing(m))
      .catch(() => !stale && setMissing(null));
    return () => {
      stale = true;
    };
  }, [selected, refreshKey]);

  async function runClassifier() {
    setBusy(true);
    setResult(null);
    setError(null);
    try {
      const { classified, failed } = await classifyPending();
      // Say what happened. Most of what this changes is not on screen -- the
      // loan list shows counts, not types -- so without this the button looks
      // like it did nothing.
      const plural = (n: number) => `${n} document${n === 1 ? "" : "s"}`;
      const parts = [];
      if (classified.length > 0) parts.push(`Classified ${plural(classified.length)}.`);
      if (failed.length > 0)
        parts.push(
          `${plural(failed.length)} could not be classified and ${
            failed.length === 1 ? "is" : "are"
          } still unclassified.`
        );
      setResult(
        parts.length === 0
          ? "Nothing to classify. Everything already has a type."
          : parts.join(" ")
      );
      setRefreshKey((k) => k + 1);
      setLoans(await listLoans());
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="wrap">
      <h1>Loan Intake Triage</h1>
      <p className="sub">
        Documents arrive against a loan file, get classified, and the file is
        checked against a per-product checklist.
      </p>

      {error && (
        <div className="card" style={{ marginBottom: 18, padding: "12px 14px" }}>
          <code>{error}</code>
        </div>
      )}

      <div className="actions">
        <button onClick={runClassifier} disabled={busy}>
          {busy ? "Classifying…" : "Classify unclassified documents"}
        </button>
        {result && <span className="result">{result}</span>}
      </div>

      <div className="grid">
        <LoanList loans={loans} selected={selected} onSelect={setSelected} />
        <DocumentList docs={docs} missing={missing} />
      </div>
    </div>
  );
}
