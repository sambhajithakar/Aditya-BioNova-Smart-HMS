"use client";

/** Sub-navigation for the lab pages (M9.3). Links a user cannot use are hidden. */
import Link from "next/link";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

const TABS = [
  { href: "/lab", key: "labTabOrders", perm: "lab.read" },
  { href: "/lab/critical", key: "labTabCritical", perm: "lab.read" },
  { href: "/lab/pricing", key: "labTabPricing", perm: "lab.read" },
  { href: "/lab/reports", key: "labTabReports", perm: "lab.reports" },
];

export function LabTabs({ active }: { active: string }) {
  const { t } = useLang();
  const can = useCan();
  const tabs = TABS.filter((tab) => can(tab.perm));
  if (tabs.length < 2) return null;
  return (
    <nav aria-label="Lab" className="row" style={{ gap: "0.5rem", marginBottom: "1rem" }}
      data-testid="lab-tabs">
      {tabs.map((tab) => (
        <Link key={tab.href} href={tab.href}
          className={tab.href === active ? "badge" : "secondary"}
          aria-current={tab.href === active ? "page" : undefined}
          style={{ padding: "0.35rem 0.7rem", textDecoration: "none" }}>
          {t(tab.key)}
        </Link>
      ))}
    </nav>
  );
}
