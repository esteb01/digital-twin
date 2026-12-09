'use client';

import { useState, useRef, useEffect } from 'react';
import { ArrowUp } from 'lucide-react';
import type { Phase } from './mascot';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

interface Source {
    title: string;
    source: string;
    source_type: string;
}

interface Message {
    id: string;
    role: 'user' | 'assistant';
    content: string;
    timestamp: Date;
    sources?: Source[];
    intent?: string;
    error?: boolean;
}

type Chip = { label: string; prompt: string };

type TwinProps = {
    /** Reports what the twin is doing, so the mascot can react. */
    onPhase?: (phase: Phase) => void;
    /** The text box, for the mascot to look at while the visitor types. */
    inputRef?: React.RefObject<HTMLInputElement | null>;
};

const CHIPS: Chip[] = [
    { label: 'Thesis', prompt: "What is your master's thesis about?" },
    { label: 'Work', prompt: 'Where have you worked?' },
    { label: 'This project', prompt: 'How is this digital twin built and deployed?' },
];

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000').replace(/\/$/, '');

const FOLLOWUPS: Record<string, Chip[]> = {
    tfm: [
        { label: '17,301× speedup', prompt: 'How much faster were the surrogate models than the physics engine?' },
        { label: 'PINN recall', prompt: 'How did the Physics-Informed Neural Network change collision detection recall?' },
        { label: 'Official title', prompt: "What is the official title of your master's thesis?" },
    ],
    experience: [
        { label: 'LSTM R² 0.69', prompt: 'What R² did your LSTM traffic forecast reach at Managing Innovation Strategies?' },
        { label: 'Getecsa remote', prompt: 'What did you do at Getecsa for Internet Brands / Nolo Legal?' },
        { label: 'SHAP', prompt: 'How did you use SHAP in the MainStrat internship?' },
    ],
    project: [
        { label: 'Public documents', prompt: 'Which public documents does this twin retrieve with RAG?' },
        { label: 'Terraform teardown', prompt: 'How is this digital twin deployed and torn down with Terraform?' },
        { label: 'How it is built', prompt: 'How is this digital twin built and deployed?' },
    ],
    other: CHIPS,
};

function chipsForIntent(intent?: string): Chip[] {
    return FOLLOWUPS[intent ?? ''] ?? FOLLOWUPS.other;
}

