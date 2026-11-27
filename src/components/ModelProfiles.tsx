import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  fetchModelProfiles,
  saveModelProfile,
  selectModelProfiles,
  testModelProfile,
  isDemoMode,
  type ModelProfile,
  type ModelProfileDraft,
  type ModelProtocol,
} from "@/lib/api";

const NEW_MODEL: ModelProfileDraft = {
  name: "",
  provider: "custom",
  protocol: "openai_chat_completions",
  base_url: "",
  model_id: "",
  context_window: 128000,
  max_output_tokens: 1024,
  thinking_effort: "default",
  output_token_parameter: "auto",
};
const PROTOCOLS: { id: ModelProtocol; name: string }[] = [
  { id: "openai_chat_completions", name: "OpenAI Chat Completions" },
  { id: "anthropic_messages", name: "Anthropic Messages" },
  { id: "openai_responses", name: "OpenAI Responses" },
];

export function ModelProfiles() {
  const cache = useQueryClient();
  const query = useQuery({
    queryKey: ["model-profiles"],
    queryFn: fetchModelProfiles,
    retry: false,
  });
  const [draft, setDraft] = useState<ModelProfileDraft>(NEW_MODEL);
  const [editing, setEditing] = useState<string>();
  const [apiKey, setApiKey] = useState("");
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const refresh = () => {
    void cache.invalidateQueries({ queryKey: ["model-profiles"] });
  };
  const fail = (cause: Error) => setError(cause.message);
  const save = useMutation({
    mutationFn: () => saveModelProfile({ ...draft, api_key: apiKey }, editing),
    onSuccess: (profile) => {
      setEditing(profile.id);
      setApiKey("");
      setError("");
      setFeedback("Model profile saved.");
      refresh();
    },
    onError: fail,
  });
  const select = useMutation({
    mutationFn: ({ primary, fallback }: { primary: string; fallback: string }) =>
      selectModelProfiles(primary, fallback),
    onSuccess: () => {
      setError("");
      refresh();
      toast.success("Model selection saved");
    },
    onError: fail,
  });
  const probe = useMutation({
    mutationFn: testModelProfile,
    onSuccess: (result) => {
      setError("");
      setFeedback(`Connection verified: ${result.reply}`);
    },
    onError: fail,
  });
  const edit = (profile: ModelProfile) => {
    const { id, key_present: _keyPresent, ...fields } = profile;
    setEditing(id);
    setDraft(fields);
    setApiKey("");
    setFeedback("");
    setError("");
  };
  const field = (key: keyof ModelProfileDraft, value: string | number) =>
    setDraft((current) => ({ ...current, [key]: value }));
  const disabled = isDemoMode() || save.isPending;

  return (
    <Card>
      <CardHeader>
        <CardTitle role="heading" aria-level={2}>
          AI model profiles
        </CardTitle>
        <CardDescription>
          Connect OpenAI, Claude, Gemini, NVIDIA or a custom endpoint. Select a primary model and an
          optional fallback.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        {isDemoMode() ? (
          <p className="text-sm text-muted-foreground">
            Turn off demo data to manage model credentials.
          </p>
        ) : null}
        {query.isError ? (
          <p role="alert" className="text-sm text-destructive">
            {(query.error as Error).message}
          </p>
        ) : null}
        {query.isLoading ? <p role="status">Loading model profiles...</p> : null}
        <ul className="space-y-3" aria-label="Saved model profiles">
          {query.data?.items.map((profile) => (
            <li key={profile.id} className="space-y-2 rounded-md border p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{profile.name}</span>
                {query.data?.primary_id === profile.id ? <Badge>Primary</Badge> : null}
                {query.data?.fallback_id === profile.id ? (
                  <Badge variant="outline">Fallback</Badge>
                ) : null}
                <span className="text-xs text-muted-foreground">
                  {profile.key_present ? "Key saved" : "No API key"}
                </span>
              </div>
              <p className="break-all text-xs text-muted-foreground">
                {profile.model_id} · {PROTOCOLS.find((p) => p.id === profile.protocol)?.name}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button type="button" size="sm" variant="outline" onClick={() => edit(profile)}>
                  Edit {profile.name}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={select.isPending || query.data?.primary_id === profile.id}
                  onClick={() =>
                    select.mutate({
                      primary: profile.id,
                      fallback:
                        query.data?.fallback_id === profile.id
                          ? ""
                          : (query.data?.fallback_id ?? ""),
                    })
                  }
                >
                  Use {profile.name} as primary
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={
                    select.isPending ||
                    !query.data?.primary_id ||
                    query.data?.primary_id === profile.id ||
                    query.data?.fallback_id === profile.id
                  }
                  onClick={() =>
                    select.mutate({ primary: query.data?.primary_id ?? "", fallback: profile.id })
                  }
                >
                  Use {profile.name} as fallback
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={probe.isPending}
                  onClick={() => probe.mutate(profile.id)}
                >
                  Test {profile.name}
                </Button>
              </div>
            </li>
          ))}
        </ul>
        {query.data?.fallback_id ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={select.isPending}
            onClick={() => select.mutate({ primary: query.data?.primary_id ?? "", fallback: "" })}
          >
            Clear fallback
          </Button>
        ) : null}
        <div className="flex items-center justify-between gap-3">
          <h3 className="text-sm font-medium">
            {editing ? "Edit model profile" : "Add model profile"}
          </h3>
          {editing ? (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => {
                setEditing(undefined);
                setDraft(NEW_MODEL);
                setApiKey("");
                setFeedback("");
                setError("");
              }}
            >
              New profile
            </Button>
          ) : null}
        </div>
        <form
          className="space-y-4"
          onSubmit={(event) => {
            event.preventDefault();
            setError("");
            save.mutate();
          }}
        >
          <fieldset disabled={disabled} className="grid min-w-0 gap-4 sm:grid-cols-2">
            <div className="space-y-2">
              <Label htmlFor="llm-preset">Provider preset</Label>
              <Select
                value={draft.provider}
                onValueChange={(value) => {
                  const preset = query.data?.presets.find((p) => p.provider === value);
                  if (preset)
                    setDraft((current) => ({
                      ...current,
                      provider: preset.provider,
                      protocol: preset.protocol,
                      base_url: preset.base_url,
                      name: current.name || preset.name,
                    }));
                }}
              >
                <SelectTrigger id="llm-preset">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {query.data?.presets.map((preset) => (
                    <SelectItem key={preset.provider} value={preset.provider}>
                      {preset.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-name">Model name</Label>
              <Input
                id="llm-name"
                required
                maxLength={80}
                value={draft.name}
                onChange={(e) => field("name", e.target.value)}
                placeholder="My voice model"
              />
            </div>
            <div className="space-y-2 sm:col-span-2">
              <Label htmlFor="llm-base">Model API base URL</Label>
              <Input
                id="llm-base"
                required
                type="url"
                value={draft.base_url}
                onChange={(e) => field("base_url", e.target.value)}
                placeholder="https://api.example.com/v1"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-model">Model ID</Label>
              <Input
                id="llm-model"
                required
                maxLength={200}
                value={draft.model_id}
                onChange={(e) => field("model_id", e.target.value)}
                placeholder="Exact model ID from the provider"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-key">Model API key</Label>
              <Input
                id="llm-key"
                type="password"
                autoComplete="new-password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={
                  editing
                    ? "Keep saved key; re-enter if base URL changes"
                    : "Provider API key (optional for local models)"
                }
              />
            </div>
            <div className="space-y-2 sm:col-span-2">
              <Label htmlFor="llm-protocol">API protocol</Label>
              <Select value={draft.protocol} onValueChange={(value) => field("protocol", value)}>
                <SelectTrigger id="llm-protocol">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {PROTOCOLS.map((protocol) => (
                    <SelectItem key={protocol.id} value={protocol.id}>
                      {protocol.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-context">Context window (tokens)</Label>
              <Input
                id="llm-context"
                type="number"
                min={256}
                max={10000000}
                step={1}
                required
                value={draft.context_window}
                onChange={(e) => field("context_window", Number(e.target.value))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-output">Maximum output (tokens)</Label>
              <Input
                id="llm-output"
                type="number"
                min={1}
                max={Math.max(1, draft.context_window - 1)}
                step={1}
                required
                value={draft.max_output_tokens}
                onChange={(e) => field("max_output_tokens", Number(e.target.value))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-thinking">Thinking effort</Label>
              <Input
                id="llm-thinking"
                value={draft.thinking_effort}
                onChange={(e) => field("thinking_effort", e.target.value)}
                placeholder="default, none, low, medium, high"
              />
            </div>
            {draft.protocol === "openai_chat_completions" ? (
              <div className="space-y-2">
                <Label htmlFor="llm-token-field">Output limit parameter</Label>
                <Select
                  value={draft.output_token_parameter}
                  onValueChange={(value) => field("output_token_parameter", value)}
                >
                  <SelectTrigger id="llm-token-field">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="auto">Automatic</SelectItem>
                    <SelectItem value="max_tokens">max_tokens</SelectItem>
                    <SelectItem value="max_completion_tokens">max_completion_tokens</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            ) : null}
          </fieldset>
          <p className="text-xs text-muted-foreground">
            Use the model's published context limit. Thinking effort must be supported by that
            model; “default” omits it. Test connection sends a short prompt and may use provider
            credits.
          </p>
          <Button type="submit" disabled={disabled || !query.isSuccess}>
            {save.isPending ? "Saving model..." : "Save model profile"}
          </Button>
        </form>
        {error ? (
          <p role="alert" className="break-words text-sm text-destructive">
            {error}
          </p>
        ) : null}
        {feedback ? (
          <p role="status" className="break-words text-sm">
            {feedback}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
