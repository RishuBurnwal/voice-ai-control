import { createFileRoute, Navigate } from "@tanstack/react-router";

export const Route = createFileRoute("/phone")({ component: PhonePage });

function PhonePage() {
  return <Navigate to="/live" replace />;
}
