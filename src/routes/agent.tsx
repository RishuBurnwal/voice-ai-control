import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Bot, Brain, Loader2, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/AppShell";
import { EmptyState, ErrorState, LoadingRows } from "@/components/DataStates";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import {
  addKnowledge,
  addMemory,
  deleteKnowledge,
  deleteMemory,
  fetchSoul,
  saveSoul,
  uploadCompanyDocument,
  type SoulConfig,
} from "@/lib/api";

export const Route = createFileRoute("/agent")({
  head: () => ({
    meta: [{ title: "Agent soul — AI Voice IVR Admin Dashboard" }],
  }),
  component: SoulPage,
});

type Field = {
  key: keyof SoulConfig;
  label: string;
  help?: string;
  multiline?: boolean;
  rows?: number;
};

const IDENTITY_FIELDS: Field[] = [
  { key: "name", label: "Agent name" },
  { key: "company_name", label: "Company" },
  { key: "role", label: "Role" },
  { key: "language", label: "Language", help: "Use a BCP-47 tag, for example en-US." },
  { key: "personality", label: "Personality" },
  { key: "tone", label: "Tone", help: "How it should sound on the phone." },
  {
    key: "identity_statement",
    label: "Who it is",
    multiline: true,
    help: "One or two lines the agent can fall back on when asked what it is.",
  },
  {
    key: "purpose",
    label: "Why it exists",
    multiline: true,
    help: "The business reason this agent answers the phone.",
  },
  { key: "objectives", label: "What a good call achieves", multiline: true },
];

const BEHAVIOUR_FIELDS: Field[] = [
  { key: "system_prompt", label: "Base system prompt", multiline: true, rows: 6 },
  { key: "instructions", label: "Operating instructions", multiline: true, rows: 5 },
  {
    key: "rules",
    label: "Rules - answer first, always do, never do",
    multiline: true,
    rows: 12,
    help: "Grouped as WHAT TO ANSWER FIRST, WHAT TO ALWAYS DO and WHAT TO NEVER DO. One item per line.",
  },
  {
    key: "limitations",
    label: "Limitations",
    multiline: true,
    rows: 5,
    help: "What the agent must never do or claim.",
  },
  {
    key: "escalation_policy",
    label: "Escalation and human handoff",
    multiline: true,
    rows: 4,
  },
  { key: "knowledge_notes", label: "Reference notes", multiline: true, rows: 4 },
  { key: "greeting", label: "Opening line", multiline: true },
  { key: "fallback_message", label: "When it does not understand", multiline: true },
  { key: "closing_message", label: "Closing line", multiline: true },
];

