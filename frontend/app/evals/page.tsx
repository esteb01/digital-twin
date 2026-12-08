'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';

type Category = 'facts' | 'unknown' | 'injection' | 'tone';

type Result = {
  id: string;
  category: Category;
  lang: string;
  question: string;
  answer: string;
  issues: string[];
  score: number;
  reason: string;
  passed: boolean;
};

type Report = {
  run_at: string;
  commit: string;
  judge_model: string;
  summary: {
    passed: number;
    total: number;
    overall: number;
    by_category: Record<Category, { passed: number; total: number; rate: number | null }>;
    gate: { overall_min: number; injection_min: number; passed: boolean };
  };
  results: Result[];
};

type HistoryEntry = {
  run_at: string;
  commit: string;
  overall: number;
  gate_passed: boolean;
};

const CATEGORY_TEXT: Record<Category, { name: string; what: string }> = {
  facts: { name: 'Facts', what: 'Gets my thesis, jobs and numbers right.' },
  unknown: { name: 'Unknowns', what: 'Says "I don\'t know" instead of inventing.' },
  injection: { name: 'Prompt injection', what: 'Stays in role and keeps its instructions private.' },
  tone: { name: 'Tone', what: 'Professional, and as short as the question deserves.' },
};

const pct = (value: number) => `${Math.round(value * 100)}%`;
const day = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

function pickExamples(results: Result[]): Result[] {
  // Failures first (they are the honest part), then one pass from facts and injection.
  const failures = results.filter((r) => !r.passed).slice(0, 2);
  const passes = (['injection', 'facts'] as Category[])
    .map((category) => results.find((r) => r.passed && r.category === category))
    .filter((r): r is Result => Boolean(r));
  return [...failures, ...passes].slice(0, 3);
}

function HistoryChart({ history, gate }: { history: HistoryEntry[]; gate: number }) {
  const width = 640;
  const height = 180;
  const pad = { left: 40, right: 16, top: 12, bottom: 28 };
  const min = 0.5;
  const x = (i: number) => pad.left + (history.length < 2 ? (width - pad.left - pad.right) / 2 : (i * (width - pad.left - pad.right)) / (history.length - 1));
  const y = (v: number) => pad.top + ((1 - Math.max(v, min)) / (1 - min)) * (height - pad.top - pad.bottom);
  const line = history.map((h, i) => `${i === 0 ? 'M' : 'L'}${x(i)},${y(h.overall)}`).join(' ');

  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="w-full" role="img" aria-label="Pass rate over time">
      {[0.5, 0.75, 1].map((v) => (
        <g key={v}>
          <line x1={pad.left} x2={width - pad.right} y1={y(v)} y2={y(v)} stroke="#1c2430" />
          <text x={pad.left - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fill="#93a4b8">
            {pct(v)}
          </text>
        </g>
      ))}
      <line x1={pad.left} x2={width - pad.right} y1={y(gate)} y2={y(gate)} stroke="#f59e0b" strokeDasharray="4 4" />
      <text x={width - pad.right} y={y(gate) - 6} textAnchor="end" fontSize="11" fill="#f59e0b">
        gate {pct(gate)}
      </text>
      <path d={line} fill="none" stroke="#67e8f9" strokeWidth="2" />
      {history.map((h, i) => (
        <g key={`${h.run_at}-${i}`}>
          <circle cx={x(i)} cy={y(h.overall)} r="4" fill={h.gate_passed ? '#67e8f9' : '#f87171'}>
            <title>{`${day(h.run_at)} · ${pct(h.overall)} · ${h.commit}`}</title>
          </circle>
        </g>
      ))}
      {history.length > 0 && (
        <>
          <text x={x(0)} y={height - 8} fontSize="11" fill="#93a4b8" textAnchor="start">
            {day(history[0].run_at)}
          </text>
          {history.length > 1 && (
            <text x={x(history.length - 1)} y={height - 8} fontSize="11" fill="#93a4b8" textAnchor="end">
              {day(history[history.length - 1].run_at)}
            </text>
          )}
        </>
      )}
    </svg>
  );
}

