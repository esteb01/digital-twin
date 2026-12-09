'use client';

import { useRef, useState } from 'react';
import dynamic from 'next/dynamic';
import Image from 'next/image';
import Twin from '@/components/twin';
import Reveal from '@/components/reveal';
import CvDownload from '@/components/cv-download';
import type { Phase } from '@/components/mascot';

const Mascot = dynamic(() => import('@/components/mascot'), { ssr: false });

const PROJECTS = [
  {
    tag: 'MSc thesis',
    title: 'Surrogate models for a robot arm',
    text: 'Replaced a physics simulator with neural networks: trajectory checks 17,301x faster, R² 0.933. Graded 9.1/10.',
    link: 'See the code on GitHub',
    href: 'https://github.com/esteb01/TFM_Surrogate_Robot',
  },
  {
    tag: 'AWS · RAG · Evals',
    title: 'This digital twin',
    text: 'A chat that answers as me, with retrieval, guardrails and a public test suite that runs on every change.',
    link: 'See the live evals',
    href: '/evals/',
  },
  {
    tag: 'Internship story',
    title: 'Classifying 59,000+ web sessions',
    text: 'Bot detection and traffic forecasting for an institutional client. Told as a story, with no client data.',
    link: 'Jump to the story',
    href: '#story',
  },
];

const STATS = [
  { n: '43', t: 'test questions asked to the twin' },
  { n: '90%', t: 'pass rate needed before any change goes live' },
  { n: '100%', t: 'of prompt-injection tests must pass' },
  { n: '30 days', t: 'until chats with the twin are deleted' },
];

type Kind = 'Work' | 'Study' | 'Project' | 'Training';

const PATH: { years: string; kind: Kind; title: string; text: string }[] = [
  { years: '2026 – now', kind: 'Project', title: 'Independent AI projects and learning', text: 'Keeping up with AI and building with it: new models, LLM apps, evaluation and cloud deployment. This twin is one of them.' },
  { years: '2024 – 2025', kind: 'Work', title: 'AI Engineer Intern · MainStrat', text: 'Machine learning on real web traffic: bot detection, forecasting and explainability.' },
  { years: '2024 – 2026', kind: 'Study', title: 'MSc in Applied AI · Mondragon Unibertsitatea', text: 'Deep learning, applied ML and a thesis on surrogate models for a robot arm.' },
  { years: '2023 – 2024', kind: 'Work', title: 'Software Engineer Trainee (QA) · Getecsa', text: 'Quality assurance for US web platforms, working remotely with an international team.' },
  { years: '2022 – 2023', kind: 'Training', title: 'Front-end program · Oracle Next Education', text: 'Front-end development with HTML, CSS and JavaScript.' },
  { years: '2021', kind: 'Work', title: 'Game Developer Intern · Hammerbyte Games', text: 'Testing and debugging a game built in Unreal Engine 4.' },
  { years: '2017 – 2022', kind: 'Study', title: 'BEng Mechatronics, Robotics and Automation · UDLAP', text: 'Puebla, Mexico. Where the robots come from.' },
];

const SKILLS = ['Python', 'PyTorch', 'LSTM', 'SHAP', 'MLflow', 'AWS', 'Terraform', 'FastAPI', 'Next.js'];

const SCATTER = [
  [20, 30], [52, 92], [88, 24], [120, 70], [150, 110], [180, 40], [210, 96], [240, 28],
  [34, 120], [98, 118], [196, 126], [262, 70], [128, 20], [66, 58], [226, 60], [160, 74],
];

function StoryArt({ step }: { step: 0 | 1 | 2 }) {
  if (step === 0)
    return (
      <svg viewBox="0 0 280 150" role="img" aria-label="Many unidentified dots">
        {SCATTER.map(([x, y], i) => (
          <circle key={i} className="story-dot" style={{ animationDelay: `${i * 60}ms` }} cx={x} cy={y} r="4" fill="var(--ink)" opacity="0.35" />
        ))}
      </svg>
    );
  if (step === 1)
    return (
      <svg viewBox="0 0 280 150" role="img" aria-label="The dots split into two groups, one of them half the total">
        {[[50, 50], [70, 64], [58, 82], [84, 52], [76, 78]].map(([x, y], i) => (
          <circle key={`a${i}`} className="story-dot" style={{ animationDelay: `${i * 80}ms` }} cx={x} cy={y} r="5" fill="var(--accent)" />
        ))}
        {[[190, 40], [210, 56], [198, 76], [224, 48], [214, 82]].map(([x, y], i) => (
          <circle key={`b${i}`} className="story-dot" style={{ animationDelay: `${400 + i * 80}ms` }} cx={x} cy={y} r="5" fill="var(--coral)" />
        ))}
        <rect className="story-bar" x="30" y="112" width="120" height="8" rx="4" fill="var(--accent)" />
        <rect className="story-bar" style={{ animationDelay: '200ms' }} x="170" y="112" width="80" height="8" rx="4" fill="var(--coral)" />
      </svg>
    );
  return (
    <svg viewBox="0 0 280 150" role="img" aria-label="A forecast line following the real traffic curve">
      <path d="M20 120 C60 40 90 130 130 70 S210 30 260 50" fill="none" stroke="var(--ink)" strokeWidth="3" opacity="0.35" strokeLinecap="round" />
      <path className="story-line" d="M20 118 C60 46 92 124 130 72 S210 36 260 52" fill="none" stroke="var(--accent)" strokeWidth="4" strokeDasharray="2 9" strokeLinecap="round" />
    </svg>
  );
}