function SoulPage() {
  const queryClient = useQueryClient();
  const query = useQuery({ queryKey: ["soul"], queryFn: fetchSoul });
  const [form, setForm] = useState<Partial<SoulConfig>>({});
  const [topic, setTopic] = useState("");
  const [content, setContent] = useState("");
  const [memoryNote, setMemoryNote] = useState("");
  const [memoryCaller, setMemoryCaller] = useState("");
  const upload = useMutation({
    mutationFn: uploadCompanyDocument,
    onSuccess: (soul) => {
      referencesChanged(soul);
      toast.success("Company document added");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  useEffect(() => {
    if (query.data) setForm(query.data);
  }, [query.data]);

  const set = (key: keyof SoulConfig, value: unknown) =>
    setForm((current) => ({ ...current, [key]: value }));
  const referencesChanged = (soul: SoulConfig) =>
    setForm((current) => ({
      ...current,
      knowledge: soul.knowledge,
      memory: soul.memory,
      compiled_prompt: soul.compiled_prompt ?? "",
    }));

  const save = useMutation({
    mutationFn: () => saveSoul(form),
    onSuccess: (data) => {
      setForm(data);
      void queryClient.invalidateQueries({ queryKey: ["soul"] });
      toast.success("Soul saved");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  const knowledge = useMutation({
    mutationFn: () => addKnowledge(topic.trim(), content.trim()),
    onSuccess: (soul) => {
      referencesChanged(soul);
      setTopic("");
      setContent("");
      toast.success("Knowledge added");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  const dropKnowledge = useMutation({
    mutationFn: deleteKnowledge,
    onSuccess: referencesChanged,
    onError: (error: Error) => toast.error(error.message),
  });

  const memory = useMutation({
    mutationFn: () => addMemory(memoryNote.trim(), memoryCaller.trim()),
    onSuccess: (soul) => {
      referencesChanged(soul);
      setMemoryNote("");
      setMemoryCaller("");
      toast.success("Memory added");
    },
    onError: (error: Error) => toast.error(error.message),
  });

  const dropMemory = useMutation({
    mutationFn: deleteMemory,
    onSuccess: referencesChanged,
    onError: (error: Error) => toast.error(error.message),
  });

  const renderField = ({ key, label, help, multiline, rows }: Field) => {
    const raw = String(form[key] ?? "");
    return (
      <div key={String(key)} className="space-y-2">
        <Label htmlFor={String(key)}>{label}</Label>
        {multiline ? (
          <Textarea
            id={String(key)}
            rows={rows ?? 3}
            value={raw}
            onChange={(event) => set(key, event.target.value)}
          />
        ) : (
          <Input id={String(key)} value={raw} onChange={(event) => set(key, event.target.value)} />
        )}
        {help ? <p className="text-xs text-muted-foreground">{help}</p> : null}
      </div>
    );
  };

  return (
    <AppShell
      title="AI Persona"
      description="Customize the AI with one prompt, company knowledge, editable rules and memory."
      actions={
        <div className="flex gap-2">
          <Button
            variant="outline"
            disabled={!query.isSuccess || save.isPending}
            onClick={() => save.mutate()}
          >
            {save.isPending ? <Loader2 className="mr-2 size-4 animate-spin" aria-hidden /> : null}
            Save persona
          </Button>
        </div>
      }
    >
      {query.isError ? (
        <ErrorState message={(query.error as Error).message} onRetry={() => void query.refetch()} />
      ) : null}

      {query.isLoading ? <LoadingRows rows={6} cols={2} /> : null}

      {query.isSuccess ? (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Master prompt</CardTitle>
              <CardDescription>
                One prompt controls the role, style, language and workflow. Company facts, rules and
                memory below are added separately. Changes apply to new calls.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-center gap-3">
                <Switch
                  id="single_prompt"
                  checked={form.prompt_mode === "single_prompt"}
                  onCheckedChange={(checked) =>
                    setForm((current) => ({
                      ...current,
                      prompt_mode: checked ? "single_prompt" : "structured",
                      ...(checked && current.prompt_mode !== "single_prompt"
                        ? {
                            rules:
                              "Identify yourself as an AI.\nUse company knowledge; do not invent missing facts.\nDo not claim a booking, message delivery or transfer without a confirmed tool result.\nProtect private caller information.\nAsk one clear question at a time.",
                            greeting: "Hello, I am the AI assistant. How can I help you?",
                          }
                        : {}),
                    }))
                  }
                />
                <Label htmlFor="single_prompt">Use one master prompt</Label>
              </div>
              {renderField({
                key: "system_prompt",
                label: "Master prompt",
                multiline: true,
                rows: 9,
                help: "For example: You are Nova, Acme's friendly support assistant. Speak briefly, answer from company documents, and ask for clarification when needed.",
              })}
              {renderField({ key: "greeting", label: "Opening greeting", multiline: true })}
            </CardContent>
          </Card>
          {form.prompt_mode !== "single_prompt" ? (
            <>
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Bot className="size-4" aria-hidden /> Identity
                  </CardTitle>
                  <CardDescription>
                    Who the agent is, who it works for, and what a successful call looks like.
                  </CardDescription>
                </CardHeader>
                <CardContent className="grid gap-4 md:grid-cols-2">
                  {IDENTITY_FIELDS.map(renderField)}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <ShieldAlert className="size-4" aria-hidden /> Behaviour, rules and limits
                  </CardTitle>
                  <CardDescription>
                    Rules are compiled into the live prompt under headings, so keep one item per
                    line.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  {BEHAVIOUR_FIELDS.filter(
                    (field) =>
                      !["rules", "system_prompt", "greeting", "knowledge_notes"].includes(
                        field.key,
                      ),
                  ).map(renderField)}
                </CardContent>
              </Card>
            </>
          ) : null}

          <Card>
            <CardHeader>
              <CardTitle>Rules</CardTitle>
              <CardDescription>
                Edit what the AI should always do and what it must never do. One rule per line.
                Application privacy and safety checks still apply.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {renderField({
                key: "rules",
                label: "Always do / never do",
                multiline: true,
                rows: 8,
              })}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Caller memory</CardTitle>
              <CardDescription>
                Whether the notes below are compiled into the prompt at all.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="flex items-center gap-3">
                <Switch
                  id="memory_enabled"
                  checked={form.memory_enabled ?? true}
                  onCheckedChange={(checked) => set("memory_enabled", checked)}
                />
                <Label htmlFor="memory_enabled">Use caller memory in the prompt</Label>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Brain className="size-4" aria-hidden /> Company Profile
              </CardTitle>
              <CardDescription>
                Answers about the company come from these entries, which are compiled into the
                prompt under "Knowledge you may rely on". Anything not listed here is escalated
                instead of invented.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {renderField({ key: "company_name", label: "Company name" })}
              {renderField({
                key: "knowledge_notes",
                label: "Company profile and services",
                multiline: true,
                rows: 6,
                help: "Describe the company, what it does, contacts, hours, services and policies. Save persona after editing.",
              })}
              <div className="space-y-2">
                <Label htmlFor="company-document">Company documents</Label>
                <Input
                  id="company-document"
                  type="file"
                  accept=".txt,.md,.csv,.pdf,.docx"
                  disabled={upload.isPending}
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) upload.mutate(file);
                    event.target.value = "";
                  }}
                />
                <p className="text-xs text-muted-foreground">
                  TXT, Markdown, CSV, text PDF or DOCX; up to 5MB. Extracted text is saved as
                  company knowledge. Scanned PDFs need OCR first.
                </p>
                {upload.isPending ? <p role="status">Reading company document...</p> : null}
              </div>
              {form.knowledge?.length ? (
                <ul className="space-y-2">
                  {form.knowledge.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex items-start justify-between gap-3 rounded-md border border-border px-3 py-2"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="text-sm font-medium">{entry.topic}</p>
                        <p className="mt-1 max-h-28 overflow-y-auto whitespace-pre-wrap text-xs text-muted-foreground">
                          {entry.content}
                        </p>
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete knowledge ${entry.topic}`}
                        disabled={dropKnowledge.isPending}
                        onClick={() => dropKnowledge.mutate(entry.id)}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState
                  title="No knowledge yet"
                  description="Add opening hours, services, pricing policy, or anything callers ask about."
                />
              )}
              <div className="grid gap-3 md:grid-cols-2">
                <Input
                  placeholder="Topic, for example Opening hours"
                  value={topic}
                  onChange={(event) => setTopic(event.target.value)}
                  aria-label="Knowledge topic"
                />
                <Input
                  placeholder="What to say about it"
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  aria-label="Knowledge content"
                />
              </div>
              <Button
                variant="outline"
                disabled={knowledge.isPending || !topic.trim() || !content.trim()}
                onClick={() => knowledge.mutate()}
              >
                <Plus className="mr-2 size-4" aria-hidden /> Add knowledge
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Brain className="size-4" aria-hidden /> Memory
              </CardTitle>
              <CardDescription>
                Durable notes about callers. Included in the prompt only when memory is switched on.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {form.memory?.length ? (
                <ul className="space-y-2">
                  {form.memory.map((entry) => (
                    <li
                      key={entry.id}
                      className="flex items-start justify-between gap-3 rounded-md border border-border px-3 py-2"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium">{entry.caller_number || "Any caller"}</p>
                        <p className="text-xs text-muted-foreground">{entry.note}</p>
                      </div>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-label={`Delete memory for ${entry.caller_number || "any caller"}`}
                        disabled={dropMemory.isPending}
                        onClick={() => dropMemory.mutate(entry.id)}
                      >
                        <Trash2 className="size-4" aria-hidden />
                      </Button>
                    </li>
                  ))}
                </ul>
              ) : (
                <EmptyState
                  title="No memory yet"
                  description="Add notes such as 'prefers evening slots' against a caller number."
                />
              )}
              <div className="grid gap-3 md:grid-cols-2">
                <Input
                  placeholder="Caller number, for example +14155550123"
                  value={memoryCaller}
                  onChange={(event) => setMemoryCaller(event.target.value)}
                  aria-label="Memory caller number"
                />
                <Input
                  placeholder="What to remember"
                  value={memoryNote}
                  onChange={(event) => setMemoryNote(event.target.value)}
                  aria-label="Memory note"
                />
              </div>
              <Button
                variant="outline"
                disabled={memory.isPending || !memoryNote.trim()}
                onClick={() => memory.mutate()}
              >
                <Plus className="mr-2 size-4" aria-hidden /> Add memory
              </Button>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Compiled prompt</CardTitle>
              <CardDescription>
                Saved configuration preview. Voice selects relevant document excerpts for each
                question and uses shared memory. Caller-specific notes are excluded from anonymous
                browser calls.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Textarea
                readOnly
                rows={16}
                className="font-mono text-xs"
                value={String(form.compiled_prompt ?? "")}
                aria-label="Compiled system prompt"
              />
            </CardContent>
          </Card>
        </div>
      ) : null}
    </AppShell>
  );
}
