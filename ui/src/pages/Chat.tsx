import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import {
  Bot,
  BookOpen,
  ChevronDown,
  CircleHelp,
  Loader2,
  MessageSquarePlus,
  Send,
  Sparkles,
  User,
} from 'lucide-react'

import AnswerMarkdown from '../components/chat/AnswerMarkdown'
import askService from '../services/askService'
import type { ApiError } from '../services/api'
import knowledgeBaseService from '../services/knowledgeBaseService'
import type {
  AskResponse,
  KnowledgeBase,
  SearchResult,
} from '../types/api'

interface ConversationMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  answerable?: boolean
  sources?: SearchResult[]
}

function getAskError(error: unknown): { message: string; canRetry: boolean } {
  const apiError = error instanceof Error ? error as ApiError : undefined
  const status = apiError?.status
  if (status === 504 || apiError?.kind === 'timeout') {
    return {
      message: 'The answer took too long. Retry or ask a more focused question.',
      canRetry: true,
    }
  }
  if (apiError?.kind === 'network') {
    return {
      message: 'Could not reach the local API. Check that the backend is running, then retry.',
      canRetry: true,
    }
  }
  if (status === 503 && /index (?:is )?(?:not built|unavailable)/i.test(apiError?.message ?? '')) {
    return {
      message: 'This knowledge base needs a working search index. Check document indexing before retrying.',
      canRetry: true,
    }
  }
  if (status === 404) {
    return {
      message: 'The selected knowledge base was not found. Reload the page and select another one.',
      canRetry: false,
    }
  }
  if (status === 400 || status === 422) {
    return {
      message: 'The question could not be processed. Check the question and selected knowledge base.',
      canRetry: false,
    }
  }
  return {
    message: apiError?.message || 'The assistant could not complete the request.',
    canRetry: true,
  }
}

function Citation({ source, id, number }: { source: SearchResult; id: string; number: number }) {
  const heading = source.heading_path.join(' / ')

  return (
    <details id={id} className="scroll-mt-4 rounded-lg border border-[var(--border)] bg-[var(--background)]">
      <summary className="flex cursor-pointer list-none flex-col gap-2 rounded-lg p-3 focus-visible:outline-2 focus-visible:outline-blue-400 sm:flex-row sm:items-center sm:justify-between">
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-slate-200">
            <span className="mr-2 text-blue-300">[S{number}]</span>
            {source.source || 'Source'}
          </span>
          {heading && (
            <span className="mt-1 block truncate text-xs text-slate-500">
              {heading}
            </span>
          )}
        </span>
        <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">
          <span>Chunk {source.chunk_id}</span>
          <ChevronDown size={14} />
        </span>
      </summary>
      <div className="border-t border-[var(--border)] px-3 py-3">
        <p className="whitespace-pre-wrap break-words text-sm leading-6 text-slate-300">
          {source.text}
        </p>
        <p className="mt-3 text-xs text-slate-500">
          Relevance score: {source.score.toFixed(3)}
        </p>
      </div>
    </details>
  )
}

function AssistantResponse({ message }: { message: ConversationMessage }) {
  const sources = message.sources ?? []
  const sourceIds = sources.map((_, index) => `source-${message.id}-${index + 1}`)

  return (
    <div className="flex min-w-0 items-start gap-3">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-500/10 text-blue-400">
        <Bot size={19} />
      </div>
      <div className="min-w-0 flex-1 space-y-3">
        {message.answerable === false && (
          <div className="flex items-center gap-2 text-sm font-medium text-amber-300">
            <CircleHelp size={16} />
            Insufficient evidence
          </div>
        )}
        <AnswerMarkdown content={message.content} sourceIds={message.answerable ? sourceIds : []} />
        {sources.length > 0 && (
          <div className="space-y-2">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Sources
            </h3>
            {sources.map((source, index) => (
              <Citation key={sourceIds[index]} id={sourceIds[index]} number={index + 1} source={source} />
            ))}
          </div>
        )}
        {message.answerable === true && sources.length === 0 && (
          <p className="text-xs text-slate-500">
            No source passages were returned.
          </p>
        )}
      </div>
    </div>
  )
}

