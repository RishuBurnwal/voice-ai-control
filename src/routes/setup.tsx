import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, Eye, EyeOff, Info, Loader2 } from "lucide-react";
import { useState } from "react";

import { AppShell } from "@/components/AppShell";
import { ErrorState, LoadingRows } from "@/components/DataStates";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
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
      { title: "Provider Setup â€” AI Voice IVR Admin Dashboard" },
      {
        name: "description",
        content:
          "Store the VoIP.ms credentials that own your number. This dashboard answers and places calls on that line, and pulls call detail records in afterwards.",
      },
      {
        property: "og:title",
        content: "Provider Setup â€” AI Voice IVR Admin Dashboard",
      },
      {
        property: "og:description",
        content: "Store your VoIP.ms credentials to connect the number the AI agent answers on.",
      },
    ],
  }),
  component: SetupPage,
});

const credentialHelp: Record<string, { what: string; use: string; obtain: string }> = {
  VOIPMS_API_USERNAME: {
    what: "The username of your VoIP.ms API account.",
    use: "Lets the backend read your balance, numbers and call detail records. It is not your website login.",
    obtain:
      "In the VoIP.ms portal open Main Menu → SOAP and REST/JSON API, create an API account, and copy its username.",
  },
  VOIPMS_API_PASSWORD: {
    what: "The password of that VoIP.ms API account.",
    use: "Authenticates the call history and number lookups. Keep it private.",
    obtain:
      "Copy the password you set for the API account. Enable only the IP address this machine uses if you restrict access.",
  },
  VOIPMS_DID: {
    what: "The phone number callers dial to reach the agent.",
    use: "Identifies your number in the header, on calls, and in call history. Entering it does not buy a number.",
    obtain:
      "Copy a number from Main Menu → DID Numbers in VoIP.ms. Include +1 and the area code, for example +12025550100.",
  },
  VOIPMS_SIP_USERNAME: {
    what: "A SIP subaccount that this browser registers as.",
    use: "The dashboard signs in as this subaccount to answer and place calls, so the AI talks through it.",
    obtain:
      "In Main Menu → Sub Accounts create a subaccount and copy its username (for example 100001_agent).",
  },
  VOIPMS_SIP_PASSWORD: {
    what: "That subaccount\x27s SIP password.",
    use: "Used by the browser to register the subaccount. Keep it private.",
    obtain: "Copy the SIP password shown for the same subaccount.",
  },
  VOIPMS_SIP_SERVER: {
    what: "The VoIP.ms server that hosts the subaccount.",
    use: "The browser registers to this server over secure WebSocket.",
    obtain:
      "Copy the server shown for the subaccount, for example atlanta.voip.ms. Use the same server for the DID routing.",
  },
};

function SetupPage() {
  const queryClient = useQueryClient();
  const providersQuery = useQuery({
    queryKey: ["providers"],
    queryFn: fetchProviders,
  });
  const activeQuery = useQuery({
    queryKey: ["active-provider"],
    queryFn: fetchActiveProvider,
  });

  const [selected, setSelected] = useState<string>("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});

  const providers = providersQuery.data ?? [];
  const provider = providers.find((p) => p.id === selected);

  const save = useMutation({
    mutationFn: () => saveProvider(selected, values),
    onSuccess: () => {
      setValues({});
      setRevealed({});
      queryClient.invalidateQueries({ queryKey: ["active-provider"] });
    },
  });

  const missing = provider?.fields.filter((f) => !values[f.name]?.trim()) ?? [];

  return (
    <TooltipProvider delayDuration={150}>
      <AppShell
        title="Provider setup"
        description="Store the credentials for the VoIP.ms account that owns your number."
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
                These are the account credentials for the number this app answers on. VoIP.ms
                carries the calls; this app runs the AI conversation over the SIP line.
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
                      disabled={save.isPending}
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
                        if (!missing.length && !save.isPending) save.mutate();
                      }}
                    >
                      {provider.description ? (
                        <p className="text-sm text-muted-foreground">{provider.description}</p>
                      ) : null}
                      {provider.fields.map((field) => {
                        const secret = isSecretField(field);
                        const shown = revealed[field.name];
                        const help = credentialHelp[field.name];
                        const label = field.label ?? humanizeFieldName(field.name);
                        return (
                          <div key={field.name} className="space-y-2">
                            <div className="flex items-center gap-1.5">
                              <Label htmlFor={field.name}>{label}</Label>
                              {help ? (
                                <Tooltip delayDuration={150}>
                                  <TooltipTrigger asChild>
                                    <button
                                      type="button"
                                      aria-label={`About ${label}`}
                                      className="inline-flex size-7 shrink-0 items-center justify-center rounded-full text-muted-foreground transition-colors hover:bg-primary/10 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
                                    >
                                      <Info className="size-4" aria-hidden="true" />
                                    </button>
                                  </TooltipTrigger>
                                  <TooltipContent
                                    side="top"
                                    align="start"
                                    sideOffset={8}
                                    collisionPadding={16}
                                    className="max-w-[min(22rem,calc(100vw-2rem))] space-y-3 rounded-xl border border-border/70 bg-background/85 p-4 text-sm leading-relaxed text-foreground shadow-xl backdrop-blur-xl"
                                  >
                                    <p className="font-semibold text-primary">{label}</p>
                                    <p>
                                      <strong>What is it?</strong> {help.what}
                                    </p>
                                    <p>
                                      <strong>What does it do?</strong> {help.use}
                                    </p>
                                    <p>
                                      <strong>Where to get it</strong> {help.obtain}
                                    </p>
                                  </TooltipContent>
                                </Tooltip>
                              ) : null}
                            </div>
                            <div className="flex gap-2">
                              <Input
                                id={field.name}
                                disabled={save.isPending}
                                type={secret && !shown ? "password" : "text"}
                                autoComplete="off"
                                placeholder={field.placeholder}
                                value={values[field.name] ?? ""}
                                onChange={(e) =>
                                  setValues((v) => ({
                                    ...v,
                                    [field.name]: e.target.value,
                                  }))
                                }
                              />
                              {secret ? (
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="icon"
                                  aria-label={shown ? `Hide ${field.name}` : `Show ${field.name}`}
                                  onClick={() =>
                                    setRevealed((r) => ({
                                      ...r,
                                      [field.name]: !r[field.name],
                                    }))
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
                          {provider.name} settings saved.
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
    </TooltipProvider>
  );
}