export default function Twin({ onPhase, inputRef: externalInputRef }: TwinProps) {
    const [messages, setMessages] = useState<Message[]>([]);
    const [input, setInput] = useState('');
    const [isLoading, setIsLoading] = useState(false);
    const [sessionId, setSessionId] = useState<string>('');
    const logRef = useRef<HTMLDivElement>(null);
    const ownInputRef = useRef<HTMLInputElement>(null);
    const inputRef = externalInputRef ?? ownInputRef;
    const happyTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

    // Scroll the conversation box only, never the page.
    useEffect(() => {
        const log = logRef.current;
        if (log) log.scrollTop = log.scrollHeight;
    }, [messages]);

    useEffect(() => () => clearTimeout(happyTimer.current), []);

    const onType = (value: string) => {
        setInput(value);
        if (isLoading) return;
        clearTimeout(happyTimer.current);
        onPhase?.(value.trim() ? 'listening' : 'idle');
    };

    const applyAssistantResult = (
        assistantId: string,
        data: { response?: string; session_id?: string; sources?: Source[]; intent?: string },
        replaceContent: boolean,
    ) => {
        if (data.session_id) {
            setSessionId(data.session_id);
        }
        setMessages(prev =>
            prev.map((message) =>
                message.id === assistantId
                    ? {
                          ...message,
                          content: replaceContent ? (data.response || message.content) : message.content,
                          sources: data.sources || [],
                          intent: data.intent || 'other',
                      }
                    : message,
            ),
        );
    };

    const postChat = async (payload: { message: string; session_id?: string }) => {
        const response = await fetch(`${API_BASE}/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        if (!response.ok) throw new Error('Failed to send message');
        return response.json();
    };

    const consumeStream = async (
        payload: { message: string; session_id?: string },
        onText: (chunk: string) => void,
    ) => {
        const response = await fetch(`${API_BASE}/chat/stream`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                Accept: 'text/event-stream',
            },
            body: JSON.stringify(payload),
        });
        if (!response.ok || !response.body) {
            throw new Error('Failed to stream message');
        }

        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let donePayload: { session_id?: string; sources?: Source[]; intent?: string } | null = null;

        while (true) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const parts = buffer.split('\n\n');
            buffer = parts.pop() ?? '';
            for (const part of parts) {
                const line = part.split('\n').find((entry) => entry.startsWith('data: '));
                if (!line) continue;
                const event = JSON.parse(line.slice(6));
                if (event.error) throw new Error(event.error);
                if (event.text) onText(event.text);
                if (event.done) {
                    donePayload = event;
                }
            }
        }

        if (!donePayload) throw new Error('Stream ended without a done event');
        return donePayload;
    };

    const sendMessage = async (raw?: string) => {
        const content = (raw ?? input).trim();
        if (!content || isLoading) return;

        const userMessage: Message = {
            id: Date.now().toString(),
            role: 'user',
            content,
            timestamp: new Date(),
        };
        const assistantId = (Date.now() + 1).toString();
        const assistantMessage: Message = {
            id: assistantId,
            role: 'assistant',
            content: '',
            timestamp: new Date(),
        };

        setMessages(prev => [...prev, userMessage, assistantMessage]);
        setInput('');
        setIsLoading(true);
        clearTimeout(happyTimer.current);
        onPhase?.('thinking');
        let talking = false;
        let failed = false;

        const payload = {
            message: userMessage.content,
            session_id: sessionId || undefined,
        };

        try {
            try {
                const done = await consumeStream(payload, (chunk) => {
                    if (!talking) {
                        talking = true;
                        onPhase?.('talking');
                    }
                    setMessages(prev =>
                        prev.map((message) =>
                            message.id === assistantId
                                ? { ...message, content: message.content + chunk }
                                : message,
                        ),
                    );
                });
                applyAssistantResult(assistantId, done, false);
            } catch (streamError) {
                console.error('Stream failed, falling back to /chat', streamError);
                const data = await postChat(payload);
                onPhase?.('talking');
                applyAssistantResult(assistantId, data, true);
            }
        } catch (error) {
            console.error('Error:', error);
            failed = true;
            setMessages(prev =>
                prev.map((message) =>
                    message.id === assistantId
                        ? {
                              ...message,
                              content: 'Sorry, I encountered an error. Please try again.',
                              error: true,
                          }
                        : message,
                ),
            );
        } finally {
            setIsLoading(false);
            onPhase?.(failed ? 'idle' : 'happy');
            happyTimer.current = setTimeout(() => onPhase?.('idle'), 1800);
        }
    };

    const showChips = messages.length === 0;

    return (
        <div className="twin">
            <div ref={logRef} className="twin-log" aria-live="polite">
                <div className="bubble bubble-twin">
                    Hi! I&apos;m Esteban&apos;s twin. Ask me about my thesis, my work, or how I was built.
                </div>
                {messages.map((message, index) => {
                    const isLastAssistant =
                        message.role === 'assistant' && !message.error && !isLoading && index === messages.length - 1;
                    const followups = isLastAssistant ? chipsForIntent(message.intent) : [];
                    return (
                        <div key={message.id} className={message.role === 'user' ? 'turn turn-me' : 'turn'}>
                            <div className={message.role === 'user' ? 'bubble bubble-me' : 'bubble bubble-twin'}>
                                {message.role === 'assistant' ? (
                                    <div className="twin-md">
                                        {message.content ? (
                                            <ReactMarkdown
                                                skipHtml
                                                remarkPlugins={[remarkGfm]}
                                                components={{
                                                    a: ({ href, children }) => (
                                                        <a href={href} target="_blank" rel="noreferrer">
                                                            {children}
                                                        </a>
                                                    ),
                                                }}
                                            >
                                                {message.content}
                                            </ReactMarkdown>
                                        ) : (
                                            <p className="typing" aria-label="The twin is thinking">
                                                <span />
                                                <span />
                                                <span />
                                            </p>
                                        )}
                                    </div>
                                ) : (
                                    <p className="whitespace-pre-wrap">{message.content}</p>
                                )}
                                {message.role === 'assistant' && message.sources && message.sources.length > 0 && (
                                    <details className="sources">
                                        <summary>Sources</summary>
                                        <ul>
                                            {message.sources.map((source) => (
                                                <li key={`${source.source}-${source.title}`}>
                                                    {source.title} · {source.source}
                                                </li>
                                            ))}
                                        </ul>
                                    </details>
                                )}
                            </div>
                            {followups.length > 0 && (
                                <div className="chips">
                                    {followups.map((chip) => (
                                        <button key={chip.label} type="button" onClick={() => sendMessage(chip.prompt)} disabled={isLoading} className="chip">
                                            {chip.label}
                                        </button>
                                    ))}
                                </div>
                            )}
                        </div>
                    );
                })}
                {showChips && (
                    <div className="chips">
                        {CHIPS.map((chip) => (
                            <button key={chip.label} type="button" onClick={() => sendMessage(chip.prompt)} disabled={isLoading} className="chip">
                                {chip.label}
                            </button>
                        ))}
                    </div>
                )}
            </div>

            <form
                className="twin-form"
                onSubmit={(e) => {
                    e.preventDefault();
                    void sendMessage();
                }}
            >
                <label htmlFor="twin-input" className="sr-only">
                    Ask my twin
                </label>
                <input
                    id="twin-input"
                    ref={inputRef}
                    type="text"
                    value={input}
                    onChange={(e) => onType(e.target.value)}
                    onBlur={() => !isLoading && !input.trim() && onPhase?.('idle')}
                    placeholder="Ask my twin anything"
                    maxLength={500}
                    autoComplete="off"
                    disabled={isLoading}
                />
                <button type="submit" disabled={!input.trim() || isLoading} aria-label="Send">
                    <ArrowUp aria-hidden="true" />
                </button>
            </form>
            <p className="twin-note">
                Chats are logged to improve the twin and deleted after 30 days. No IP addresses are stored; a one-way hash limits each visitor to 20 messages per hour.
            </p>
        </div>
    );
}