const STORY = [
  { n: '01', title: '59,000+ unknown sessions', text: 'Web traffic nobody could identify: people, crawlers or something worse.' },
  { n: '02', title: 'Half were scanners', text: 'A classifier showed more than 50% behaved as aggressive scanners, and SHAP explained every call.' },
  { n: '03', title: 'Forecasting a year ahead', text: 'LSTM models predicted 365 days of traffic, up from a weak baseline to R² 0.69.' },
];

export default function Home() {
  const [phase, setPhase] = useState<Phase>('idle');
  const inputRef = useRef<HTMLInputElement>(null);

  return (
    <>
      <a href="#chat" className="skip">
        Skip to the chat
      </a>
      <header className="nav">
        <a href="#top" className="brand">
          Esteban Ruiz
        </a>
        <nav aria-label="Sections">
          <a href="#work">Projects</a>
          <a href="#story">Story</a>
          <a href="#how">How it&apos;s built</a>
          <a href="#path">Path</a>
          <a href="#about">About</a>
        </nav>
        <CvDownload />
      </header>

      <main id="top">
        <section className="band hero" id="chat">
          <div className="wrap hero-grid">
            <div className="hero-text">
              <p className="eyebrow">AI / ML engineer · Bilbao, Spain</p>
              <h1>I build models and ship them.</h1>
              <p className="lead">I&apos;m Esteban, an engineer with an MSc in Applied AI. This site has a twin of me: ask it anything, it answers as me.</p>
              <a href="#work" className="scroll-link">
                See my projects <span aria-hidden="true">↓</span>
              </a>
            </div>
            <div className="hero-stage">
              <div className="stage">
                <Mascot model="quetzal" phase={phase} watch={inputRef} label="The twin's mascot, a small feathered serpent, reacting to the chat" />
              </div>
            </div>
            <div className="hero-chat">
              <Twin onPhase={setPhase} inputRef={inputRef} />
            </div>
          </div>
        </section>

        <section className="band" id="work">
          <Reveal className="wrap">
            <h2>Projects</h2>
            <div className="cards">
              {PROJECTS.map((p) => (
                <article key={p.title} className="card">
                  <span className="tag">{p.tag}</span>
                  <h3>{p.title}</h3>
                  <p>{p.text}</p>
                  <a href={p.href} {...(p.href.startsWith('http') ? { target: '_blank', rel: 'noreferrer' } : {})}>
                    {p.link}
                  </a>
                </article>
              ))}
            </div>
          </Reveal>
        </section>

        <section className="band band-soft" id="story">
          <Reveal className="wrap">
            <h2>A story from MainStrat</h2>
            <p className="sub">An abstract retelling. No client data, no screenshots, only the numbers from my CV.</p>
            <ol className="story">
              {STORY.map((s, i) => (
                <li key={s.n} style={{ transitionDelay: `${i * 150}ms` }}>
                  <div className="story-art">
                    <StoryArt step={i as 0 | 1 | 2} />
                  </div>
                  <span className="step">{s.n}</span>
                  <h3>{s.title}</h3>
                  <p>{s.text}</p>
                </li>
              ))}
            </ol>
          </Reveal>
        </section>

        <section className="band" id="how">
          <Reveal className="wrap">
            <h2>How this twin is built</h2>
            <p className="sub">It runs on AWS with retrieval over my real documents. Every change has to pass a public test suite before it goes live.</p>
            <div className="stats">
              {STATS.map((s) => (
                <div key={s.n} className="stat">
                  <strong>{s.n}</strong>
                  <span>{s.t}</span>
                </div>
              ))}
            </div>
            <p className="more">
              <a href="/evals/">Open the live evals</a> · <a href="https://github.com/esteb01/digital-twin" target="_blank" rel="noreferrer">Read the code on GitHub</a>
            </p>
          </Reveal>
        </section>

        <section className="band band-soft" id="path">
          <Reveal className="wrap">
            <div className="path-grid">
              <div className="path-side">
                <h2>My path</h2>
                <p className="sub">Studies, work and projects in one line, newest first.</p>
                <div className="stage stage-small">
                  <Mascot model="axolotl" entrance label="A small axolotl mascot that swims in when this section appears" />
                </div>
              </div>
              <div>
                <ol className="timeline">
                  {PATH.map((row) => (
                    <li key={row.title}>
                      <span className="years">{row.years}</span>
                      <div className="entry">
                        <span className={`kind kind-${row.kind.toLowerCase()}`}>{row.kind}</span>
                        <h3>{row.title}</h3>
                        <p>{row.text}</p>
                      </div>
                    </li>
                  ))}
                </ol>
                <ul className="skills" aria-label="Skills">
                  {SKILLS.map((s) => (
                    <li key={s}>{s}</li>
                  ))}
                </ul>
              </div>
            </div>
          </Reveal>
        </section>

        <section className="band" id="about">
          <Reveal className="wrap about">
            <Image src="/esteban.jpg" alt="Portrait of Esteban Ruiz" width={240} height={240} className="portrait" />
            <div>
              <h2>About me</h2>
              <p className="sub">I like learning new things fast and building things that actually run. Mexican, now based in Bilbao.</p>
              <div className="actions">
                <a className="btn" href="https://www.linkedin.com/in/estebanruizh" target="_blank" rel="noreferrer">
                  LinkedIn
                </a>
                <a className="btn btn-outline" href="https://github.com/esteb01" target="_blank" rel="noreferrer">
                  GitHub
                </a>
                <a className="btn btn-outline" href="mailto:estebanruiz435@gmail.com">
                  estebanruiz435@gmail.com
                </a>
              </div>
            </div>
          </Reveal>
        </section>
      </main>

      <footer className="footer">
        © 2026 Esteban Ruiz · Chats with the twin are deleted after 30 days · <a href="https://github.com/esteb01/digital-twin" target="_blank" rel="noreferrer">Source on GitHub</a>
      </footer>
    </>
  );
}
