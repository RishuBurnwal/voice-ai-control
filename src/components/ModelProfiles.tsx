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
  fetchProviderModels,
  saveModelProfile,
  selectModelProfiles,
  testModelProfile,
  isDemoMode,
  type ModelProfile,
  type ModelProfileDraft,
  type ModelProtocol,
  type ModelProvider,
} from "@/lib/api";

// Mirrors the server presets so the form is usable before the profile list arrives.
const PROVIDERS: { provider: ModelProvider; name: string; base_url: string; protocol: ModelProtocol }[] = [
  { provider: "openai", name: "ChatGPT (OpenAI)", base_url: "https://api.openai.com/v1", protocol: "openai_responses" },
  { provider: "groq", name: "Groq", base_url: "https://api.groq.com/openai/v1", protocol: "openai_chat_completions" },
  { provider: "anthropic", name: "Claude (Anthropic)", base_url: "https://api.anthropic.com/v1", protocol: "anthropic_messages" },
  { provider: "perplexity", name: "Perplexity", base_url: "https://api.perplexity.ai", protocol: "openai_chat_completions" },
  { provider: "google", name: "Gemini", base_url: "https://generativelanguage.googleapis.com/v1beta/openai", protocol: "openai_chat_completions" },
  { provider: "nvidia", name: "NVIDIA", base_url: "https://integrate.api.nvidia.com/v1", protocol: "openai_chat_completions" },
  { provider: "custom", name: "Other", base_url: "", protocol: "openai_chat_completions" },
];
const PROTOCOLS: { id: ModelProtocol; name: string }[] = [
  { id: "openai_chat_completions", name: "OpenAI Chat Completions" },
  { id: "anthropic_messages", name: "Anthropic Messages" },
  { id: "openai_responses", name: "OpenAI Responses" },
];

