"use client";

import { Menu } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";

import { Logo } from "./logo";
import { NAV_LINKS } from "./nav-links";

function isActive(pathname: string | null, href: string): boolean {
  if (pathname == null) return false;
  return href === "/" ? pathname === "/" : pathname.startsWith(href);
}

function NavItems({ pathname, onNavigate, vertical = false }: {
  pathname: string | null;
  onNavigate?: () => void;
  vertical?: boolean;
}) {
  return NAV_LINKS.map((link) => {
    const active = isActive(pathname, link.href);
    return (
      <Button
        key={link.href}
        asChild
        variant="ghost"
        className={cn(
          vertical && "justify-start",
          active ? "bg-muted text-foreground" : "text-muted-foreground",
        )}
      >
        <Link href={link.href} aria-current={active ? "page" : undefined} onClick={onNavigate}>
          {link.label}
        </Link>
      </Button>
    );
  });
}

export function SiteNav() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);

  return (
    <>
      <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
        <NavItems pathname={pathname} />
      </nav>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger asChild>
          <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu">
            <Menu />
          </Button>
        </SheetTrigger>
        <SheetContent side="left" className="w-64">
          <SheetHeader>
            <SheetTitle className="flex items-center gap-2">
              <Logo className="size-6" />
              Market Lens
            </SheetTitle>
          </SheetHeader>
          <nav aria-label="Main" className="flex flex-col gap-1 px-4">
            <NavItems pathname={pathname} vertical onNavigate={() => setOpen(false)} />
          </nav>
        </SheetContent>
      </Sheet>
    </>
  );
}

/**
 * Static stand-in rendered while the real nav resolves its pathname.
 * Cache Components cannot read `usePathname()` outside Suspense.
 */
export function SiteNavFallback() {
  return (
    <nav aria-label="Main" className="hidden items-center gap-1 md:flex">
      <NavItems pathname={null} />
    </nav>
  );
}
