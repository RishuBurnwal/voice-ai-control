import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, Eye, EyeOff, Loader2 } from "lucide-react";
import { useMemo, useState } from "react";

import { AppShell } from "@/components/AppShell";
import { ErrorState, LoadingRows } from "@/components/DataStates";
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
  fetchActiveProvider,
  fetchProviders,
  humanizeFieldName,
  isSecretField,
  saveProvider,
} from "@/lib/api";

export const Route = createFileRoute("/setup")({
  head: () => ({
    meta: [
      { title: "Provider Setup — Voice IVR Admin" },
      {
        name: "description",
        content:
          "Connect Twilio, Plivo, Exotel or Vonage to your AI voice IVR by saving the provider credentials.",
      },
      { property: "og:title", content: "Provider Setup — Voice IVR Admin" },
      {
        property: "og:description",
        content: "Select a telephony provider and store its credentials on the IVR backend.",
      },
    ],
  }),
  component: SetupPage,
});

function SetupPage() {
  const queryClient = useQueryClient();
  const providersQuery = useQuery({ queryKey: ["providers"], queryFn: fetchProviders });
  const activeQuery = useQuery({ queryKey: ["active-provider"], queryFn: fetchActiveProvider });

  const [selected, setSelected] = useState<string>("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});

  const providers = providersQuery.data ?? [];
  const provider = useMemo(() => providers.find((p) => p.id === selected), [providers, selected]);

  const save = useMutation({
    mutationFn: () => saveProvider(selected, values),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["active-provider"] });
    },
  });

  const missing = provider?.fields.filter((f) => !values[f.name]?.trim()) ?? [];

  return (
    <AppShell
      title="Provider setup"
      description="Choose the telephony provider that will place and receive your calls."
      actions={
        activeQuery.data?.provider ? (
          <Badge className="bg-success text-success-foreground">
            Active:{" "}
            {providers.find((p) => p.id === activeQuery.data!.provider)?.name ??
              activeQuery.data.provider}
          </Badge>
        ) : (
          <Badge variant="outline">No provider configured</Badge>
        )
      }
    >
      <div className="max-w-2xl space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>Telephony provider</CardTitle>
            <CardDescription>
              Credential fields come straight from the backend, so newly supported providers appear
              here automatically.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            {providersQuery.isPending ? (
              <LoadingRows rows={3} cols={1} />
            ) : providersQuery.isError ? (
              <ErrorState
                message={(providersQuery.error as Error).message}
                onRetry={() => providersQuery.refetch()}
              />
            ) : providers.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                The backend reported no supported providers yet.
              </p>
            ) : (
              <>
                <div className="space-y-2">
                  <Label htmlFor="provider">Provider</Label>
                  <Select
                    value={selected}
                    onValueChange={(v) => {
                      setSelected(v);
                      setValues({});
                      setRevealed({});
                      save.reset();
                    }}
                  >
                    <SelectTrigger id="provider" className="w-full">
                      <SelectValue placeholder="Select a provider" />
                    </SelectTrigger>
                    <SelectContent>
                      {providers.map((p) => (
                        <SelectItem key={p.id} value={p.id}>
                          {p.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>

                {provider ? (
                  <form
                    className="space-y-4"
                    onSubmit={(e) => {
                      e.preventDefault();
                      save.mutate();
                    }}
                  >
                    {provider.fields.map((field) => {
                      const secret = isSecretField(field);
                      const shown = revealed[field.name];
                      return (
                        <div key={field.name} className="space-y-2">
                          <Label htmlFor={field.name}>
                            {field.label ?? humanizeFieldName(field.name)}
                          </Label>
                          <div className="flex gap-2">
                            <Input
                              id={field.name}
                              type={secret && !shown ? "password" : "text"}
                              autoComplete="off"
                              placeholder={field.placeholder}
                              value={values[field.name] ?? ""}
                              onChange={(e) =>
                                setValues((v) => ({ ...v, [field.name]: e.target.value }))
                              }
                            />
                            {secret ? (
                              <Button
                                type="button"
                                variant="outline"
                                size="icon"
                                aria-label={shown ? `Hide ${field.name}` : `Show ${field.name}`}
                                onClick={() =>
                                  setRevealed((r) => ({ ...r, [field.name]: !r[field.name] }))
                                }
                              >
                                {shown ? (
                                  <EyeOff className="size-4" aria-hidden />
                                ) : (
                                  <Eye className="size-4" aria-hidden />
                                )}
                              </Button>
                            ) : null}
                          </div>
                        </div>
                      );
                    })}

                    <div className="flex items-center gap-3 pt-2">
                      <Button type="submit" disabled={missing.length > 0 || save.isPending}>
                        {save.isPending ? (
                          <Loader2 className="size-4 animate-spin" aria-hidden />
                        ) : null}
                        Save &amp; connect
                      </Button>
                      {missing.length > 0 ? (
                        <span className="text-xs text-muted-foreground">
                          Fill in all {provider.fields.length} fields to continue.
                        </span>
                      ) : null}
                    </div>

                    {save.isSuccess ? (
                      <p className="flex items-center gap-2 rounded-md border border-success/40 bg-success/10 px-3 py-2 text-sm text-foreground">
                        <CheckCircle2 className="size-4 text-success" aria-hidden />
                        {provider.name} is connected and ready to take calls.
                      </p>
                    ) : null}
                    {save.isError ? (
                      <p
                        role="alert"
                        className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-foreground"
                      >
                        Couldn&apos;t save: {(save.error as Error).message}
                      </p>
                    ) : null}
                  </form>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    Select a provider to see the credentials it needs.
                  </p>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