const NEW_MODEL: ModelProfileDraft = {
  name: "",
  provider: "openai",
  protocol: "openai_responses",
  base_url: PROVIDERS[0]?.base_url ?? "",
  model_id: "",
  context_window: 128000,
  max_output_tokens: 2048,
  thinking_effort: "default",
  output_token_parameter: "auto",
};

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
  const [models, setModels] = useState<string[]>([]);
  const [modelSource, setModelSource] = useState("");
  const [feedback, setFeedback] = useState("");
  const [error, setError] = useState("");
  const refresh = () => {
    void cache.invalidateQueries({ queryKey: ["model-profiles"] });
  };
  const fail = (cause: Error) => setError(cause.message);
  const applyPreset = (provider: ModelProvider) => {
    const preset = PROVIDERS.find((entry) => entry.provider === provider);
    setModels([]);
    setModelSource("");
    setDraft((current) => ({
      ...current,
      provider,
      protocol: preset?.protocol ?? current.protocol,
      base_url: preset?.base_url ?? "",
      name: current.name,
    }));
  };
  const save = useMutation({
    mutationFn: () => saveModelProfile({ ...draft, api_key: apiKey }, editing),
    onSuccess: (profile) => {
      setEditing(profile.id);
      setApiKey("");
      setError("");
      setFeedback(`Saved ${profile.name} with model ${profile.model_id}.`);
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
  const listModels = useMutation({
    mutationFn: () =>
      fetchProviderModels({
        provider: draft.provider,
        base_url: draft.base_url,
        protocol: draft.protocol,
        ...(apiKey ? { api_key: apiKey } : {}),
        ...(editing ? { profile_id: editing } : {}),
      }),
    onSuccess: (result) => {
      setError("");
      setModels(result.models);
      setModelSource(
        result.source === "live"
          ? `Fetched ${result.models.length} live models from the provider.`
          : `Provider has no model list; showing ${result.models.length} published names.`,
      );
      setDraft((current) =>
        result.models.includes(current.model_id)
          ? current
          : { ...current, model_id: result.models[0] ?? current.model_id },
      );
    },
    onError: fail,
  });
  const edit = (profile: ModelProfile) => {
    const { id, key_present: _keyPresent, ...fields } = profile;
    setEditing(id);
    setDraft(fields);
    setApiKey("");
    setModels([]);
    setModelSource("");
    setFeedback("");
    setError("");
  };
  const field = (key: keyof ModelProfileDraft, value: string | number) =>
    setDraft((current) => ({ ...current, [key]: value }));
  const disabled = isDemoMode() || save.isPending;
  const isOther = draft.provider === "custom";

  return (
    <Card>
      <CardHeader>
        <CardTitle role="heading" aria-level={2}>
          AI Agents API
        </CardTitle>
        <CardDescription>
          Add a provider key, fetch the models that key can use, then pick one and save it. The
          selected model is what the voice agent runs on.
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
        {query.isLoading ? <p role="status">Loading saved keys...</p> : null}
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
            {editing ? "Edit provider key" : "Add provider key"}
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
                setModels([]);
                setModelSource("");
                setFeedback("");
                setError("");
              }}
            >
              New key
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
          <fieldset disabled={disabled} className="space-y-4">
            <div className="space-y-2">
              <span className="text-sm font-medium">Provider</span>
              <div role="group" aria-label="Provider" className="flex flex-wrap gap-2">
                {PROVIDERS.map((preset) => (
                  <Button
                    key={preset.provider}
                    type="button"
                    size="sm"
                    variant={draft.provider === preset.provider ? "default" : "outline"}
                    aria-pressed={draft.provider === preset.provider}
                    onClick={() => applyPreset(preset.provider)}
                  >
                    {preset.name}
                  </Button>
                ))}
              </div>
            </div>
            <div className="grid min-w-0 gap-4 sm:grid-cols-2">
              <div className="space-y-2">
                <Label htmlFor="llm-name">Key name</Label>
                <Input
                  id="llm-name"
                  required
                  maxLength={80}
                  value={draft.name}
                  onChange={(e) => field("name", e.target.value)}
                  placeholder="My voice model"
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
                      ? "Saved key in use; paste a new one to replace it"
                      : "Paste the provider API key"
                  }
                />
              </div>
              {isOther ? (
                <>
                  <div className="space-y-2">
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
                    <Label htmlFor="llm-protocol">Model API protocol</Label>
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
                </>
              ) : (
                <p className="text-xs text-muted-foreground sm:col-span-2">
                  Endpoint: <span className="break-all">{draft.base_url}</span>
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={listModels.isPending || !draft.base_url}
                onClick={() => listModels.mutate()}
              >
                {listModels.isPending ? "Fetching models..." : "Fetch models"}
              </Button>
              {modelSource ? (
                <span role="status" className="text-xs text-muted-foreground">
                  {modelSource}
                </span>
              ) : null}
            </div>
            <div className="space-y-2">
              <Label htmlFor="llm-model">Model</Label>
              {models.length ? (
                <Select value={draft.model_id} onValueChange={(value) => field("model_id", value)}>
                  <SelectTrigger id="llm-model">
                    <SelectValue placeholder="Select a fetched model" />
                  </SelectTrigger>
                  <SelectContent>
                    {models.map((model) => (
                      <SelectItem key={model} value={model}>
                        {model}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              ) : (
                <Input
                  id="llm-model"
                  required
                  maxLength={200}
                  value={draft.model_id}
                  onChange={(e) => field("model_id", e.target.value)}
                  placeholder="Fetch models, or type the model ID"
                />
              )}
            </div>
            {isOther ? (
              <div className="grid min-w-0 gap-4 sm:grid-cols-3">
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
              </div>
            ) : null}
          </fieldset>
          <p className="text-xs text-muted-foreground">
            Save stores the model selected above. Thinking effort must be supported by that model;
            “default” omits it. Test connection sends a short prompt and may use provider credits.
          </p>
          <Button type="submit" disabled={disabled || !query.isSuccess}>
            {save.isPending ? "Saving model..." : "Save model"}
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
