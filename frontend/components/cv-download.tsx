'use client';

import { useEffect, useRef, useState } from 'react';

const FILES = [
  { label: 'English', href: '/cv/Esteban_Ruiz_Resume_EN.pdf' },
  { label: 'Español', href: '/cv/Esteban_Ruiz_CV_ES.pdf' },
];

/** "Download CV" asks for the language, then downloads that PDF. */
export default function CvDownload({ variant = 'solid' }: { variant?: 'solid' | 'outline' }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
    };
  }, [open]);

  return (
    <div className="cv" ref={ref}>
      <button type="button" className={variant === 'solid' ? 'btn' : 'btn btn-outline'} aria-expanded={open} aria-haspopup="true" onClick={() => setOpen((o) => !o)}>
        Download CV
      </button>
      {open && (
        <div className="cv-menu" role="menu" aria-label="Choose a language">
          <p>Which language?</p>
          {FILES.map((f) => (
            <a key={f.href} role="menuitem" href={f.href} download onClick={() => setOpen(false)}>
              {f.label}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
