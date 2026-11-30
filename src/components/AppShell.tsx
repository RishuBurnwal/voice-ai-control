import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  AlertTriangle,
  LayoutDashboard,
  Phone,
  History,
  CalendarCheck,
  Settings,
  PlugZap,
  Bot,
  PhoneCall,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import {
  ensureAdminToken,
  fetchActiveProvider,
  fetchManualPhoneStatus,
  type AdminTokenSource,
} from "@/lib/api";

const NAV = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/live", label: "Live AI call", icon: PhoneCall },
  { to: "/call", label: "Make a call", icon: Phone },
  { to: "/calls", label: "Call history", icon: History },
  { to: "/agent", label: "AI Persona", icon: Bot },
  { to: "/appointments", label: "Appointments", icon: CalendarCheck },
  { to: "/setup", label: "Provider setup", icon: PlugZap },
  { to: "/settings", label: "Settings", icon: Settings },
] as const;

function WorkingNumber() {
  const provider = useQuery({
    queryKey: ["active-provider"],
    queryFn: fetchActiveProvider,
    retry: false,
  });
  const line = useQuery({
    queryKey: ["manual-phone"],
    queryFn: fetchManualPhoneStatus,
    retry: false,
  });
  const phone = (
    line.data?.inbound_number ||
    provider.data?.phone_number ||
    line.data?.from_number ||
    ""
  ).trim();
  const via = line.data?.inbound_number
    ? "agent inbound"
    : provider.data?.phone_number
      ? provider.data.provider
      : phone
        ? "voipms"
        : "";
  const chip = "flex items-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm";
  if (provider.isPending && line.isPending) {
    return (
      <span className={`${chip} text-muted-foreground`} aria-busy="true">
        <PhoneCall className="size-4" aria-hidden />
        Checking line…
      </span>
    );
  }
  if (phone) {
    return (
      <a href={`tel:${phone}`} className={chip} title={`Working number via ${via}`}>
        <PhoneCall className="size-4 text-muted-foreground" aria-hidden />
        <span className="font-medium tabular-nums">{phone}</span>
        <span className="text-xs text-muted-foreground">{via}</span>
      </a>
    );
  }
  return (
    <Link to="/live" className={chip} title="No PSTN number; browser voice is active">
      <PhoneCall className="size-4 text-muted-foreground" aria-hidden />
      <span className="font-medium">Local browser line</span>
      <span className="text-xs text-muted-foreground">Start calling</span>
    </Link>
  );
}

function TokenNotice() {
  // The token is loaded from `.env` through the API before the first request, so the only
  // thing left to say is the one case the operator has to fix themselves.
  const [source, setSource] = useState<AdminTokenSource | null>(null);
  useEffect(() => {
    let cancelled = false;
    void ensureAdminToken().then((value) => {
      if (!cancelled) setSource(value);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (source !== "missing-env" && source !== "remote") return null;

  return (
    <div className="mb-4 flex flex-wrap items-center gap-2 rounded-md border border-destructive/40 bg-destructive/10 px-4 py-3 text-sm">
      <AlertTriangle className="size-4 shrink-0 text-destructive" aria-hidden />
      {source === "missing-env" ? (
        <>
          <span className="font-medium">
            ADMIN_API_TOKEN is not set in .env, so every page below stays empty.
          </span>
          <span className="text-muted-foreground">Add a value to .env and restart the app.</span>
        </>
      ) : (
        <>
          <span className="font-medium">
            This browser is not on the machine running the API, so the token was not loaded
            automatically.
          </span>
          <Link to="/settings" className="underline underline-offset-2">
            Enter it in Settings
          </Link>
        </>
      )}
    </div>
  );
}

export function AppShell({
  title,
  description,
  actions,
  children,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="min-h-screen bg-background md:flex">
      <aside className="bg-sidebar text-sidebar-foreground md:sticky md:top-0 md:h-screen md:w-60 md:shrink-0">
        <div className="border-b border-sidebar-border px-5 py-4">
          <p className="text-sm font-semibold tracking-tight">Voice IVR</p>
          <p className="text-xs text-sidebar-foreground/60">Admin dashboard</p>
        </div>
        <nav className="flex gap-1 overflow-x-auto p-3 md:flex-col md:overflow-visible">
          {NAV.map(({ to, label, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              activeOptions={{ exact: to === "/" }}
              className="flex shrink-0 items-center gap-2 rounded-md px-3 py-2 text-sm text-sidebar-foreground/75 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
              activeProps={{
                className: "bg-sidebar-accent text-sidebar-accent-foreground font-medium",
              }}
            >
              <Icon className="size-4" aria-hidden />
              {label}
            </Link>
          ))}
        </nav>
      </aside>

      <main className="min-w-0 flex-1">
        <header className="flex flex-wrap items-end justify-between gap-3 border-b border-border bg-card px-6 py-5">
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-foreground">{title}</h1>
            {description ? (
              <p className="mt-1 text-sm text-muted-foreground">{description}</p>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <WorkingNumber />
            {actions}
          </div>
        </header>
        <div className="px-6 py-6">
          <TokenNotice />
          {children}
        </div>
      </main>
    </div>
  );
}