function createMessageId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`
}

export default function Chat() {
  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([])
  const [selectedKbId, setSelectedKbId] = useState('')
  const [knowledgeBasesLoading, setKnowledgeBasesLoading] = useState(true)
  const [knowledgeBaseError, setKnowledgeBaseError] = useState('')
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<ConversationMessage[]>([])
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState('')
  const [retryQuestion, setRetryQuestion] = useState<string | null>(null)
  const endOfMessagesRef = useRef<HTMLDivElement>(null)
  const pendingRequestRef = useRef<AbortController | null>(null)
  const mountedRef = useRef(false)
  const knowledgeBaseRequestIdRef = useRef(0)

  useEffect(() => {
    mountedRef.current = true
    const requestId = ++knowledgeBaseRequestIdRef.current
    void knowledgeBaseService
      .getAll()
      .then((values) => {
        if (!mountedRef.current || requestId !== knowledgeBaseRequestIdRef.current) {
          return
        }
        setKnowledgeBases(values)
        setSelectedKbId((current) =>
          values.some((knowledgeBase) => knowledgeBase.id === current)
            ? current
            : '',
        )
      })
      .catch((error: unknown) => {
        if (mountedRef.current && requestId === knowledgeBaseRequestIdRef.current) {
          setKnowledgeBases([])
          setSelectedKbId('')
          setKnowledgeBaseError(
            error instanceof Error ? error.message : 'Failed to load knowledge bases.',
          )
        }
      })
      .finally(() => {
        if (mountedRef.current && requestId === knowledgeBaseRequestIdRef.current) {
          setKnowledgeBasesLoading(false)
        }
      })
    return () => {
      mountedRef.current = false
      knowledgeBaseRequestIdRef.current += 1
      pendingRequestRef.current?.abort()
      pendingRequestRef.current = null
    }
  }, [])

  useEffect(() => {
    endOfMessagesRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, submitting])

  const sendQuestion = useCallback(
    async (rawQuestion: string, addUserMessage = true) => {
      const trimmedQuestion = rawQuestion.trim()
      if (!trimmedQuestion || !selectedKbId || pendingRequestRef.current) return

      const request = new AbortController()
      pendingRequestRef.current = request
      setSubmitting(true)
      setSubmitError('')
      setRetryQuestion(null)

      if (addUserMessage) {
        const message: ConversationMessage = {
          id: createMessageId(),
          role: 'user',
          content: trimmedQuestion,
        }
        setMessages((current) => [...current, message])
      }

      try {
        const response: AskResponse = await askService.askKnowledgeBase(
          selectedKbId,
          { question: trimmedQuestion, top_k: 5 },
          request.signal,
        )
        if (request.signal.aborted) return
        const message: ConversationMessage = {
          id: createMessageId(),
          role: 'assistant',
          content: response.answer,
          answerable: response.answerable,
          sources: response.sources,
        }
        setMessages((current) => [...current, message])
        setQuestion('')
      } catch (error) {
        if (request.signal.aborted) return
        const { message, canRetry } = getAskError(error)
        setSubmitError(message)
        setRetryQuestion(canRetry ? trimmedQuestion : null)
      } finally {
        if (pendingRequestRef.current === request) {
          pendingRequestRef.current = null
          setSubmitting(false)
        }
      }
    },
    [selectedKbId],
  )

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    void sendQuestion(question)
  }

  const handleInputKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void sendQuestion(question)
    }
  }

  const startNewConversation = () => {
    if (submitting) return
    setMessages([])
    setQuestion('')
    setSubmitError('')
    setRetryQuestion(null)
  }

  const canSubmit = Boolean(
    question.trim() && selectedKbId && !submitting && !knowledgeBasesLoading,
  )

  return (
    <div className="mx-auto flex h-full min-h-0 w-full max-w-5xl flex-1 flex-col">
      <div className="mb-4 flex flex-col gap-4 sm:mb-6 sm:flex-row sm:items-end sm:justify-between [@media(max-height:540px)]:mb-2 [@media(max-height:540px)]:flex-row [@media(max-height:540px)]:items-center [@media(max-height:540px)]:gap-2">
        <div>
          <h1 className="text-2xl font-semibold text-white">AI Chat</h1>
          <p className="mt-1 text-sm text-slate-400 [@media(max-height:540px)]:hidden">
            Ask questions about your documentation.
          </p>
        </div>
        <button
          type="button"
          onClick={startNewConversation}
          disabled={submitting || messages.length === 0}
          className="inline-flex items-center justify-center gap-2 self-start rounded-lg border border-[var(--border)] px-3 py-2 text-sm text-slate-300 transition hover:bg-white/5 disabled:cursor-not-allowed disabled:opacity-50 sm:self-auto [@media(max-height:540px)]:shrink-0"
        >
          <MessageSquarePlus size={16} />
          New conversation
        </button>
      </div>

      <div className="mb-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 [@media(max-height:540px)]:mb-2 [@media(max-height:540px)]:p-2">
        <label
          htmlFor="chat-knowledge-base"
          className="mb-2 block text-sm font-medium text-slate-300 [@media(max-height:540px)]:sr-only"
        >
          Knowledge base
        </label>
        <select
          id="chat-knowledge-base"
          value={selectedKbId}
          onChange={(event) => {
            setSelectedKbId(event.target.value)
            setMessages([])
            setQuestion('')
            setSubmitError('')
            setRetryQuestion(null)
          }}
          disabled={knowledgeBasesLoading || submitting}
          className="w-full rounded-lg border border-[var(--border)] bg-[var(--background)] px-3 py-2.5 text-sm text-white outline-none focus:border-blue-500 disabled:opacity-60 sm:max-w-md"
        >
          <option value="">
            {knowledgeBasesLoading
              ? 'Loading knowledge bases…'
              : 'Select a knowledge base'}
          </option>
          {knowledgeBases.map((knowledgeBase) => (
            <option key={knowledgeBase.id} value={knowledgeBase.id}>
              {knowledgeBase.name}
            </option>
          ))}
        </select>
        {!knowledgeBasesLoading && !knowledgeBaseError && knowledgeBases.length === 0 && (
          <p className="mt-2 text-xs text-slate-500">
            No knowledge bases are available.
          </p>
        )}
        {knowledgeBaseError && (
          <div role="alert" className="mt-3 text-sm text-red-300">
            <p>{knowledgeBaseError}</p>
            <button
              type="button"
              onClick={() => {
                setKnowledgeBaseError('')
                setKnowledgeBasesLoading(true)
                const requestId = ++knowledgeBaseRequestIdRef.current
                void knowledgeBaseService
                  .getAll()
                  .then((values) => {
                    if (
                      !mountedRef.current ||
                      requestId !== knowledgeBaseRequestIdRef.current
                    ) {
                      return
                    }
                    setKnowledgeBases(values)
                    setSelectedKbId('')
                  })
                  .catch((error: unknown) => {
                    if (
                      mountedRef.current &&
                      requestId === knowledgeBaseRequestIdRef.current
                    ) {
                      setKnowledgeBases([])
                      setSelectedKbId('')
                      setKnowledgeBaseError(
                        error instanceof Error
                          ? error.message
                          : 'Failed to load knowledge bases.',
                      )
                    }
                  })
                  .finally(() => {
                    if (
                      mountedRef.current &&
                      requestId === knowledgeBaseRequestIdRef.current
                    ) {
                      setKnowledgeBasesLoading(false)
                    }
                  })
              }}
              disabled={knowledgeBasesLoading}
              className="mt-2 font-medium text-red-200 underline underline-offset-2"
            >
              Retry loading knowledge bases
            </button>
          </div>
        )}
      </div>

      <section
        aria-label="Conversation"
        className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-6"
      >
        <div
          role="region"
          aria-label="Messages"
          tabIndex={0}
          className="min-h-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-contain pr-1 focus-visible:outline-2 focus-visible:outline-blue-400"
        >
          {messages.length === 0 ? (
            <div className="flex min-h-full flex-col items-center justify-center py-8 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-blue-500/10 text-blue-400">
                <Bot size={32} />
              </div>
              <h2 className="mt-5 text-lg font-semibold text-white">
                How can I help you today?
              </h2>
              <p className="mt-2 max-w-md text-sm leading-6 text-slate-400">
                Answers are grounded in the selected knowledge base. This
                conversation is held only in this page and is not saved by the
                backend.
              </p>
              <div className="mt-7 grid w-full max-w-xl gap-3 sm:grid-cols-2">
                <button
                  type="button"
                  onClick={() =>
                    setQuestion('How do I get started with the documentation?')
                  }
                  className="rounded-lg border border-[var(--border)] p-4 text-left transition hover:bg-white/[0.03]"
                >
                  <BookOpen size={18} className="text-blue-400" />
                  <p className="mt-3 text-sm font-medium text-slate-200">
                    Explain a concept
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Ask for an explanation from your documentation.
                  </p>
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setQuestion('What are the key points in this documentation?')
                  }
                  className="rounded-lg border border-[var(--border)] p-4 text-left transition hover:bg-white/[0.03]"
                >
                  <Sparkles size={18} className="text-blue-400" />
                  <p className="mt-3 text-sm font-medium text-slate-200">
                    Find an answer
                  </p>
                  <p className="mt-1 text-xs text-slate-500">
                    Explore an answer with source citations.
                  </p>
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-6 pb-4">
              {messages.map((message) =>
                message.role === 'user' ? (
                  <div
                    key={message.id}
                    className="flex min-w-0 items-start justify-end gap-3"
                  >
                    <div className="max-w-[90%] rounded-2xl rounded-tr-sm bg-blue-600/20 px-4 py-3 text-sm leading-6 text-slate-100 sm:max-w-[80%]">
                      <p className="whitespace-pre-wrap break-words">
                        {message.content}
                      </p>
                    </div>
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-white/5 text-slate-400">
                      <User size={18} />
                    </div>
                  </div>
                ) : (
                  <AssistantResponse key={message.id} message={message} />
                ),
              )}
              {submitting && (
                <div role="status" className="flex items-center gap-3 text-sm text-slate-400">
                  <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-blue-500/10 text-blue-400">
                    <Bot size={19} />
                  </div>
                  <Loader2 size={16} className="animate-spin text-blue-400" />
                  Generating a grounded answer…
                </div>
              )}
              <div ref={endOfMessagesRef} />
            </div>
          )}
        </div>
      </section>

      {submitError && (
        <div
          role="alert"
          className="mt-4 flex flex-col gap-3 rounded-lg border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-300 sm:flex-row sm:items-center sm:justify-between"
        >
          <p>{submitError}</p>
          {retryQuestion && (
            <button
              type="button"
              disabled={submitting || !selectedKbId}
              onClick={() => void sendQuestion(retryQuestion, false)}
              className="self-start rounded-lg border border-red-400/30 px-3 py-1.5 font-medium transition hover:bg-red-500/10 disabled:opacity-50 sm:self-auto"
            >
              Retry
            </button>
          )}
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="mt-4 shrink-0 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3"
      >
        <div className="flex items-end gap-3">
          <User size={20} className="mb-2 shrink-0 text-slate-500" />
          <textarea
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            onKeyDown={handleInputKeyDown}
            placeholder={
              selectedKbId
                ? 'Ask something about your documentation…'
                : 'Select a knowledge base to ask a question…'
            }
            rows={2}
            maxLength={10_000}
            disabled={!selectedKbId || knowledgeBasesLoading || submitting}
            aria-label="Your question"
            className="max-h-40 min-h-11 min-w-0 flex-1 resize-y bg-transparent py-2 text-sm leading-6 text-white outline-none placeholder:text-slate-500 disabled:opacity-50"
          />
          <button
            type="submit"
            disabled={!canSubmit}
            aria-label="Send question"
            title="Send question"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-40"
          >
            {submitting ? (
              <Loader2 size={17} className="animate-spin" />
            ) : (
              <Send size={17} />
            )}
          </button>
        </div>
        <p className="mt-2 pl-8 text-xs text-slate-500">
          Enter to send · Shift+Enter for a new line
        </p>
      </form>
    </div>
  )
}
