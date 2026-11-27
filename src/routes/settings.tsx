import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/AppShell";
import { ModelProfiles } from "@/components/ModelProfiles";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  ensureAdminToken,
  fetchActiveProvider,
  setAdminToken,
  getApiBaseUrl,
  isDemoMode,
  setApiBaseUrl,
  setDemoMode,
  type AdminTokenSource,
} from "@/lib/api";

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [
      { title: "Settings — AI Voice IVR Admin Dashboard" },
      {
        name: "description",
        content: "Point the dashboard at any deployment of the IVR backend and switch providers.",
      },
      { property: "og:title", content: "Settings — AI Voice IVR Admin Dashboard" },
      {
        property: "og:description",
        content: "Edit the backend API base URL and reconfigure the telephony provider.",
      },
    ],
  }),
  component: SettingsPage,
});

const TOKEN_STATUS: Record<AdminTokenSource, string> = {
  env: "Loaded from ADMIN_API_TOKEN in .env.",
  session: "Loaded for this tab.",
  typed: "Using the token you entered.",
  "missing-env": "ADMIN_API_TOKEN is not set in .env.",
  remote: "Not loaded: this browser is not on the machine running the API.",
  unavailable: "No backend reached, so nothing was loaded.",
};

function SettingsPage() {
  const queryClient = useQueryClient();
  const [url, setUrl] = useState("");
  const [demo, setDemo] = useState(false);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState("");
  const [token, setToken] = useState("");
  const [tokenSource, setTokenSource] = useState<AdminTokenSource | null>(null);
  useEffect(() => {
    setUrl(getApiBaseUrl());
    setDemo(isDemoMode());
    setReady(true);
  }, []);
  useEffect(() => {
    void ensureAdminToken().then(setTokenSource);
  }, []);
  const activeQuery = useQuery({ queryKey: ["active-provider"], queryFn: fetchActiveProvider });

  return (
    <AppShell title="Settings" description="Connection details for this dashboard.">
      <div className="max-w-2xl space-y-6">
        <Card>
          <CardHeader>
            <CardTitle>Backend API base URL</CardTitle>
            <CardDescription>
              Where the IVR engine is deployed, e.g. https://ivr.example.com — no trailing slash
              needed.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="base-url">API base URL</Label>
              <Input
                id="base-url"
                disabled={!ready}
                value={url}
                placeholder="https://ivr.example.com"
                onChange={(e) => setUrl(e.target.value)}
              />
            </div>
            <Button
              disabled={!ready}
              onClick={() => {
                try {
                  setApiBaseUrl(url.trim());
                  setError("");
                  queryClient.invalidateQueries();
                  toast.success("Backend URL saved.");
                } catch (cause) {
                  setError((cause as Error).message);
                }
              }}
            >
              Save URL
            </Button>
            {error ? <p role="alert">{error}</p> : null}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Admin API token</CardTitle>
            <CardDescription>
              Loaded automatically from ADMIN_API_TOKEN in the backend .env, so there is nothing to
              paste. Enter one below only when this browser is not on the machine running the API;
              it is then kept for this browser tab and backend URL only.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <Label htmlFor="admin-token">Admin API token</Label>
            <Input
              id="admin-token"
              type="password"
              autoComplete="off"
              placeholder="Loaded from .env"
              value={token}
              disabled={!ready}
              onChange={(event) => setToken(event.target.value)}
            />
            <div className="flex flex-wrap items-center gap-3">
              <Button
                disabled={!ready}
                onClick={() => {
                  const entered = token.trim();
                  setAdminToken(token);
                  setToken("");
                  toast.success("Admin token saved for this tab.");
                  // Clearing it hands the tab back to the automatic lookup.
                  if (entered) setTokenSource("typed");
                  else void ensureAdminToken().then(setTokenSource);
                }}
              >
                Save admin token
              </Button>
              {tokenSource ? (
                <span className="text-sm text-muted-foreground">{TOKEN_STATUS[tokenSource]}</span>
              ) : null}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Demo data</CardTitle>
            <CardDescription>
              Serve sample calls, transcripts and appointments matching the backend contract, so you
              can try the dashboard before the backend is live.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex items-center gap-3">
            <Switch
              id="demo"
              disabled={!ready}
              checked={demo}
              onCheckedChange={(v) => {
                setDemo(v);
                setDemoMode(v);
                queryClient.invalidateQueries();
                toast.success(v ? "Demo data on." : "Demo data off — using the real backend.");
              }}
            />
            <Label htmlFor="demo">{demo ? "Using demo data" : "Using the live backend"}</Label>
          </CardContent>
        </Card>

        <ModelProfiles />

        <Card>
          <CardHeader>
            <CardTitle>Telephony provider</CardTitle>
            <CardDescription>
              Switch provider or re-enter credentials at any time. Saved credentials live on the
              backend and are never displayed here.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-wrap items-center gap-3">
            {activeQuery.data?.provider ? (
              <Badge className="bg-success capitalize text-success-foreground">
                {activeQuery.data.provider}
              </Badge>
            ) : (
              <Badge variant="outline">Not configured</Badge>
            )}
            <Button asChild variant="outline">
              <Link to="/setup">
                {activeQuery.data?.provider ? "Change provider" : "Set up provider"}
              </Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
