import { PhasePlaceholder } from "@/components/PhasePlaceholder";

export default function ApprovalsPage() {
  return (
    <PhasePlaceholder
      title="Approval Center"
      phase={6}
      description="Cryptographically hashed, single-use human-in-the-loop approval firewall for sending emails, submitting applications, and fixed visible batch approvals."
    />
  );
}
