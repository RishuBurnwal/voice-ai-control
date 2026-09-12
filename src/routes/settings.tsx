import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";

import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  fetchActiveProvider,
  getApiBaseUrl,
  isDemoMode,
  setApiBaseUrl,
  setDemoMode,
} from "@/lib/api";

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [
      { title: "Settings — Voice IVR Admin" },
      {
        name: "description",
        content: "Point the dashboard at any deployment of the IVR backend and switch providers.",
      },
      { property: "og:title", content: "Settings — Voice IVR Admin" },
      {
        property: "og:description",
        content: "Edit the backend API base URL and reconfigure the telephony provider.",
      },
    ],
  }),
  component: SettingsPage,
});

function SettingsPage() {
  const queryClient = useQueryClient();
  const [url, setUrl] = useState(() => getApiBaseUrl());
  const [demo, setDemo] = useState(() => isDemoMode());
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
                value={url}
                placeholder="https://ivr.example.com"
                onChange={(e) => setUrl(e.target.value)}
              />
            </div>
            <Button
              onClick={() => {
                setApiBaseUrl(url.trim());
                queryClient.invalidateQueries();
                toast.success("Backend URL saved.");
              }}
            >
              Save URL
            </Button>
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
