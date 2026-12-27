"use client";

/** Sub-navigation for the IPD pages (M9.2). Links a user cannot use are hidden. */
import Link from "next/link";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

const TABS = [
  { href: "/ipd", key: "ipdTabWards", perm: "bed.read" },
  { href: "/ipd/nursing", key: "ipdTabNursing", perm: "nursing.read" },
  { href: "/ipd/billing", key: "ipdTabBilling", perm: "ipd.billing" },
  { href: "/ipd/tariff", key: "ipdTabTariff", perm: "ipd.billing" },
  { href: "/ipd/reports", key: "ipdTabReports", perm: "ipd.reports" },
];

export function IpdTabs({ active }: { active: string }) {
  const { t } = useLang();
  const can = useCan();
  const tabs = TABS.filter((tab) => can(tab.perm));
  if (tabs.length < 2) return null;
  return (
    <nav aria-label="IPD" className="row" style={{ gap: "0.5rem", marginBottom: "1rem" }}
      data-testid="ipd-tabs">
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