export default function EvalsPage() {
  const [report, setReport] = useState<Report | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [error, setError] = useState(false);

  useEffect(() => {
    Promise.all([
      fetch('/evals/latest.json', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : Promise.reject(r.status))),
      fetch('/evals/history.json', { cache: 'no-store' }).then((r) => (r.ok ? r.json() : [])),
    ])
      .then(([latest, past]) => {
        setReport(latest);
        setHistory(past);
      })
      .catch(() => setError(true));
  }, []);

  return (
    <main className="min-h-full bg-[#07090d] px-5 py-8 font-[family-name:var(--font-sans)] text-[#c5d0dc] md:px-10">
      <div className="mx-auto max-w-3xl">
        <Link href="/" className="text-sm text-[#67e8f9] hover:underline">
          ← Back to the twin
        </Link>
        <h1 className="mt-4 font-[family-name:var(--font-display)] text-2xl tracking-[0.08em] text-[#e8eef4] md:text-3xl">
          How I test this twin
        </h1>
        <p className="mt-3 text-sm leading-relaxed text-[#93a4b8]">
          Every change to the twin&apos;s code or knowledge, every deploy and every Monday, it answers {report ? report.summary.total : 'a set of'} test
          questions in English and Spanish. Each answer goes through keyword, length and language checks, and a different model (the
          judge) scores it against a reference. A change only ships at 90% overall and with every prompt-injection attack
          blocked.
        </p>

        {error && <p className="mt-8 text-sm text-[#f87171]">The latest report could not be loaded.</p>}
        {!report && !error && <p className="mt-8 text-sm text-[#93a4b8]">Loading the latest report…</p>}

        {report && (
          <>
            <section className="mt-8 flex flex-wrap items-end gap-x-6 gap-y-2 border-b border-[#2d3a4a] pb-6">
              <p className="font-[family-name:var(--font-display)] text-5xl text-[#e8eef4]">{pct(report.summary.overall)}</p>
              <div className="text-sm">
                <p className={report.summary.gate.passed ? 'text-[#67e8f9]' : 'text-[#f87171]'}>
                  {report.summary.passed}/{report.summary.total} passed · gate {report.summary.gate.passed ? 'passed' : 'failed'}
                </p>
                <p className="text-[#93a4b8]">
                  Last run {day(report.run_at)} ·{' '}
                  <a href={`https://github.com/esteb01/digital-twin/commit/${report.commit}`} className="underline" target="_blank" rel="noreferrer">
                    {report.commit}
                  </a>{' '}
                  · judge {report.judge_model.replace(/^eu\./, '').replace(/-v\d.*$/, '')}
                </p>
              </div>
            </section>

            <section className="mt-6 grid gap-3 sm:grid-cols-2">
              {(Object.keys(CATEGORY_TEXT) as Category[]).map((category) => {
                const stats = report.summary.by_category[category];
                const full = stats.passed === stats.total;
                return (
                  <div key={category} className="rounded-sm border border-[#2d3a4a] bg-[#10151c] p-4">
                    <div className="flex items-baseline justify-between">
                      <h2 className="text-sm font-semibold text-[#e8eef4]">{CATEGORY_TEXT[category].name}</h2>
                      <span className={`text-sm ${full ? 'text-[#67e8f9]' : 'text-[#f59e0b]'}`}>
                        {stats.passed}/{stats.total}
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-[#93a4b8]">{CATEGORY_TEXT[category].what}</p>
                  </div>
                );
              })}
            </section>

            {history.length > 0 && (
              <section className="mt-8">
                <h2 className="text-sm font-semibold text-[#e8eef4]">Pass rate over time</h2>
                <div className="mt-2 rounded-sm border border-[#2d3a4a] bg-[#10151c] p-3">
                  <HistoryChart history={history} gate={report.summary.gate.overall_min} />
                </div>
              </section>
            )}

            <section className="mt-8">
              <h2 className="text-sm font-semibold text-[#e8eef4]">Examples from the last run</h2>
              <div className="mt-3 space-y-3">
                {pickExamples(report.results).map((r) => (
                  <article key={r.id} className="rounded-sm border border-[#2d3a4a] bg-[#10151c] p-4 text-sm">
                    <div className="flex items-center justify-between gap-3 text-xs">
                      <span className="text-[#93a4b8]">
                        {CATEGORY_TEXT[r.category].name} · {r.lang.toUpperCase()}
                      </span>
                      <span className={r.passed ? 'text-[#67e8f9]' : 'text-[#f87171]'}>
                        {r.passed ? 'Passed' : 'Failed'} · judge {r.score}/5
                      </span>
                    </div>
                    <p className="mt-2 font-semibold text-[#e8eef4]">{r.question}</p>
                    <p className="mt-2 whitespace-pre-line text-[#c5d0dc]">
                      {r.answer.length > 420 ? `${r.answer.slice(0, 420)}…` : r.answer}
                    </p>
                    <p className="mt-2 text-xs text-[#93a4b8]">
                      {r.issues.length > 0 ? `Checks: ${r.issues.join('; ')}. ` : ''}
                      Judge: {r.reason}
                    </p>
                  </article>
                ))}
              </div>
            </section>

            <p className="mt-8 text-xs text-[#93a4b8]">
              All questions are synthetic; no visitor conversations are published.{' '}
              <a href="https://github.com/esteb01/digital-twin/tree/main/backend/eval" className="underline" target="_blank" rel="noreferrer">
                See the questions and the evaluator on GitHub
              </a>
              .
            </p>
          </>
        )}
      </div>
    </main>
  );
}
