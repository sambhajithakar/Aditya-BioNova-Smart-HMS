"use client";

/**
 * M9.9 paper-document OCR: photo/scan → draft text read on this server →
 * the clinician compares it with the paper, corrects it and accepts (or
 * discards). Nothing enters the record without that review; the image is not
 * stored.
 */
import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { AiFeatureGate } from "@/components/AiCommon";
import { PatientPicker } from "@/components/PatientPicker";
import { Messages, useAction } from "@/components/Saas";
import { api } from "@/lib/api";
import { useLang } from "@/lib/lang";
import { OCR_LANGS, OcrExtraction, confidenceLevel, fileToBase64, MAX_OCR_BYTES } from "@/lib/ocr";

function OcrBody() {
  const { t } = useLang();
  const { busy, error, notice, setNotice, act } = useAction();
  const [patientId, setPatientId] = useState("");
  const [title, setTitle] = useState("");
  const [langs, setLangs] = useState<string[]>(["en"]);
  const [file, setFile] = useState<File | null>(null);
  const [current, setCurrent] = useState<OcrExtraction | null>(null);
  const [text, setText] = useState("");
  const [compared, setCompared] = useState(false);
  const [reason, setReason] = useState("");
  const [history, setHistory] = useState<OcrExtraction[]>([]);

  const loadHistory = useCallback(async (pid: string) => {
    if (!pid) return setHistory([]);
    setHistory(await api.get<OcrExtraction[]>(`/ai/ocr?patient_id=${encodeURIComponent(pid)}`));
  }, []);

  useEffect(() => {
    void loadHistory(patientId);
  }, [patientId, loadHistory]);

  async function read() {
    if (!file || !patientId || !title.trim() || langs.length === 0) return;
    if (file.size > MAX_OCR_BYTES) {
      setNotice(t("ocTooLarge"));
      return;
    }
    await act(async () => {
      const image_base64 = await fileToBase64(file);
      const x = await api.post<OcrExtraction>("/ai/ocr", {
        patient_id: patientId, title: title.trim(), languages: langs, image_base64,
      });
      setCurrent(x);
      setText(x.draft_text);
      setCompared(false);
      await loadHistory(patientId);
    });
  }

  async function decide(kind: "accept" | "discard") {
    if (!current) return;
    await act(async () => {
      const body = kind === "accept"
        ? { reviewed_text: text, compared_with_original: compared }
        : { reason: reason.trim() };
      await api.post<OcrExtraction>(`/ai/ocr/${current.id}/${kind}`, body);
      setNotice(t(kind === "accept" ? "ocAccepted" : "ocDiscarded"));
      setCurrent(null);
      setText("");
      setReason("");
      setFile(null);
      await loadHistory(patientId);
    });
  }

  const level = current ? confidenceLevel(current.mean_confidence) : null;
  return (
    <>
      <p className="muted">{t("ocIntro")}</p>
      <Messages error={error} notice={notice} />
      <section className="card" style={{ display: "grid", gap: "0.6rem" }}>
        <div className="field">
          <label htmlFor="oc-patient">{t("ocPatient")}</label>
          <PatientPicker id="oc-patient" value={patientId} onChange={(id) => setPatientId(id)} />
        </div>
        <div className="field">
          <label htmlFor="oc-title">{t("ocDocTitle")}</label>
          <input id="oc-title" value={title} maxLength={160} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <fieldset className="field">
          <legend>{t("ocLanguages")}</legend>
          {OCR_LANGS.map(([code, label]) => (
            <label key={code} style={{ marginRight: "1rem" }}>
              <input
                type="checkbox"
                checked={langs.includes(code)}
                onChange={(e) =>
                  setLangs((l) => (e.target.checked ? [...l, code] : l.filter((x) => x !== code)))
                }
              />{" "}
              {label}
            </label>
          ))}
        </fieldset>
        <div className="field">
          <label htmlFor="oc-file">{t("ocImage")}</label>
          <input
            id="oc-file"
            type="file"
            accept="image/png,image/jpeg"
            capture="environment"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          />
        </div>
        <button
          type="button"
          disabled={busy || !file || !patientId || !title.trim() || langs.length === 0}
          onClick={() => void read()}
        >
          {busy && !current ? t("ocReading") : t("ocRead")}
        </button>
      </section>

      {current && (
        <section className="card" style={{ marginTop: "1rem", display: "grid", gap: "0.6rem" }}>
          <h2 style={{ margin: 0 }}>{current.title}</h2>
          <p>
            {t("ocConfidence")}: <strong>{current.mean_confidence ?? "—"}</strong>
            {level === "low" && <span className="error" role="alert"> — {t("ocLowConfidence")}</span>}
          </p>
          {current.low_confidence_words.length > 0 && (
            <div>
              <div className="muted">{t("ocUnsure")}</div>
              <div data-testid="oc-unsure">
                {current.low_confidence_words.map((w) => (
                  <mark key={w} style={{ marginRight: "0.4rem" }}>{w}</mark>
                ))}
              </div>
            </div>
          )}
          <div className="field">
            <label htmlFor="oc-text">{t("ocDraft")}</label>
            <textarea id="oc-text" rows={14} value={text} onChange={(e) => setText(e.target.value)} />
          </div>
          <label>
            <input type="checkbox" checked={compared} onChange={(e) => setCompared(e.target.checked)} />{" "}
            {t("ocCompared")}
          </label>
          <button type="button" disabled={busy || !compared || !text.trim()} onClick={() => void decide("accept")}>
            {t("ocAccept")}
          </button>
          <div className="field">
            <label htmlFor="oc-reason">{t("ocDiscardReason")}</label>
            <input id="oc-reason" value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} />
          </div>
          <button
            type="button"
            className="secondary"
            disabled={busy || reason.trim().length < 3}
            onClick={() => void decide("discard")}
          >
            {t("ocDiscard")}
          </button>
        </section>
      )}

      {patientId && (
        <section className="card" style={{ marginTop: "1rem" }}>
          <h2 style={{ marginTop: 0 }}>{t("ocHistory")}</h2>
          {history.length === 0 ? (
            <p className="muted">{t("ocNone")}</p>
          ) : (
            <ul>
              {history.map((h) => (
                <li key={h.id}>
                  <strong>{h.title}</strong> — {new Date(h.created_at).toLocaleString()} —{" "}
                  {t(h.status === "accepted" ? "ocAccepted" : h.status === "discarded" ? "ocDiscarded" : "ocPending")}
                  {h.reviewed_text && <pre style={{ whiteSpace: "pre-wrap" }}>{h.reviewed_text}</pre>}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}

export default function OcrPage() {
  const { t } = useLang();
  return (
    <AppShell active="aiOcr">
      <main className="page">
        <h1 style={{ marginTop: 0 }}>{t("ocTitle")}</h1>
        <AiFeatureGate feature="ai_document">
          <OcrBody />
        </AiFeatureGate>
      </main>
    </AppShell>
  );
}
