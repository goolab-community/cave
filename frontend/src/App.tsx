import type { ReactNode } from "react";

import { BoxPage } from "./pages/BoxPage";
import { CataloguePage } from "./pages/CataloguePage";
import { ItemFormPage } from "./pages/ItemFormPage";
import { ItemPage } from "./pages/ItemPage";
import { LocationsPage } from "./pages/LocationsPage";
import { SearchPage } from "./pages/SearchPage";
import { Link, matchPath, useLocation } from "./router";

type Route = [pattern: string, render: (params: Record<string, string>) => ReactNode];

const routes: Route[] = [
  ["/", () => <SearchPage />],
  ["/items", () => <CataloguePage />],
  ["/items/new", () => <ItemFormPage />],
  ["/items/:id/edit", ({ id }) => <ItemFormPage id={id} />],
  ["/items/:id", ({ id }) => <ItemPage id={id} />],
  ["/locations", () => <LocationsPage />],
  ["/boxes/:code", ({ code }) => <BoxPage code={code} />],
];

const nav = [
  { to: "/", label: "Search", active: (path: string) => path === "/" },
  { to: "/items", label: "Catalogue", active: (path: string) => path.startsWith("/items") },
  {
    to: "/locations",
    label: "Locations",
    active: (path: string) => path.startsWith("/locations") || path.startsWith("/boxes"),
  },
];

export function App() {
  const { pathname } = useLocation();

  let page: ReactNode = (
    <p className="notice">
      Page not found. <Link to="/">Back to search</Link>
    </p>
  );
  for (const [pattern, render] of routes) {
    const params = matchPath(pattern, pathname);
    if (params) {
      // Keying by path resets page state when moving between records.
      page = <div key={pathname}>{render(params)}</div>;
      break;
    }
  }

  return (
    <>
      <header className="topbar">
        <Link to="/" className="brand">
          Cave
        </Link>
        <nav aria-label="Main">
          {nav.map((entry) => (
            <Link
              key={entry.to}
              to={entry.to}
              aria-current={entry.active(pathname) ? "page" : undefined}
            >
              {entry.label}
            </Link>
          ))}
        </nav>
      </header>
      <main>{page}</main>
    </>
  );
}
