"use client";

/** Sub-navigation for the pharmacy pages (M9.1). Links a user cannot use are hidden. */
import Link from "next/link";
import { useLang } from "@/lib/lang";
import { useCan } from "@/lib/me";

const TABS = [
  { href: "/pharmacy", key: "phTabStock", perm: "pharmacy.read" },
  { href: "/pharmacy/sale", key: "phTabSale", perm: "pharmacy.sell" },
  { href: "/pharmacy/sales", key: "phTabSales", perm: "pharmacy.read" },
  { href: "/pharmacy/purchasing", key: "phTabPurchasing", perm: "pharmacy.purchase" },
  { href: "/pharmacy/reports", key: "phTabReports", perm: "pharmacy.reports" },
  { href: "/pharmacy/setup", key: "phTabSetup", perm: "pharmacy.settings" },
];

export function PharmacyTabs({ active }: { active: string }) {
  const { t } = useLang();
  const can = useCan();
  return (
    <nav aria-label="Pharmacy" className="row" style={{ gap: "0.5rem", marginBottom: "1rem" }}
      data-testid="pharmacy-tabs">
      {TABS.filter((tab) => can(tab.perm)).map((tab) => (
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
